# -*- coding: utf-8 -*-
"""4단계 — meta.json으로 ../2026-하반기/INDEX.md (회기별 개요·회의록 목록·핵심 안건 요약)를 만든다.

실행: scripts/ 폴더에서 `python make_index.py` (convert.py 다음)
"""
import json, re

meta = json.load(open("meta.json"))
meta.sort(key=lambda x: (x["date"], x["no"]))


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
    ag = m["agenda"]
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


cnt = {}
for m in meta:
    cnt[classify(m)] = cnt.get(classify(m), 0) + 1

# session grouping
sessions = {}
for m in meta:
    key = re.search(r"제\d+회", m["title"]).group(0)
    sessions.setdefault(key, []).append(m)

sess_desc = {}
for k, v in sessions.items():
    dates = [x["date"] for x in v]
    kind = "정례회" if any("정례" in x["meeting"] or "정례회" in x["ilsi"] for x in v) else "임시회"
    if "355" in k:
        kind = "정례회"
    sess_desc[k] = {"start": min(dates), "end": max(dates), "n": len(v), "kind": kind}

L = []
L.append("# 종로구의회 전자회의록 스크랩 (2026-07-01 ~ 2026-12-15)")
L.append("")
L.append(f"- 출처: 종로구의회 전자회의록 시스템 (`https://bookcouncil.jongno.go.kr`)")
L.append(f"- 수집 범위: 2026-07-01부터 2026-12-15까지 열린 모든 회의록")
L.append(f"- 총 **{len(meta)}건** — 본회의 {cnt.get('본회의',0)}건 · 상임위원회 {cnt.get('상임위원회',0)}건 · 특별위원회 {cnt.get('특별위원회',0)}건")
L.append(f"- 스크랩일: 2026-12-15")
L.append("- 기록 대상 의원: 제10대 (의장 여봉무, 부의장 이시훈)")
L.append("")
L.append("## 회기별 개요")
L.append("")
L.append("| 회기 | 구분 | 기간 | 회의록 수 |")
L.append("|---|---|---|---|")
for k in ["제352회", "제353회", "제354회", "제355회"]:
    d = sess_desc[k]
    L.append(f"| {k} | {d['kind']} | {d['start']} ~ {d['end']} | {d['n']}건 |")
L.append("")
L.append("")
L.append("> 참고: 2026-07-01 ~ 07-06 구간에는 개최된 회의가 없고, 2026년 행정사무감사는 2026-06-05~06-25로 이번 수집 기간(7/1 이후) 밖입니다. 2026-12-15(수집일) 이후 열린 회의는 아직 없습니다.")
L.append("")
L.append("## 회의록 목록 (날짜순)")
L.append("")
L.append("| 일자 | 회기 | 구분 | 회의명 | 주요 안건 | 파일 | 원문 |")
L.append("|---|---|---|---|---|---|---|")
for m in meta:
    L.append(
        f"| {m['date']} | {m['hoegi']} | {classify(m)} | {m['meeting']} | {short_agenda(m) or '(안건 없음)'} "
        f"| [{m['file']}](./{m['file']}) | [원문]({m['url']}) |"
    )
L.append("")
L.append("## 회기별 핵심 안건 요약")
L.append("")
for k in ["제352회", "제353회", "제354회", "제355회"]:
    d = sess_desc[k]
    L.append(f"### {k} ({d['kind']}, {d['start']} ~ {d['end']}, {d['n']}건)")
    L.append("")
    for m in sessions[k]:
        ag = short_agenda(m) or "(안건 없음)"
        L.append(f"- **{m['date']} {m['meeting']}** — {ag}")
    L.append("")

open("../2026-하반기/INDEX.md", "w", encoding="utf-8").write("\n".join(L))
print("index written, rows:", len(meta))
