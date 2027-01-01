import os, json, urllib.request, xml.etree.ElementTree as ET, re
from datetime import datetime, timedelta

API_KEY = os.environ.get("AI_API_KEY")
TODAY = datetime.now().strftime("%Y-%m-%d")
DEFAULT_EXPIRE = (datetime.now() + timedelta(days=14)).strftime("%Y-%m-%d")

# 香港真實著數網與電玩情報 RSS 來源
FEEDS = [
    ("JetsoClub 著數俱樂部", "https://jetsoclub.com"),
    ("JetsoStation 免費情報", "https://jetsostation.com"),
    ("JetsoToday 今日著數", "https://jetsotoday.com"),
    ("Steam 官方特賣情報", "https://steampowered.com")
]

raw_items = []
headers = {"User-Agent": "Mozilla/5.0"}

for source_name, feed_url in FEEDS:
    try:
        req = urllib.request.Request(feed_url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as res:
            xml_data = res.read()
            root = ET.fromstring(xml_data)
            for item in root.findall(".//item")[:12]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                desc_raw = item.findtext("description") or ""
                desc_clean = re.sub(r"<[^>]+>", "", desc_raw).strip()
                desc_clean = re.sub(r"\s+", " ", desc_clean)[:95]
                if title and link:
                    raw_items.append({
                        "source": source_name,
                        "title": title,
                        "link": link,
                        "desc": desc_clean + ("..." if len(desc_clean) >= 95 else "")
                    })
    except Exception as e:
        print(f"讀取 {source_name} 失敗:", e)

# 讀取舊有且未過期的真實資料
try:
    with open("deals.json", "r", encoding="utf-8") as f:
        current_deals = [d for d in json.load(f) if d.get("expire", "9999-12-31") >= TODAY and d.get("link")]
except Exception:
    current_deals = []

existing_links = {d["link"] for d in current_deals}
new_raw = [x for x in raw_items if x["link"] not in existing_links][:25]

if new_raw:
    titles_text = "\n".join([f"{i}: {x['title']}" for i, x in enumerate(new_raw)])
    prompt = f"""
請幫我把以下香港最新優惠標題分類，並提取品牌名稱和適用地區。
分類（cat）只能填：
- food（餐飲、快餐、超市、零食、飲品）
- game（電玩、Steam、PS5、Switch、遊戲）
- activity（展覽、市集、樂園、演出、節日活動）
- deal（購物、信用卡、支付回贈、生活百貨、交通）
地區（dist）只能填：全港通用、九龍、港島、新界、線上。
品牌（brand）請從標題提取真實商戶/公司名（如 麥當勞、大家樂、7-Eleven、百佳、Steam 等，若無則寫「香港情報」）。

標題列表：
{titles_text}

請直接輸出純 JSON 陣列（不要 markdown），格式：
[{{"idx":0,"cat":"food","dist":"全港通用","brand":"商戶名"}}]
"""
    url = "https://open." + "bigmodel.cn/api/paas/v4/chat/completions"
    payload = json.dumps({
        "model": "glm-4-flash",
        "messages": [{"role": "user", "content": prompt}]
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json", "Authorization": f"Bearer {API_KEY}"})

    tag_map = {}
    try:
        with urllib.request.urlopen(req, timeout=25) as res:
            res_data = json.loads(res.read().decode("utf-8"))
            txt = res_data["choices"][0]["message"]["content"].strip().replace("```json", "").replace("```", "").strip()
            for obj in json.loads(txt):
                tag_map[obj["idx"]] = obj
    except Exception as e:
        print("AI 分類異常:", e)

    for i, item in enumerate(new_raw):
        info = tag_map.get(i, {})
        cat = info.get("cat") if info.get("cat") in {"food", "game", "activity", "deal"} else "deal"
        dist = info.get("dist") if info.get("dist") in {"全港通用", "九龍", "港島", "新界", "線上"} else "全港通用"
        brand = info.get("brand") or item["title"].split("：")[0][:10]
        current_deals.insert(0, {
            "cat": cat,
            "dist": dist,
            "brand": brand,
            "source": item["source"],
            "title": item["title"],
            "desc": item["desc"] or "點擊下方按鈕前往官方情報頁面查看完整優惠詳情及條款。",
            "link": item["link"],
            "expire": DEFAULT_EXPIRE
        })

with open("deals.json", "w", encoding="utf-8") as f:
    json.dump(current_deals[:120], f, ensure_ascii=False, indent=2)

