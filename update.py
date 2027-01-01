import os, json, urllib.request, xml.etree.ElementTree as ET, re
from datetime import datetime, timedelta

API_KEY = os.environ.get("AI_API_KEY")
TODAY = datetime.now().strftime("%Y-%m-%d")
FALLBACK_EXPIRE = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")

# 全面採集香港各類活動、美食、購物及電玩情報（剔除八卦雜訊源）
FEEDS = [
    ("JetsoClub 著數俱樂部", "https://www.jetsoclub." + "com/feed/"),
    ("JetsoStation 免費情報", "https://jetsostation." + "com/feed/"),
    ("JetsoToday 今日著數", "https://www.jetsotoday." + "com/feed/"),
    ("GetJetso 著數網", "https://www.getjetso." + "com/feed/"),
    ("香港週末好去處與市集", "https://news.google." + "com/rss/search?q=%E9%A6%99%E6%B8%AF+%E5%A5%BD%E5%8E%BB%E8%99%95+OR+%E5%B8%82%E9%9B%86+OR+%E5%B1%95%E8%A6%BD&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("香港商場活動與聯乘", "https://news.google." + "com/rss/search?q=%E9%A6%99%E6%B8%AF+%E5%95%86%E5%A0%B4%E6%B4%BB%E5%8B%95+OR+%E6%9C%9F%E9%96%93%E9%99%90%E5%AE%9A+OR+NAMCO&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("旅遊玩樂優惠", "https://news.google." + "com/rss/search?q=(KKday+OR+Klook+OR+Trip.com)+%E9%A6%99%E6%B8%AF+%E5%84%AA%E6%83%A0&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("香港餐飲美食著數", "https://news.google." + "com/rss/search?q=%E9%A6%99%E6%B8%AF+%E7%BE%8E%E9%A3%9F%E5%84%AA%E6%83%A0+OR+%E8%B2%B7%E4%B8%80%E9%80%81%E4%B8%80&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("電玩遊戲特賣情報", "https://gnn.gamer." + "com.tw/rss.xml")
]

# 關鍵字黑名單：直接攔截八卦娛樂與無關新聞
BAN_WORDS = ["緋聞", "離婚", "出軌", "整容", "車禍", "謀殺", "法庭", "被捕", "股票", "樓市", "選舉", "立法會", "明星", "藝人", "歌手", "拍拖", "分手", "懷孕"]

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
            for item in root.findall(".//item")[:25]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                desc_raw = item.findtext("description") or ""
                img_match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', desc_raw)
                img_url = img_match.group(1) if img_match else ""
                desc_clean = re.sub(r"<[^>]+>", "", desc_raw).strip()
                desc_clean = re.sub(r"\s+", " ", desc_clean)[:120]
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

# 讀取現有資料時，同時清理過期項目及舊有的八卦/日文雜訊
try:
    with open("deals.json", "r", encoding="utf-8") as f:
        current_deals = [
            d for d in json.load(f)
            if d.get("expire", "9999-12-31") >= TODAY
            and d.get("link")
            and not is_junk(d.get("title", "") + d.get("desc", ""))
        ]
except Exception:
    current_deals = []

existing_links = {d["link"] for d in current_deals}
new_raw = [x for x in raw_items if x["link"] not in existing_links][:120]

batch_size = 25
url = "https://open." + "bigmodel.cn/api/paas/v4/chat/completions"

for start in range(0, len(new_raw), batch_size):
    batch = new_raw[start:start + batch_size]
    items_text = "\n".join([f"{i}: 原標題={x['title']} | 來源={x['source']} | 摘要={x['desc']}" for i, x in enumerate(batch)])
    prompt = f"""
今天是 {TODAY}。請嚴格篩選並整理以下情報，**全部翻譯改寫成地道香港繁體中文**。
篩選與分類規則：
1. keep：布林值（true 或 false）。**只要是娛樂八卦、明星私生活、社會罪案、政治財經新聞、非香港線下活動（如純台灣本土餐廳活動），一律設為 false 丟棄**；凡是香港各類線下活動（週末市集、展覽、商場活動、節日慶典、NAMCO公仔聯名、樂園優惠）、香港餐飲超市優惠、購物交通著數、或電玩遊戲特賣/更新，一律設為 true。
2. title_zh：通順吸引的繁體中文標題（去掉多餘媒體名稱尾綴）。
3. desc_zh：55 字以內的繁體中文摘要。
4. cat：只能填 food（餐飲超市）、game（電玩遊戲）、activity（所有香港活動、市集、展覽、樂園、商場聯乘）、deal（購物信用卡生活交通）。
5. dist：只能填 全港通用、九龍、港島、新界、線上。
6. brand：提取真實商戶/主辦方/平台名（繁體中文，如 西九文化區、KKday、Trip.com、NAMCO、麥當勞、Steam 等）。
7. expire：尋找真實截止日，格式 YYYY-MM-DD（今年是 {TODAY[:4]} 年），沒寫則填 "{FALLBACK_EXPIRE}"。

資料列表：
{items_text}

直接輸出純 JSON 陣列（不要 markdown）：
[{{"idx":0,"keep":true,"title_zh":"繁體標題","desc_zh":"繁體摘要","cat":"activity","dist":"全港通用","brand":"主辦方","expire":"YYYY-MM-DD"}}]
"""
    payload = json.dumps({
        "model": "glm-4-flash",
        "messages": [{"role": "user", "content": prompt}]
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json", "Authorization": f"Bearer {API_KEY}"})

    tag_map = {}
    try:
        with urllib.request.urlopen(req, timeout=40) as res:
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
        desc_zh = info.get("desc_zh") or item["desc"] or "點擊查看官方頁面完整活動與優惠詳情。"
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






