# -*- coding: utf-8 -*-
"""1단계 — 종로구의회 전자회의록 목록(late.do)을 페이지별로 내려받아 late_all.json으로 저장한다.

실행 (scripts/ 폴더에서, requests·beautifulsoup4 필요):
    python3 fetch_list.py
    python3 fetch_list.py --start 2027-01-01 --end 2027-06-30
    python3 fetch_list.py --start 2026-07-01 --end 2026-12-15 --out late_all.json

옵션:
    --start / --end   수집 기간(회의 개최일, YYYY-MM-DD). 이 기간 밖의 회의는
                      목록 파일에는 남지만 뒤 단계(fetch_views/convert)에서 걸러진다.
    --out             목록 JSON 저장 경로 (기본 late_all.json)
    --pages-dir       원본 HTML 저장 폴더 (기본 pages)
    --max-pages       최대 조회 페이지 수 (기본 20)
중간 산출물: pages/late_p*.html, late_all.json (저장소에는 커밋하지 않음)
"""
import argparse
import json
import os
import re
import time

import requests
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
BASE = "https://bookcouncil.jongno.go.kr"


def main():
    ap = argparse.ArgumentParser(description="종로구의회 전자회의록 목록 수집")
    ap.add_argument("--start", default="2026-07-01", help="수집 기간 시작 (YYYY-MM-DD)")
    ap.add_argument("--end", default="2026-12-15", help="수집 기간 끝 (YYYY-MM-DD)")
    ap.add_argument("--out", default="late_all.json", help="목록 JSON 출력 경로")
    ap.add_argument("--pages-dir", default="pages", help="원본 HTML 저장 폴더")
    ap.add_argument("--max-pages", type=int, default=20, help="최대 조회 페이지 수")
    ap.add_argument("--sleep", type=float, default=0.45, help="페이지 사이 대기(초)")
    args = ap.parse_args()

    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})

    os.makedirs(args.pages_dir, exist_ok=True)
    rows = []
    for page in range(1, args.max_pages + 1):
        url = f"{BASE}/kr/assembly/late.do" + ("" if page == 1 else f"?pageNum={page}")
        r = s.get(url, timeout=30)
        open(os.path.join(args.pages_dir, f"late_p{page}.html"), "w", encoding="utf-8").write(r.text)
        soup = BeautifulSoup(r.text, "html.parser")
        trs = soup.select("table.normal_list tbody tr")
        print("page", page, r.status_code, "rows", len(trs))
        if not trs:
            break
        page_dates = []
        for tr in trs:
            tds = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
            a = tr.select_one("td.sbj a")
            if not a:
                continue
            href = a.get("href", "")
            key = ""
            m = re.search(r"key=([0-9a-f]+)", href)
            if m:
                key = m.group(1)
            d = tds[5] if len(tds) > 5 else ""
            md = re.search(r"(\d{4})\.(\d{2})\.(\d{2})", d)
            date = f"{md.group(1)}-{md.group(2)}-{md.group(3)}" if md else ""
            page_dates.append(date)
            rows.append({
                "no": tds[0], "daesu": tds[1], "hoegi": tds[2], "chasu": tds[3],
                "meeting": a.get_text(" ", strip=True), "title": a.get("title", ""),
                "date": date, "date_raw": d, "key": key,
                "url": BASE + href if href.startswith("/") else href,
                "page": page,
            })
        if page_dates and all(x and x < args.start for x in page_dates):
            print("all before window; stop")
            break
        time.sleep(args.sleep)

    json.dump(rows, open(args.out, "w"), ensure_ascii=False, indent=1)
    inwin = [r for r in rows if args.start <= r["date"] <= args.end]
    print("total rows", len(rows), "in window", len(inwin))
    if rows:
        print("min date", min(r["date"] for r in rows), "max", max(r["date"] for r in rows))


if __name__ == "__main__":
    main()
