import os, requests
from flask import Flask, request
import anthropic
app = Flask(__name__)
client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
BOT_TOKEN = os.environ.get("TELEGRAM_TOKEN") or os.environ.get("BOT_TOKEN")

def get_live_price():
    try:
        r = requests.get("https://api.gold-api.com/price/XAU", timeout=10)
        return float(r.json()["price"])
    except:
        return None

def get_indicators():
    try:
        url = "https://query1.finance.yahoo.com/v8/finance/chart/GC=F?interval=1h&range=5d"
        headers = {"User-Agent": "Mozilla/5.0"}
        d = requests.get(url, headers=headers, timeout=10).json()
        res = d["chart"]["result"][0]
        closes = [c for c in res["indicators"]["quote"][0]["close"] if c]
        highs = res["indicators"]["quote"][0]["high"]
        lows = res["indicators"]["quote"][0]["low"]
        gains, losses = [], []
        for i in range(1, 15):
            diff = closes[-15+i] - closes[-16+i]
            gains.append(max(diff, 0)); losses.append(max(-diff, 0))
        rs = (sum(gains)/14) / (sum(losses)/14 + 0.0001)
        rsi = 100 - (100/(1+rs))
        trs = []
        for i in range(-14, 0):
            trs.append(highs[i]-lows[i])
        atr = sum(trs)/len(trs)
        return rsi, atr, max(highs[-24:]), min(lows[-24:])
    except:
        return None, None, None, None

def ask_claude(user_prompt):
    price = get_live_price()
    rsi, atr, high24, low24 = get_indicators()
    if price is None:
        return "Live price unavailable, try again in 1 min."
    if rsi is None:
        rsi, atr = 50.0, 12.0
    prompt = f"""
    You are a Gold scalping analyst. LIVE DATA (do NOT use any other price):
    - Live XAUUSD: ${price:.2f}
    - RSI(14) 1H: {rsi:.1f} ( >70 overbought, <30 oversold)
    - ATR(14) 1H: ${atr:.2f}
    - 24H High: ${high24:.2f}, 24H Low: ${low24:.2f}
    RULES:
    - If RSI > 70, bias SELL. If RSI < 30, bias BUY. Else follow trend vs 24H High/Low.
    - Entry must be within $3 of live price.
    - Stop Loss = Entry +/- 1x ATR (${atr:.2f})
    - Take Profit 1 = Entry +/- 1.5x ATR
    - Take Profit 2 = Entry +/- 2.5x ATR
    - NEVER say Insert, Check chart, Assume, e.g., [...]
    - Give EXACT numbers only.
    Format EXACTLY:
    Price: $...
    Bias: BUY/SELL
    RSI: ...
    Entry: $...
    SL: $... (-$... risk)
    TP1: $... (+$... reward)
    TP2: $... (+$... reward)
    Support: $...
    Resistance: $...
    Reason: 2 lines only
    User: {user_prompt}
    """
    msg = client.messages.create(model="claude-sonnet-5-5", max_tokens=700, messages=[{"role":"user","content":prompt}])
    return msg.content[0].text

@app.route("/webhook", methods=["POST"])
def webhook():
    data = request.get_json()
    if "message" in data and "text" in data["message"]:
        chat_id = data["message"]["chat"]["id"]
        text = data["message"]["text"].lower()
        if "/start" in text:
            reply = "👋 Gold Bot is live with Claude! Send me: XAUUSD analysis"
        else:
            reply = ask_claude(text)
        requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json={"chat_id": chat_id, "text": reply})
    return "ok"

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
