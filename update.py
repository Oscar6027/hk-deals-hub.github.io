import os, json, urllib.request
from datetime import datetime, timedelta

API_KEY = os.environ.get("AI_API_KEY")
TODAY = datetime.now().strftime("%Y-%m-%d")
DEFAULT_EXPIRE = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")

try:
    with open("deals.json", "r", encoding="utf-8") as f:
        current_deals = [d for d in json.load(f) if d.get("expire", "9999-12-31") >= TODAY and d.get("title") != "系統初始化完成"]
except Exception:
    current_deals = []

prompt = f"""
今天是 {TODAY}（注意年份是 2027 年）。請提供 8 條香港常見連鎖品牌、商場、美食或電玩平台的最新優惠與活動，必須平均涵蓋以下四個分類：
- activity（香港活動，如西九文化區、迪士尼、海濱市集等）
- deal（生活優惠，如超市、電子支付、商場積分、交通優惠）
- game（電玩遊戲，如 Steam、PS5、Switch、Roblox）
- food（美食著數，如麥當勞、KFC、手搖飲品、連鎖快餐）
地區（dist）只能填：全港通用、九龍、港島、新界、線上。
截止日期（expire）必須晚於 {TODAY}（例如 {DEFAULT_EXPIRE}）。
請直接輸出純 JSON 陣列，不要任何 markdown 標記或解釋文字，格式如下：
[{{"cat":"food","dist":"全港通用","title":"標題","desc":"簡短內容","expire":"{DEFAULT_EXPIRE}"}}]
"""

host = "https://open." + "bigmodel.cn"
path = "/api/paas/v4/chat/completions"
url = host + path

payload = json.dumps({
    "model": "glm-4-flash",
    "messages": [{"role": "user", "content": prompt}]
}).encode("utf-8")

req = urllib.request.Request(
    url,
    data=payload,
    headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {API_KEY}"
    }
)

try:
    with urllib.request.urlopen(req) as res:
        data = json.loads(res.read().decode("utf-8"))
        text = data["choices"][0]["message"]["content"].strip()
        text = text.replace("```json", "").replace("```", "").strip()
        new_deals = json.loads(text)
        
        existing_titles = {d["title"] for d in current_deals}
        for item in new_deals:
            if not item.get("expire") or item["expire"] < TODAY:
                item["expire"] = DEFAULT_EXPIRE
            if item["title"] not in existing_titles:
                current_deals.insert(0, item)
except Exception as e:
    print("更新失敗:", e)

with open("deals.json", "w", encoding="utf-8") as f:
    json.dump(current_deals[:40], f, ensure_ascii=False, indent=2)
