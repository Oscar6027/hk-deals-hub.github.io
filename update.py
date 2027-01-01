import os, json, urllib.request, xml.etree.ElementTree as ET, re, html
from datetime import datetime, timedelta

API_KEY = os.environ.get("AI_API_KEY")
TODAY = datetime.now().strftime("%Y-%m-%d")
FALLBACK_EXPIRE = (datetime.now() + timedelta(days=45)).strftime("%Y-%m-%d")

# 只採集純粹的優惠著數網、玩樂平台及精準優惠活動（徹底砍掉綜合新聞源）
FEEDS = [
    ("JetsoClub 著數俱樂部", "https://www.jetsoclub." + "com/feed/"),
    ("JetsoStation 免費情報", "https://jetsostation." + "com/feed/"),
    ("JetsoToday 今日著數", "https://www.jetsotoday." + "com/feed/"),
    ("GetJetso 著數網", "https://www.getjetso." + "com/feed/"),
    ("RunHotel 酒店餐飲優惠", "https://www.runhotel." + "hk/feed/"),
    ("FlyAgain 機票旅遊優惠", "https://flyagain." + "la/feed/"),
    ("MeetHK 旅遊著數", "https://www.meethk." + "com/feed/"),
    ("KKday 玩樂門票優惠", "https://news.google." + "com/rss/search?q=site:kkday.com+%E9%A6%99%E6%B8%AF&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("Klook 活動體驗優惠", "https://news.google." + "com/rss/search?q=site:klook.com+%E9%A6%99%E6%B8%AF&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("Trip.com 旅遊特價", "https://news.google." + "com/rss/search?q=site:trip.com+%E9%A6%99%E6%B8%AF&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("HKTVmall 網購優惠", "https://news.google." + "com/rss/search?q=site:hktvmall.com+%E5%84%AA%E6%83%A0&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("香港買一送一著數", "https://news.google." + "com/rss/search?q=%E9%A6%99%E6%B8%AF+%E8%B2%B7%E4%B8%80%E9%80%81%E4%B8%80+%E5%84%AA%E6%83%A0&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("香港免費換領著數", "https://news.google." + "com/rss/search?q=%E9%A6%99%E6%B8%AF+%E5%85%8D%E8%B2%BB%E6%8F%9B%E9%A0%98+OR+%E5%85%8D%E8%B2%BB%E9%80%81%E5%87%BA&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("香港期間限定店與市集", "https://news.google." + "com/rss/search?q=%E9%A6%99%E6%B8%AF+%E6%9C%9F%E9%96%93%E9%99%90%E5%AE%9A%E5%BA%97+OR+%E5%91%A8%E6%9C%AB%E5%B8%82%E9%9B%86&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("香港展覽與樂園活動", "https://news.google." + "com/rss/search?q=%E9%A6%99%E6%B8%AF+%E5%85%8D%E8%B2%BB%E5%B1%95%E8%A6%BD+OR+%E9%96%80%E7%A5%A8%E5%84%AA%E6%83%A0&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("電玩遊戲特賣情報", "https://gnn.gamer." + "com.tw/rss.xml")
]

# 雙重黑名單：直接攔截報紙新聞、八卦娛樂、社會政治財經與垃圾廣告
BAN_WORDS = [
    "緋聞", "離婚", "出軌", "整容", "車禍", "謀殺", "法庭", "被捕", "判監", "警方",
    "股票", "樓市", "恒指", "選舉", "立法會", "特首", "議員", "消委會", "旅發局",
    "藝人", "明星", "歌手", "拍拖", "分手", "懷孕", "去世", "逝世", "病逝",
    "文匯報", "大公報", "明報", "星島", "經濟日報", "RTHK", "香港電台", "無綫新聞"
]

def has_japanese(text):
    return bool(re.search(r"[\u3040-\u30ff]", text))

def is_junk(text):
    return has_japanese(text) or any(w in text for w in BAN_WORDS)

raw_items = []
headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

for source_name, feed_url in FEEDS:
    try:
        req = urllib.request.Request(feed_url, headers=headers)
        with urllib.request.urlopen(req, timeout=20) as res:
            root = ET.fromstring(res.read())
            for item in root.findall(".//item")[:100]:
                title = html.unescape((item.findtext("title") or "").strip())
                link = (item.findtext("link") or "").strip()
                desc_raw = item.findtext("description") or ""
                img_match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', desc_raw)
                img_url = img_match.group(1) if img_match else ""
                desc_clean = html.unescape(re.sub(r"<[^>]+>", "", desc_raw)).strip()
                desc_clean = re.sub(r"\s+", " ", desc_clean)[:110]
                if title and link and link.startswith("http") and not is_junk(title + desc_clean):
                    raw_items.append({
                        "source": source_name,
                        "title": title,
                        "link": link,
                        "img": img_url,
                        "desc": desc_clean
                    })
    except Exception as e:
        print(f"讀取 {source_name} 失敗:", e)

# 讀取舊資料時，順便洗掉所有含新聞字眼或過期的項目
try:
    with open("deals.json", "r", encoding="utf-8") as f:
        current_deals = [
            d for d in json.load(f)
            if d.get("expire", "9999-12-31") >= TODAY
            and d.get("link")
            and "&nbsp;" not in d.get("desc", "")
            and not is_junk(d.get("title", "") + d.get("desc", ""))
        ]
except Exception:
    current_deals = []

existing_links = {d["link"] for d in current_deals}
new_raw = [x for x in raw_items if x["link"] not in existing_links][:400]

batch_size = 35
url = "https://open." + "bigmodel.cn/api/paas/v4/chat/completions"

for start in range(0, len(new_raw), batch_size):
    batch = new_raw[start:start + batch_size]
    items_text = "\n".join([f"{i}: 標題={x['title']} | 來源={x['source']} | 摘要={x['desc']}" for i, x in enumerate(batch)])
    prompt = f"""
今天是 {TODAY}。你是嚴格的「優惠與活動過濾員」。請把以下情報翻譯改寫成地道香港繁體中文，**只保留真正有折扣、贈品、減價或可參與的線下活動，徹底剔除所有新聞報導、八卦娛樂及無關垃圾資訊**。
規則：
1. keep：true 或 false。凡是新聞報導、市場評論、八卦緋聞、社會時事、或無具體優惠/活動價值的廢話，一律設為 false；只有商戶優惠、免費領取、餐飲折扣、展覽市集活動、旅遊門票特價、電玩特賣才設為 true。
2. title_zh：簡潔吸引的繁體中文標題（去掉網站尾綴）。
3. desc_zh：45字以內的繁體摘要，寫出具體優惠或活動內容（勿重複標題）。
4. cat：food（餐飲超市）、game（電玩遊戲）、activity（展覽市集樂園旅遊活動）、deal（購物網購支付著數）。
5. dist：全港通用、九龍、港島、新界、線上。
6. brand：真實商戶/主辦方名稱。
7. expire：YYYY-MM-DD（今年是 {TODAY[:4]} 年），沒寫則填 "{FALLBACK_EXPIRE}"。

列表：
{items_text}

直接輸出純 JSON 陣列（不要 markdown）：
[{{"idx":0,"keep":true,"title_zh":"繁體標題","desc_zh":"優惠詳情","cat":"deal","dist":"全港通用","brand":"商戶名","expire":"YYYY-MM-DD"}}]
"""
    payload = json.dumps({
        "model": "glm-4-flash",
        "messages": [{"role": "user", "content": prompt}]
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json", "Authorization": f"Bearer {API_KEY}"})

    tag_map = {}
    try:
        with urllib.request.urlopen(req, timeout=45) as res:
            res_data = json.loads(res.read().decode("utf-8"))
            txt = res_data["choices"][0]["message"]["content"].strip().replace("```json", "").replace("```", "").strip()
            for obj in json.loads(txt):
                tag_map[obj["idx"]] = obj
    except Exception as e:
        print("AI 處理異常:", e)

    for i, item in enumerate(batch):
        info = tag_map.get(i, {})
        if info.get("keep") is False:
            continue
        title_zh = info.get("title_zh") or item["title"]
        desc_zh = info.get("desc_zh") or item["desc"] or "點擊前往官方頁面查看完整優惠與活動詳情。"
        if is_junk(title_zh + desc_zh):
            continue
        cat = info.get("cat") if info.get("cat") in {"food", "game", "activity", "deal"} else "deal"
        dist = info.get("dist") if info.get("dist") in {"全港通用", "九龍", "港島", "新界", "線上"} else "全港通用"
        brand = info.get("brand") or item["source"].split(" ")[0]
        exp = info.get("expire", "")
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", exp):
            exp = FALLBACK_EXPIRE
        if exp >= TODAY:
            current_deals.insert(0, {
                "cat": cat,
                "dist": dist,
                "brand": brand,
                "source": item["source"],
                "title": title_zh,
                "desc": desc_zh,
                "img": item["img"],
                "link": item["link"],
                "added": TODAY,
                "expire": exp
            })

with open("deals.json", "w", encoding="utf-8") as f:
    json.dump(current_deals[:10000], f, ensure_ascii=False, indent=2)
