# -*- coding: utf-8 -*-
"""3단계 — views/{번호}.html을 회의록 Markdown으로 변환해 ../2026-하반기/에 저장하고 meta.json을 만든다.

실행: scripts/ 폴더에서 `python convert.py` (fetch_views.py 다음)
파일명 규칙: YYYY-MM-DD_회기_위원회_차수.md (본회의 개원식·개회식은 차수 자리에 그 명칭)
"""
import json, re, os
from bs4 import BeautifulSoup, NavigableString, Tag

BASE = "https://bookcouncil.jongno.go.kr"

rows = json.load(open("late_all.json"))
inw = [r for r in rows if "2026-07-01" <= r["date"] <= "2026-12-15"]
inw.sort(key=lambda x: (x["date"], x["no"]))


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
        cls = node.get("class") or []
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


meta_list = []
os.makedirs("../2026-하반기", exist_ok=True)

for r in inw:
    html = open(f"views/{r['no']}.html", encoding="utf-8").read()
    soup = BeautifulSoup(html, "html.parser")
    canvas = soup.find(id="canvas")
    if canvas is None:
        print("NO CANVAS", r["no"])
        continue
    # header metadata
    divs = canvas.find_all("div", recursive=True)
    header_divs = [d for d in canvas.find_all("div", recursive=False)]
    text_all = []

    # attachments in sidebar: only inside the 관련부록 treeview
    attach = []
    for li in soup.select("aside li.treeview"):
        label = li.find("span")
        if label and "관련부록" in label.get_text():
            for a in li.select("a"):
                href = a.get("href", "")
                if href and href != "#":
                    attach.append({"text": a.get_text(" ", strip=True), "href": href})

    # split canvas children: leading divs are the header block
    body_nodes = list(canvas.children)
    for ch in body_nodes:
        render(ch, text_all)
    body = tidy(text_all)

    # extract structured bits from body for INDEX
    m_title = re.search(r"^\s*(제\d+회[^\n]*)", body)
    m_h1 = re.search(r"^# (.+)$", body, re.M)
    m_ilsi = re.search(r"일시\s*(.+)", body)
    m_jangso = re.search(r"장소\s*(.+)", body)
    # agenda: between 의사일정 block and next ---
    agenda = []
    lines = body.split("\n")
    mode = None
    for ln in lines:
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
        elif mode in ("부의된 안건", "심사된 안건"):
            if ln.strip():
                agenda.append(ln.strip())

    # build file name from title: 제352회 본회의 개원식(2026.07.07)
    tm = re.match(r"제(\d+)회\s+(.+?)\((\d{4}\.\d{2}\.\d{2})\)", r["title"])
    if tm:
        session = f"제{tm.group(1)}회"
        rest = tm.group(2).strip()
        # rest like: 본회의 개원식 / 본회의 제1차 / 도시복지위원회 제2차
        rm = re.match(r"(.+?)\s+(제\d+차|개원식|개회식)$", rest)
        if rm:
            fname = f"{r['date']}_{session}_{rm.group(1)}_{rm.group(2)}.md"
        else:
            fname = f"{r['date']}_{session}_{rest}.md"
    else:
        fname = f"{r['date']}_{r['no']}.md"
    fname = fname.replace("/", "-")

    # meta header for file
    ilsi = m_ilsi.group(1).strip() if m_ilsi else ""
    jangso = m_jangso.group(1).strip() if m_jangso else ""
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

    path = f"../2026-하반기/{fname}"
    open(path, "w", encoding="utf-8").write("\n".join(hdr) + body + "\n")

    meta_list.append({
        **{k: r[k] for k in ("no", "daesu", "hoegi", "chasu", "meeting", "title", "date", "date_raw", "url")},
        "file": fname,
        "ilsi": ilsi,
        "jangso": jangso,
        "agenda": agenda,
        "body_len": len(body),
    })
    print("wrote", fname, len(body), flush=True)

json.dump(meta_list, open("meta.json", "w"), ensure_ascii=False, indent=1)
print("total", len(meta_list))
