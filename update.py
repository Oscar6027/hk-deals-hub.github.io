import os, json, urllib.request
from datetime import datetime

API_KEY = os.environ.get("AI_API_KEY")
TODAY = datetime.now().strftime("%Y-%m-%d")

try:
    with open("deals.json", "r", encoding="utf-8") as f:
        current_deals = [d for d in json.load(f) if d.get("expire", "9999-12-31") >= TODAY]
except Exception:
    current_deals = []

prompt = f"""
今天是 {TODAY}。請搜尋並提供 8 條目前香港最新且真實有效的優惠或活動，必須平均涵蓋以下四個分類：
- activity（香港活動）
- deal（生活優惠）
- game（電玩遊戲，如 Steam、PS5、Switch、Roblox）
- food（美食著數）
地區（dist）只能填：全港通用、九龍、港島、新界、線上。
截止日期（expire）格式必須為 YYYY-MM-DD 且晚於今天。
請直接輸出純 JSON 陣列，不要任何 markdown 標記或額外解釋文字，格式如下：
[{{"cat":"food","dist":"全港通用","title":"標題","desc":"簡短內容","expire":"2027-01-31"}}]
"""

host = "https://open." + "bigmodel.cn"
path = "/api/paas/v4/chat/completions"
url = host + path

payload = json.dumps({
    "model": "glm-4-flash",
    "messages": [{"role": "user", "content": prompt}],
    "tools": [{"type": "web_search", "web_search": {"enable": True}}]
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
            if item["title"] not in existing_titles:
                current_deals.insert(0, item)
except Exception as e:
    print("更新失敗:", e)

with open("deals.json", "w", encoding="utf-8") as f:
    json.dump(current_deals[:40], f, ensure_ascii=False, indent=2)
