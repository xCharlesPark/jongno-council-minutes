# -*- coding: utf-8 -*-
"""3단계 — views/{번호}.html을 회의록 Markdown으로 변환해 출력 폴더에 저장하고 meta.json을 만든다.

실행 (scripts/ 폴더에서, fetch_views.py 다음):
    python3 convert.py
    python3 convert.py --start 2027-01-01 --end 2027-06-30 --dir ../2027-상반기 --collected-at 2027-07-01
    python3 convert.py --dir ../2026-하반기 --only 3703,3705,3706,3709 --collected-at 2026-12-28

옵션:
    --list          목록 JSON 경로 (기본 late_all.json)
    --start / --end 수집 기간(회의 개최일, YYYY-MM-DD, 기본 2026-07-01 ~ 2026-12-15)
    --dir           회의록 .md 와 meta.json 을 저장할 폴더 (기본 ../2026-하반기)
    --views-dir     상세 HTML 폴더 (기본 views)
    --collected-at  이번에 받은 원문의 수집일 (기본 오늘, YYYY-MM-DD)
    --only          쉼표로 구분한 목록 번호(no). 지정하면 그 회의만 다시 변환한다.
                    기존 meta.json 이 --dir 에 있으면 나머지 항목은 그대로 두고 합친다
                    (수집일 등 기존 값을 보존).
파일명 규칙: YYYY-MM-DD_회기_위원회_차수.md (본회의 개원식·개회식은 차수 자리에 그 명칭)
"""
import argparse
import datetime
import json
import os
import re

from bs4 import BeautifulSoup, NavigableString, Tag

BASE = "https://bookcouncil.jongno.go.kr"


def clean_text(t):
    t = t.replace("\xa0", " ")
    return t


def render(node, out):
    if isinstance(node, NavigableString):
        out.append(clean_text(str(node)))
        return
    if not isinstance(node, Tag):
        return
    name = node.name.lower()
    if name == "br":
        out.append("\n")
        return
    if name == "hr":
        out.append("\n---\n")
        return
    if name == "h1":
        out.append("\n# " + node.get_text(" ", strip=True) + "\n")
        return
    if name == "h2":
        out.append("\n### " + node.get_text(" ", strip=True) + "\n")
        return
    if name == "spk":
        out.append("\n")
        kids = list(node.children)
        # speaker line: first <strong> without id that starts with ○
        if (kids and isinstance(kids[0], Tag) and kids[0].name == "strong"
                and not kids[0].get("id") and kids[0].get_text(strip=True).startswith("○")):
            out.append("**" + kids[0].get_text(" ", strip=True) + "**\n\n")
            kids = kids[1:]
        for ch in kids:
            render(ch, out)
        out.append("\n")
        return
    if name == "div":
        out.append("\n")
        for ch in node.children:
            render(ch, out)
        out.append("\n")
        return
    if name == "strong":
        sid = node.get("id", "")
        if sid.startswith("item"):
            out.append("\n## " + node.get_text(" ", strip=True) + "\n")
            return
        out.append("**" + node.get_text(" ", strip=True) + "**")
        return
    if name == "a":
        out.append(node.get_text(" ", strip=True))
        return
    if name in ("script", "style"):
        return
    for ch in node.children:
        render(ch, out)


def tidy(lines_text):
    t = "".join(lines_text)
    t = t.replace("&nbsp;", " ")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in t.split("\n")]
    res = []
    blank = 0
    for ln in lines:
        if ln == "" or ln == "---":
            if ln == "---":
                if res and res[-1] == "":
                    res.pop()
                res.append("---")
                blank = 0
                res.append("")
            else:
                blank += 1
                if blank <= 1:
                    res.append("")
        else:
            blank = 0
            res.append(ln)
    while res and res[-1] == "":
        res.pop()
    # drop leading ---
    return "\n".join(res)


def parse_agenda(body):
    """본문에서 안건 목록을 뽑는다.

    반환: (agenda, agenda_schedule, agenda_items)
    - agenda: 기존 호환용. 의사일정과 부의(심사) 안건을 한 배열에 이어 붙인 것.
    - agenda_schedule: '**의사일정**' 블록만.
    - agenda_items: '**부의된 안건**' 또는 '**심사된 안건**' 블록만.
    개원식·개회식처럼 안건이 없으면 모두 빈 배열.
    """
    agenda, sched, items = [], [], []
    mode = None
    for ln in body.split("\n"):
        if re.match(r"^\*\*(의사일정|부의된 안건|심사된 안건)\*\*", ln):
            mode = ln.strip("*")
            continue
        if ln.startswith("---") or ln.startswith("###") or ln.startswith("## "):
            if mode:
                mode = None
            continue
        if mode in ("의사일정",):
            if ln.strip():
                agenda.append(ln.strip())
                sched.append(ln.strip())
        elif mode in ("부의된 안건", "심사된 안건"):
            if ln.strip():
                agenda.append(ln.strip())
                items.append(ln.strip())
    return agenda, sched, items


def extract_field(body, label):
    """머리 정보 줄(줄 첫머리가 라벨)만 읽는다. 예: '장소 도시복지위원회실'."""
    m = re.search(r"^" + re.escape(label) + r"[\s:：]+(.+)$", body, re.M)
    return m.group(1).strip() if m else ""


def detect_session_type(body, r):
    m = re.search(r"제\d+회\s+서울특별시\s+종로구의회\s+(임시회|정례회)", body)
    if m:
        return m.group(1)
    m = re.search(r"제\d+회\s+종로구의회\s+(임시회|정례회)", body)
    if m:
        return m.group(1)
    if "정례" in (r.get("title", "") + " " + r.get("meeting", "")):
        return "정례회"
    return "임시회"


