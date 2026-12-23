import json
import re
from datetime import datetime, timezone, timedelta
import requests
from bs4 import BeautifulSoup

# 台灣時區 (UTC+8)
TW_TZ = timezone(timedelta(hours=8))
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
}

def load_existing_data(path="courses.json"):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"last_updated": None, "status": "init", "courses": []}

def fetch_isha_longjing():
    """
    抓取中華民國工業安全衛生協會 (ISHA) - 鎖定「台中職訓龍井教室」
    """
    url = "https://isha.org.tw/Msite/tech/TTST.aspx"
    courses = []
    errors = []

    try:
        session = requests.Session()
        res = session.get(url, headers=HEADERS, timeout=25)
        res.raise_for_status()
        res.encoding = res.apparent_encoding or "utf-8"

        soup = BeautifulSoup(res.text, "html.parser")
        # 遍歷所有表格列，篩選包含「龍井」或「台中職訓龍井教室」的開課資料
        rows = soup.find_all("tr")
        for tr in rows:
            text = tr.get_text(" ", strip=True)
            if "龍井" not in text:
                continue

            cols = [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
            if len(cols) < 4:
                continue

            # 嘗試擷取報名連結
            link_tag = tr.find("a", href=True)
            link = link_tag["href"] if link_tag else url
            if link.startswith("/"):
                link = "https://isha.org.tw" + link
            elif not link.startswith("http"):
                link = "https://isha.org.tw/Msite/tech/" + link

            # 嘗試從文字中辨識費用 (例如: 3,500 或 $3500)
            fee_match = re.search(r"(\d{1,3}(?:,\d{3})+|\$\s?\d+)", text)
            fee = fee_match.group(1) if fee_match else "詳見官網"

            courses.append({
                "org": "龍井工安協會",
                "category": "職業安全衛生",
                "name": cols[1] if len(cols) > 1 else cols[0],
                "date": cols[2] if len(cols) > 2 else "詳見官網",
                "time": "平日/假日(見簡章)",
                "location": "台中職訓龍井教室",
                "fee": fee,
                "status": "報名中" if "額滿" not in text else "已額滿",
                "url": link,
            })
    except Exception as e:
        errors.append(f"ISHA 抓取失敗: {str(e)}")

    return courses, errors

def fetch_cpc_taichung():
    """
    抓取中國生產力中心中區服務處 (CPC) - 鎖定「職業安全衛生學院」與「消防安全學院」
    """
    base_url = "https://tc.cpc.org.tw/"
    courses = []
    errors = []

    try:
        res = requests.get(base_url, headers=HEADERS, timeout=25)
        res.raise_for_status()
        res.encoding = res.apparent_encoding or "utf-8"

        soup = BeautifulSoup(res.text, "html.parser")
        target_keywords = ["職業安全", "職安", "消防安全", "消防"]

        # 收集首頁或列表連結中包含職安/消防學院的課程
        for a in soup.find_all("a", href=True):
            title = a.get_text(" ", strip=True)
            if not title or len(title) < 4:
                continue
            if any(kw in title for kw in target_keywords):
                href = a["href"]
                if href.startswith("/"):
                    href = base_url.rstrip("/") + href
                elif not href.startswith("http"):
                    href = base_url + href

                cat = "消防安全學院" if "消防" in title else "職業安全衛生學院"
                courses.append({
                    "org": "中國生產力中心",
                    "category": cat,
                    "name": title,
                    "date": "請見課程詳情",
                    "time": "詳見官網",
                    "location": "中區服務處(台中)",
                    "fee": "詳見官網",
                    "status": "開放查詢",
                    "url": href,
                })

        # 去除重複 URL
        seen = set()
        unique_courses = []
        for c in courses:
            if c["url"] not in seen:
                seen.add(c["url"])
                unique_courses.append(c)
        courses = unique_courses

    except Exception as e:
        errors.append(f"CPC 抓取失敗: {str(e)}")

    return courses, errors

def main():
    now_str = datetime.now(TW_TZ).strftime("%Y-%m-%d %H:%M")
    existing = load_existing_data()

    isha_courses, isha_err = fetch_isha_longjing()
    cpc_courses, cpc_err = fetch_cpc_taichung()

    all_errors = isha_err + cpc_err
    new_courses = isha_courses + cpc_courses

    # 防呆機制：如果兩家都抓到 0 筆，保留舊資料並標註異常
    if len(new_courses) == 0:
        existing["status"] = "warning"
        existing["last_attempt"] = now_str
        existing["errors"] = all_errors or ["未抓取到符合條件的課程，可能網站結構已變更或連線受阻"]
        with open("courses.json", "w", encoding="utf-8") as f:
            json.dump(existing, f, ensure_ascii=False, indent=2)
        print("抓取結果為 0 筆，已保留原有資料。")
        return

    output = {
        "last_updated": now_str,
        "last_attempt": now_str,
        "status": "ok" if not all_errors else "partial",
        "errors": all_errors,
        "courses": new_courses,
    }

    with open("courses.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"更新成功！共寫入 {len(new_courses)} 筆課程。")

if __name__ == "__main__":
    main()