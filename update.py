import os, json, urllib.request, xml.etree.ElementTree as ET, re
from datetime import datetime, timedelta

API_KEY = os.environ.get("AI_API_KEY")
TODAY = datetime.now().strftime("%Y-%m-%d")
FALLBACK_EXPIRE = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")

FEEDS = [
    ("JetsoClub 著數俱樂部", "https://www.jetsoclub." + "com/feed/"),
    ("JetsoStation 免費情報", "https://jetsostation." + "com/feed/"),
    ("JetsoToday 今日著數", "https://www.jetsotoday." + "com/feed/"),
    ("GetJetso 著數網", "https://www.getjetso." + "com/feed/"),
    ("RunHotel 旅遊餐飲優惠", "https://www.runhotel." + "hk/feed/"),
    ("U Lifestyle 港生活優惠", "https://hk.ulifestyle." + "com.hk/rss/all"),
    ("Steam 官方特賣情報", "https://store.steampowered." + "com/feeds/news/"),
    ("香港政府活動新聞", "https://info.gov." + "hk/gia/general/ctoday.xml")
]

raw_items = []
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

for source_name, feed_url in FEEDS:
    try:
        req = urllib.request.Request(feed_url, headers=headers)
        with urllib.request.urlopen(req, timeout=20) as res:
            xml_data = res.read()
            root = ET.fromstring(xml_data)
            for item in root.findall(".//item")[:50]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                desc_raw = item.findtext("description") or ""
                desc_clean = re.sub(r"<[^>]+>", "", desc_raw).strip()
                desc_clean = re.sub(r"\s+", " ", desc_clean)[:130]
                if title and link and link.startswith("http"):
                    raw_items.append({
                        "source": source_name,
                        "title": title,
                        "link": link,
                        "desc": desc_clean + ("..." if len(desc_clean) >= 130 else "")
                    })
    except Exception as e:
        print(f"讀取 {source_name} 失敗:", e)

# 讀取現有資料，自動刪除已經過期（expire < TODAY）的項目
try:
    with open("deals.json", "r", encoding="utf-8") as f:
        current_deals = [d for d in json.load(f) if d.get("expire", "9999-12-31") >= TODAY and d.get("link")]
except Exception:
    current_deals = []

existing_links = {d["link"] for d in current_deals}
new_raw = [x for x in raw_items if x["link"] not in existing_links][:120]

batch_size = 30
url = "https://open." + "bigmodel.cn/api/paas/v4/chat/completions"

for start in range(0, len(new_raw), batch_size):
    batch = new_raw[start:start + batch_size]
    items_text = "\n".join([f"{i}: 標題={x['title']} | 摘要={x['desc']}" for i, x in enumerate(batch)])
    prompt = f"""
今天是 {TODAY}。請分析以下香港優惠與活動資訊，提取分類、地區、商戶名稱以及「真實過期日期」。
規則：
1. cat（分類）只能填：food（餐飲超市）、game（電玩遊戲）、activity（展覽市集樂園活動）、deal（購物信用卡生活交通）。
2. dist（地區）只能填：全港通用、九龍、港島、新界、線上。
3. brand（商戶）：提取真實公司/品牌/機構名（如 麥當勞、7-Eleven、百佳、Steam 等，若無則寫「香港情報」）。
4. expire（過期日期）：請仔細從標題或摘要尋找優惠截止日/活動結束日，轉換成 YYYY-MM-DD（注意今年年份是 {TODAY[:4]} 年）。如果寫「只限今日」就填 {TODAY}；如果完全沒提到具體截止日期，則填 "{FALLBACK_EXPIRE}"。

資料列表：
{items_text}

請直接輸出純 JSON 陣列（不要 markdown），格式：
[{{"idx":0,"cat":"food","dist":"全港通用","brand":"商戶名","expire":"YYYY-MM-DD"}}]
"""
    payload = json.dumps({
        "model": "glm-4-flash",
        "messages": [{"role": "user", "content": prompt}]
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json", "Authorization": f"Bearer {API_KEY}"})

    tag_map = {}
    try:
        with urllib.request.urlopen(req, timeout=35) as res:
            res_data = json.loads(res.read().decode("utf-8"))
            txt = res_data["choices"][0]["message"]["content"].strip().replace("```json", "").replace("```", "").strip()
            for obj in json.loads(txt):
                tag_map[obj["idx"]] = obj
    except Exception as e:
        print("AI 批次解析異常:", e)

    for i, item in enumerate(batch):
        info = tag_map.get(i, {})
        cat = info.get("cat") if info.get("cat") in {"food", "game", "activity", "deal"} else "deal"
        dist = info.get("dist") if info.get("dist") in {"全港通用", "九龍", "港島", "新界", "線上"} else "全港通用"
        brand = info.get("brand") or item["title"].split("：")[0][:10]
        exp = info.get("expire", "")
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", exp):
            exp = FALLBACK_EXPIRE
        if exp >= TODAY:
            current_deals.insert(0, {
                "cat": cat,
                "dist": dist,
                "brand": brand,
                "source": item["source"],
                "title": item["title"],
                "desc": item["desc"] or "點擊下方「查看原文」前往官方情報頁面查看完整海報、優惠詳情及領取方式。",
                "link": item["link"],
                "expire": exp
            })

with open("deals.json", "w", encoding="utf-8") as f:
    json.dump(current_deals[:10000], f, ensure_ascii=False, indent=2)



