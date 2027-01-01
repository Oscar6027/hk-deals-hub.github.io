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
    ("香港政府活動新聞", "https://info.gov." + "hk/gia/general/ctoday.xml"),
    ("Steam 官方特賣情報", "https://store.steampowered." + "com/feeds/news/"),
    ("巴哈姆特電玩情報", "https://gnn.gamer." + "com.tw/rss.xml")
]

raw_items = []
headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

for source_name, feed_url in FEEDS:
    try:
        req = urllib.request.Request(feed_url, headers=headers)
        with urllib.request.urlopen(req, timeout=20) as res:
            root = ET.fromstring(res.read())
            for item in root.findall(".//item")[:45]:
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
                        "desc": desc_clean
                    })
    except Exception as e:
        print(f"讀取 {source_name} 失敗:", e)

# 讀取舊資料時，清掉過期項目與未翻譯的日文殘留
try:
    with open("deals.json", "r", encoding="utf-8") as f:
        current_deals = [
            d for d in json.load(f)
            if d.get("expire", "9999-12-31") >= TODAY
            and d.get("link")
            and not re.search(r"[\u3040-\u30ff]", d.get("title", "") + d.get("desc", ""))
        ]
except Exception:
    current_deals = []

existing_links = {d["link"] for d in current_deals}
new_raw = [x for x in raw_items if x["link"] not in existing_links][:120]

batch_size = 25
url = "https://open." + "bigmodel.cn/api/paas/v4/chat/completions"

for start in range(0, len(new_raw), batch_size):
    batch = new_raw[start:start + batch_size]
    items_text = "\n".join([f"{i}: 原標題={x['title']} | 原摘要={x['desc']}" for i, x in enumerate(batch)])
    prompt = f"""
今天是 {TODAY}。請處理以下情報列表，無論原文是日文、英文或簡體中文，**必須全部翻譯並改寫成地道香港繁體中文**（嚴禁保留任何日文假名或外語句子）。
規則：
1. title_zh：翻譯成通順吸引的繁體中文標題。
2. desc_zh：翻譯並濃縮成 60 字以內的繁體中文摘要（若原摘要為空，則根據標題寫出簡短繁體說明）。
3. cat：只能填 food（餐飲超市）、game（電玩遊戲）、activity（展覽市集樂園活動）、deal（購物信用卡生活交通）。
4. dist：只能填 全港通用、九龍、港島、新界、線上。
5. brand：提取真實商戶/品牌/遊戲名（繁體中文，如 麥當勞、Steam、7-Eleven 等，若無則寫「精選情報」）。
6. expire：從內容尋找真實截止日期，格式 YYYY-MM-DD（今年是 {TODAY[:4]} 年），沒寫則填 "{FALLBACK_EXPIRE}"。

資料列表：
{items_text}

請直接輸出純 JSON 陣列（不要 markdown），格式：
[{{"idx":0,"title_zh":"繁體標題","desc_zh":"繁體摘要","cat":"food","dist":"全港通用","brand":"商戶名","expire":"YYYY-MM-DD"}}]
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
        print("AI 翻譯分類異常:", e)

    for i, item in enumerate(batch):
        info = tag_map.get(i, {})
        title_zh = info.get("title_zh") or item["title"]
        desc_zh = info.get("desc_zh") or item["desc"] or "點擊下方「查看原文」前往官方頁面查看完整詳情。"
        # 雙重保險：若翻譯失敗仍含日文假名則跳過不入庫
        if re.search(r"[\u3040-\u30ff]", title_zh + desc_zh):
            continue
        cat = info.get("cat") if info.get("cat") in {"food", "game", "activity", "deal"} else "deal"
        dist = info.get("dist") if info.get("dist") in {"全港通用", "九龍", "港島", "新界", "線上"} else "全港通用"
        brand = info.get("brand") or "精選商戶"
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
                "link": item["link"],
                "expire": exp
            })

with open("deals.json", "w", encoding="utf-8") as f:
    json.dump(current_deals[:10000], f, ensure_ascii=False, indent=2)




