# -*- coding: utf-8 -*-
"""4단계 — meta.json으로 INDEX.md (회기별 개요·회의록 목록·핵심 안건 요약)를 만든다.

실행 (scripts/ 폴더에서, convert.py 다음):
    python3 make_index.py
    python3 make_index.py --dir ../2027-상반기
    python3 make_index.py --dir ../2026-하반기 --start 2026-07-01 --end 2026-12-15

회기(제352회, 제353회 …)와 정례회/임시회 구분은 meta.json 에서 읽어 동적으로 만든다.
새 회기가 추가되면 meta.json 에만 들어가면 표와 요약에 자동으로 나온다.

옵션:
    --dir      meta.json 이 있는 폴더 (기본 ../2026-하반기)
    --meta     meta.json 경로 (기본 {dir}/meta.json)
    --out      INDEX.md 출력 경로 (기본 {dir}/INDEX.md)
    --start    수집 기간 시작 (기본: meta의 가장 이른 회의일)
    --end      수집 기간 끝 (기본: meta의 가장 늦은 회의일)
    --scraped  스크랩일 (기본: meta의 가장 늦은 collected_at)
"""
import argparse
import json
import os
import re


def classify(m):
    name = m["meeting"]
    if "본회의" in name:
        return "본회의"
    if "위원회" in name:
        if "특별위원회" in name:
            return "특별위원회"
        return "상임위원회"
    return "기타"


def short_agenda(m):
    # 새 필드가 있으면 실제 부의(심사) 안건을 우선 쓰고, 없으면 기존 agenda를 쓴다.
    ag = m.get("agenda_items") or m.get("agenda_schedule") or m.get("agenda") or []
    out = []
    for a in ag:
        a = re.sub(r"\(계속\)$", "", a).strip()
        if a.startswith("제35") and "의사일정" in a:
            continue
        out.append(a)
    seen, res = set(), []
    for a in out:
        if a not in seen:
            seen.add(a)
            res.append(a)
    return "; ".join(res[:4]) + (" 외" if len(res) > 4 else "")


def session_key(m):
    if m.get("hoegi"):
        return m["hoegi"]
    mm = re.search(r"제\d+회", m.get("title", ""))
    return mm.group(0) if mm else "기타"


def session_no(k):
    mm = re.search(r"\d+", k)
    return int(mm.group(0)) if mm else 0


def session_kind(key, items):
    types = {x.get("session_type") for x in items if x.get("session_type")}
    if len(types) == 1:
        return types.pop()
    for x in items:
        if x.get("session_type"):
            return x["session_type"]
        if "정례" in (x.get("meeting", "") + " " + x.get("ilsi", "") + " " + x.get("title", "")):
            return "정례회"
    return "임시회"


def cell(s):
    return str(s).replace("|", "\\|")


def main():
    ap = argparse.ArgumentParser(description="meta.json → INDEX.md 생성")
    ap.add_argument("--dir", default="../2026-하반기", help="meta.json 이 있는 폴더")
    ap.add_argument("--meta", default=None, help="meta.json 경로")
    ap.add_argument("--out", default=None, help="INDEX.md 출력 경로")
    ap.add_argument("--start", default=None, help="수집 기간 시작 (YYYY-MM-DD)")
    ap.add_argument("--end", default=None, help="수집 기간 끝 (YYYY-MM-DD)")
    ap.add_argument("--scraped", default=None, help="스크랩일 (YYYY-MM-DD)")
    args = ap.parse_args()

    meta_path = args.meta or os.path.join(args.dir, "meta.json")
    out_path = args.out or os.path.join(args.dir, "INDEX.md")
    meta = json.load(open(meta_path, encoding="utf-8"))
    meta.sort(key=lambda x: (x["date"], int(x["no"]) if str(x.get("no", "")).isdigit() else 0))

    start = args.start or (min(m["date"] for m in meta) if meta else "")
    end = args.end or (max(m["date"] for m in meta) if meta else "")
    collected = [m["collected_at"] for m in meta if m.get("collected_at")]
    scraped = args.scraped or (max(collected) if collected else end)

    cnt = {}
    for m in meta:
        cnt[classify(m)] = cnt.get(classify(m), 0) + 1
    provisional = sum(1 for m in meta if m.get("provisional") or m["meeting"].strip().startswith("[임시]"))

    sessions = {}
    for m in meta:
        sessions.setdefault(session_key(m), []).append(m)
    sess_keys = sorted(sessions.keys(), key=session_no)

    sess_desc = {}
    for k in sess_keys:
        v = sessions[k]
        dates = [x["date"] for x in v]
        sess_desc[k] = {
            "start": min(dates), "end": max(dates), "n": len(v),
            "kind": session_kind(k, v),
        }

    L = []
    L.append(f"# 종로구의회 전자회의록 스크랩 ({start} ~ {end})")
    L.append("")
    L.append("- 출처: 종로구의회 전자회의록 시스템 (`https://bookcouncil.jongno.go.kr`)")
    L.append(f"- 수집 범위: {start}부터 {end}까지 열린 모든 회의록")
    L.append(f"- 총 **{len(meta)}건** — 본회의 {cnt.get('본회의',0)}건 · 상임위원회 {cnt.get('상임위원회',0)}건 · 특별위원회 {cnt.get('특별위원회',0)}건")
    if provisional:
        L.append(f"- 임시회의록([임시]): {provisional}건 — 확정본이 공개되면 같은 파일 이름으로 교체됩니다.")
    L.append(f"- 스크랩일: {scraped}")
    L.append("- 기록 대상 의원: 제10대 (의장 여봉무, 부의장 이시훈)")
    L.append("")
    L.append("## 회기별 개요")
    L.append("")
    L.append("| 회기 | 구분 | 기간 | 회의록 수 |")
    L.append("|---|---|---|---|")
    for k in sess_keys:
        d = sess_desc[k]
        L.append(f"| {k} | {d['kind']} | {d['start']} ~ {d['end']} | {d['n']}건 |")
    L.append("")
    L.append("")
    if start == "2026-07-01" and end == "2026-12-15":
        L.append("> 참고: 2026-07-01 ~ 07-06 구간에는 개최된 회의가 없고, 2026년 행정사무감사(2026-06-05~06-25)는 수집 기간 이전이라 들어 있지 않습니다.")
    else:
        L.append(f"> 참고: 수집 범위는 {start} ~ {end} (회의 개최일 기준)입니다.")
    L.append("")
    L.append("## 회의록 목록 (날짜순)")
    L.append("")
    L.append("| 일자 | 회기 | 구분 | 회의명 | 주요 안건 | 파일 | 원문 |")
    L.append("|---|---|---|---|---|---|---|")
    for m in meta:
        L.append(
            f"| {m['date']} | {m['hoegi']} | {classify(m)} | {cell(m['meeting'])} | {cell(short_agenda(m) or '(안건 없음)')} "
            f"| [{m['file']}](./{m['file']}) | [원문]({m['url']}) |"
        )
    L.append("")
    L.append("## 회기별 핵심 안건 요약")
    L.append("")
    for k in sess_keys:
        d = sess_desc[k]
        L.append(f"### {k} ({d['kind']}, {d['start']} ~ {d['end']}, {d['n']}건)")
        L.append("")
        for m in sessions[k]:
            ag = short_agenda(m) or "(안건 없음)"
            L.append(f"- **{m['date']} {m['meeting']}** — {ag}")
        L.append("")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    print("index written, rows:", len(meta), "sessions:", ", ".join(sess_keys), "->", out_path)


if __name__ == "__main__":
    main()