def build_file_name(r):
    # title: 제352회 본회의 개원식(2026.07.07) / 제355회 도시복지위원회 제2차(2026.11.25)
    tm = re.match(r"제(\d+)회\s+(.+?)\((\d{4}\.\d{2}\.\d{2})\)", r["title"])
    if not tm:
        return f"{r['date']}_{r['no']}.md".replace("/", "-")
    session = f"제{tm.group(1)}회"
    rest = tm.group(2).strip()
    rm = re.match(r"(.+?)\s+(제\d+차|개원식|개회식)$", rest)
    if rm:
        fname = f"{r['date']}_{session}_{rm.group(1)}_{rm.group(2)}.md"
    else:
        fname = f"{r['date']}_{session}_{rest}.md"
    return fname.replace("/", "-")


def main():
    ap = argparse.ArgumentParser(description="종로구의회 전자회의록 상세 HTML → Markdown/meta.json 변환")
    ap.add_argument("--list", default="late_all.json", help="목록 JSON 경로")
    ap.add_argument("--start", default="2026-07-01", help="수집 기간 시작 (YYYY-MM-DD)")
    ap.add_argument("--end", default="2026-12-15", help="수집 기간 끝 (YYYY-MM-DD)")
    ap.add_argument("--dir", default="../2026-하반기", help="출력 폴더 (.md, meta.json)")
    ap.add_argument("--views-dir", default="views", help="상세 HTML 폴더")
    ap.add_argument("--collected-at", default=datetime.date.today().isoformat(), help="수집일 (YYYY-MM-DD)")
    ap.add_argument("--only", default="", help="쉼표로 구분한 목록 번호(no)만 변환")
    args = ap.parse_args()

    rows = json.load(open(args.list, encoding="utf-8"))
    inw = [r for r in rows if args.start <= r["date"] <= args.end]
    if args.only.strip():
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        inw = [r for r in inw if r["no"] in wanted]
    inw.sort(key=lambda x: (x["date"], x["no"]))

    os.makedirs(args.dir, exist_ok=True)
    meta_path = os.path.join(args.dir, "meta.json")
    existing = []
    if os.path.exists(meta_path):
        existing = json.load(open(meta_path, encoding="utf-8"))

    new_entries = []
    converted_files, converted_urls = set(), set()

    for r in inw:
        vpath = os.path.join(args.views_dir, f"{r['no']}.html")
        if not os.path.exists(vpath):
            print("MISSING VIEW", r["no"], vpath)
            continue
        html = open(vpath, encoding="utf-8").read()
        soup = BeautifulSoup(html, "html.parser")
        canvas = soup.find(id="canvas")
        if canvas is None:
            print("NO CANVAS", r["no"])
            continue

        # attachments in sidebar: only inside the 관련부록 treeview
        attach = []
        for li in soup.select("aside li.treeview"):
            label = li.find("span")
            if label and "관련부록" in label.get_text():
                for a in li.select("a"):
                    href = a.get("href", "")
                    if href and href != "#":
                        attach.append({"text": a.get_text(" ", strip=True), "href": href})

        text_all = []
        for ch in list(canvas.children):
            render(ch, text_all)
        body = tidy(text_all)

        ilsi = extract_field(body, "일시")
        jangso = extract_field(body, "장소")
        agenda, agenda_schedule, agenda_items = parse_agenda(body)
        session_type = detect_session_type(body, r)
        provisional = r["meeting"].strip().startswith("[임시]")

        fname = build_file_name(r)

        hdr = []
        hdr.append(f"# {r['title']}")
        hdr.append("")
        hdr.append(f"- 회의명: {r['meeting']}")
        hdr.append(f"- 회의일자: {r['date_raw']}")
        if ilsi:
            hdr.append(f"- 일시: {ilsi}")
        if jangso:
            hdr.append(f"- 장소: {jangso}")
        hdr.append(f"- 출처: {r['url']}")
        hdr.append("")
        if attach:
            hdr.append("## 관련부록")
            for a in attach:
                hdr.append(f"- [{a['text'] or '부록 파일'}]({BASE}{a['href']})")
            hdr.append("")
        hdr.append("---")
        hdr.append("")

        path = os.path.join(args.dir, fname)
        open(path, "w", encoding="utf-8").write("\n".join(hdr) + body + "\n")

        entry = {
            "no": r["no"], "daesu": r["daesu"], "hoegi": r["hoegi"], "chasu": r["chasu"],
            "meeting": r["meeting"], "title": r["title"], "date": r["date"], "date_raw": r["date_raw"],
            "url": r["url"], "file": fname, "ilsi": ilsi, "jangso": jangso,
            "agenda": agenda, "body_len": len(body),
            "session_type": session_type, "provisional": provisional,
            "collected_at": args.collected_at,
            "agenda_schedule": agenda_schedule, "agenda_items": agenda_items,
        }
        new_entries.append(entry)
        converted_files.add(fname)
        converted_urls.add(r["url"])
        print("wrote", fname, len(body), "agenda:", len(agenda_schedule), "/", len(agenda_items), flush=True)

    # 기존 meta.json 이 있으면 같은 파일/URL 항목만 새 값으로 바꾸고 나머지는 그대로 둔다.
    kept = [m for m in existing if m.get("file") not in converted_files and m.get("url") not in converted_urls]
    merged = kept + new_entries

    def sort_key(m):
        no = m.get("no", "")
        return (m.get("date", ""), int(no) if str(no).isdigit() else 0)

    merged.sort(key=sort_key)
    json.dump(merged, open(meta_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("total", len(merged), "(new/updated", len(new_entries), ", kept", len(kept), ")")


if __name__ == "__main__":
    main()
