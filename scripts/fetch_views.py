"""2단계 — late_all.json의 수집 기간 회의에 대해 상세 페이지(views/{번호}.html)를 내려받는다.

실행: scripts/ 폴더에서 `python fetch_views.py` (fetch_list.py 다음)
중간 산출물: views/*.html (저장소에는 커밋하지 않음)
"""
import json, time, os, re
import requests

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
BASE = "https://bookcouncil.jongno.go.kr"
s = requests.Session()
s.headers.update({"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})

rows = json.load(open("late_all.json"))
inw = [r for r in rows if "2026-07-01" <= r["date"] <= "2026-12-15"]
inw.sort(key=lambda x: (x["date"], x["no"]))
os.makedirs("views", exist_ok=True)

for i, r in enumerate(inw):
    fn = f"views/{r['no']}.html"
    if os.path.exists(fn) and os.path.getsize(fn) > 5000:
        continue
    resp = s.get(r["url"], timeout=40)
    open(fn, "w", encoding="utf-8").write(resp.text)
    ok = 'id="canvas"' in resp.text
    print(i + 1, r["no"], r["date"], r["title"], resp.status_code, len(resp.text), "canvas:" + str(ok), flush=True)
    time.sleep(0.4)
print("done", len(inw))
