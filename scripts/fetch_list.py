"""1단계 — 종로구의회 전자회의록 목록(late.do)을 페이지별로 내려받아 late_all.json으로 저장한다.

실행: scripts/ 폴더에서 `python fetch_list.py` (requests, beautifulsoup4 필요)
중간 산출물: pages/late_p*.html, late_all.json (저장소에는 커밋하지 않음)
"""
import requests, re, json, time, os
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
BASE = "https://bookcouncil.jongno.go.kr"
s = requests.Session()
s.headers.update({"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})

os.makedirs("pages", exist_ok=True)
rows = []
stop = False
for page in range(1, 20):
    url = f"{BASE}/kr/assembly/late.do" + ("" if page == 1 else f"?pageNum={page}")
    r = s.get(url, timeout=30)
    open(f"pages/late_p{page}.html", "w", encoding="utf-8").write(r.text)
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
            "date": date, "date_raw": d, "key": key, "url": BASE + href if href.startswith("/") else href,
            "page": page,
        })
    if page_dates and all(x and x < "2026-07-01" for x in page_dates):
        print("all before window; stop")
        break
    time.sleep(0.45)

json.dump(rows, open("late_all.json", "w"), ensure_ascii=False, indent=1)
inwin = [r for r in rows if "2026-07-01" <= r["date"] <= "2026-12-15"]  # 수집 기간 (다른 반기 수집 시 조정)
print("total rows", len(rows), "in window", len(inwin))
print("min date", min(r["date"] for r in rows), "max", max(r["date"] for r in rows))
