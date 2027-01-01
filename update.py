import os, json, urllib.request, xml.etree.ElementTree as ET, re
from datetime import datetime, timedelta

API_KEY = os.environ.get("AI_API_KEY")
TODAY = datetime.now().strftime("%Y-%m-%d")
FALLBACK_EXPIRE = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")

# 多平台採集源：涵蓋香港著數網、KKday、Trip.com、Klook、OpenRice 及電玩情報
FEEDS = [
    ("JetsoClub 著數俱樂部", "https://www.jetsoclub." + "com/feed/"),
    ("JetsoStation 免費情報", "https://jetsostation." + "com/feed/"),
    ("JetsoToday 今日著數", "https://www.jetsotoday." + "com/feed/"),
    ("GetJetso 著數網", "https://www.getjetso." + "com/feed/"),
    ("KKday 玩樂優惠", "https://news.google." + "com/rss/search?q=KKday+%E9%A6%99%E6%B8%AF+%E5%84%AA%E6%83%A0&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("Trip.com 旅遊著數", "https://news.google." + "com/rss/search?q=Trip.com+%E9%A6%99%E6%B8%AF+%E5%84%AA%E6%83%A0&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("Klook 活動特惠", "https://news.google." + "com/rss/search?q=Klook+%E9%A6%99%E6%B8%AF+%E5%84%AA%E6%83%A0&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("OpenRice 餐飲著數", "https://news.google." + "com/rss/search?q=OpenRice+%E9%A6%99%E6%B8%AF+%E5%84%AA%E6%83%A0&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("巴哈姆特電玩情報", "https://gnn.gamer." + "com.tw/rss.xml"),
    ("香港政府活動新聞", "https://info.gov." + "hk/gia/general/ctoday.xml")
]

def has_japanese(text):
    return bool(re.search(r"[\u3040-\u30ff]", text))

raw_items = []
headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

for source_name, feed_url in FEEDS:
    try:
        req = urllib.request.Request(feed_url, headers=headers)
        with urllib.request.urlopen(req, timeout=20) as res:
            root = ET.fromstring(res.read())
            for item in root.findall(".//item")[:30]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                desc_raw = item.findtext("description") or ""
                # 嘗試提取文章內的封面圖片網址
                img_match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', desc_raw)
                img_url = img_match.group(1) if img_match else ""
                desc_clean = re.sub(r"<[^>]+>", "", desc_raw).strip()
                desc_clean = re.sub(r"\s+", " ", desc_clean)[:120]
                if title and link and link.startswith("http"):
                    raw_items.append({
                        "source": source_name,
                        "title": title,
                        "link": link,
                        "img": img_url,
                        "desc": desc_clean
                    })
    except Exception as e:
        print(f"讀取 {source_name} 失敗:", e)

try:
    with open("deals.json", "r", encoding="utf-8") as f:
        current_deals = [
            d for d in json.load(f)
            if d.get("expire", "9999-12-31") >= TODAY
            and d.get("link")
            and not has_japanese(d.get("title", "") + d.get("desc", ""))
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
今天是 {TODAY}。請處理以下多平台情報，**全部翻譯並改寫成地道香港繁體中文**（嚴禁保留日文假名）。
規則：
1. title_zh：通順吸引的繁體中文標題（去掉多餘媒體尾綴）。
2. desc_zh：55 字以內的繁體中文摘要。
3. cat：只能填 food（餐飲超市）、game（電玩遊戲）、activity（旅遊樂園展覽市集活動）、deal（購物信用卡生活交通）。
4. dist：只能填 全港通用、九龍、港島、新界、線上。
5. brand：提取真實商戶/平台名（繁體中文，如 KKday、Trip.com、Klook、麥當勞、Steam 等）。
6. expire：尋找真實截止日，格式 YYYY-MM-DD（今年是 {TODAY[:4]} 年），沒寫則填 "{FALLBACK_EXPIRE}"。

資料列表：
{items_text}

直接輸出純 JSON 陣列（不要 markdown）：
[{{"idx":0,"title_zh":"繁體標題","desc_zh":"繁體摘要","cat":"activity","dist":"全港通用","brand":"商戶名","expire":"YYYY-MM-DD"}}]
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
        title_zh = info.get("title_zh") or item["title"]
        desc_zh = info.get("desc_zh") or item["desc"] or "點擊查看官方頁面完整優惠詳情與條款。"
        if has_japanese(title_zh + desc_zh):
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
                "expire": exp
            })

with open("deals.json", "w", encoding="utf-8") as f:
    json.dump(current_deals[:10000], f, ensure_ascii=False, indent=2)






