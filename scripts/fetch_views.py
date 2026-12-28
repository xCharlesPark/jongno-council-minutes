# -*- coding: utf-8 -*-
"""2단계 — late_all.json의 수집 기간 회의에 대해 상세 페이지(views/{번호}.html)를 내려받는다.

실행 (scripts/ 폴더에서, fetch_list.py 다음):
    python3 fetch_views.py
    python3 fetch_views.py --start 2027-01-01 --end 2027-06-30
    python3 fetch_views.py --nos 3703,3705,3706,3709 --force

옵션:
    --list      목록 JSON 경로 (기본 late_all.json)
    --start     수집 기간 시작 (YYYY-MM-DD, 기본 2026-07-01)
    --end       수집 기간 끝 (YYYY-MM-DD, 기본 2026-12-15)
    --out-dir   상세 HTML 저장 폴더 (기본 views)
    --nos       쉼표로 구분한 목록 번호(no). 지정하면 그 회의들만 내려받는다.
    --force     이미 받은 파일이 있어도 다시 내려받는다.
중간 산출물: views/*.html (저장소에는 커밋하지 않음)
"""
import argparse
import json
import os
import time

import requests

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"


def main():
    ap = argparse.ArgumentParser(description="종로구의회 전자회의록 상세 페이지 수집")
    ap.add_argument("--list", default="late_all.json", help="목록 JSON 경로")
    ap.add_argument("--start", default="2026-07-01", help="수집 기간 시작 (YYYY-MM-DD)")
    ap.add_argument("--end", default="2026-12-15", help="수집 기간 끝 (YYYY-MM-DD)")
    ap.add_argument("--out-dir", default="views", help="상세 HTML 저장 폴더")
    ap.add_argument("--nos", default="", help="쉼표로 구분한 목록 번호(no)만 받기")
    ap.add_argument("--force", action="store_true", help="이미 받은 파일도 다시 받기")
    ap.add_argument("--sleep", type=float, default=0.4, help="요청 사이 대기(초)")
    args = ap.parse_args()

    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})

    rows = json.load(open(args.list, encoding="utf-8"))
    inw = [r for r in rows if args.start <= r["date"] <= args.end]
    if args.nos.strip():
        wanted = {x.strip() for x in args.nos.split(",") if x.strip()}
        inw = [r for r in inw if r["no"] in wanted]
    inw.sort(key=lambda x: (x["date"], x["no"]))
    os.makedirs(args.out_dir, exist_ok=True)

    for i, r in enumerate(inw):
        fn = os.path.join(args.out_dir, f"{r['no']}.html")
        if not args.force and os.path.exists(fn) and os.path.getsize(fn) > 5000:
            continue
        resp = s.get(r["url"], timeout=40)
        open(fn, "w", encoding="utf-8").write(resp.text)
        ok = 'id="canvas"' in resp.text
        print(i + 1, r["no"], r["date"], r["title"], resp.status_code, len(resp.text), "canvas:" + str(ok), flush=True)
        time.sleep(args.sleep)
    print("done", len(inw))


if __name__ == "__main__":
    main()
