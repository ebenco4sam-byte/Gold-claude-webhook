import os
import requests
from flask import Flask, request, jsonify

app = Flask(__name__)

CLAUDE_API_KEY = os.environ.get("CLAUDE_API_KEY", "")
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

def send_telegram(message):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print("Telegram not configured")
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    try:
        requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": message}, timeout=10)
    except Exception as e:
        print(f"Telegram error: {e}")

def ask_claude(data):
    action = data.get("action", "UNKNOWN")
    symbol = data.get("symbol", "XAUUSD")
    price = data.get("price", 0)
    rsi = data.get("rsi", 0)
    ema50 = data.get("ema50", 0)
    ema200 = data.get("ema200", 0)
    atr = data.get("atr", 0)
    sl = data.get("sl", 0)
    tp = data.get("tp", 0)

    prompt = f"""
You are a strict Gold trading filter. TradingView gave a {action} signal.
Data:
- Symbol: {symbol}
- Price: {price}
- RSI: {rsi}
- EMA 50: {ema50}
- EMA 200: {ema200}
- ATR: {atr}
- Proposed SL: {sl}
- Proposed TP: {tp} (3R)
Rules:
1. Only APPROVE if trend matches: BUY needs price > EMA200 and EMA50 > EMA200. SELL needs opposite.
2. Only APPROVE if RSI is not extreme: BUY needs RSI 45-65, SELL needs 35-55.
3. REJECT if RSI > 70 or < 30.
4. REJECT if price is too far from EMA50 (more than 2x ATR away) - chasing.
Reply in EXACT format:
DECISION: APPROVE or REJECT
REASON: One sentence.
"""
    headers = {
        "x-api-key": CLAUDE_API_KEY,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json"
    }
    payload = {
        "model": "claude-sonnet-4-20250514",
        "max_tokens": 200,
        "messages": [{"role": "user", "content": prompt}]
    }
    try:
        r = requests.post("https://api.anthropic.com/v1/messages", headers=headers, json=payload, timeout=30)
        j = r.json()
        text = j["content"][0]["text"]
        return text
    except Exception as e:
        return f"DECISION: ERROR\nREASON: Claude API failed: {e}"

@app.route("/", methods=["GET"])
def home():
    return "Gold Claude Webhook is LIVE", 200

@app.route("/webhook", methods=["POST"])  
def webhook():
    try:*

      
        data = request.get_json(force=True)
        print(f"Received: {data}")
    except Exception as e:
        return jsonify({"error": str(e)}), 400
    claude_answer = ask_claude(data)
    msg = f"GOLD SIGNAL\n\nTradingView: {data.get('action')} @ {data.get('price')}\nSL: {data.get('sl')}\nTP: {data.get('tp')}\nRSI: {data.get('rsi')}\n\nCLAUDE:\n{claude_answer}\n\nThis is NOT financial advice. Check chart before trading."
    send_telegram(msg)
    return jsonify({"status": "ok", "claude": claude_answer}), 200

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
