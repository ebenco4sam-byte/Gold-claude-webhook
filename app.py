import os
import requests
from flask import Flask, request, jsonify

app = Flask(__name__)

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

def get_live_price():
    urls = [
        "https://api.binance.com/api/v3/ticker/price?symbol=PAXGUSDT",
        "https://api.binance.com/api/v3/ticker/price?symbol=XAUUSDT",
        "https://api.binance.us/api/v3/ticker/price?symbol=PAXGUSDT",
    ]
    for u in urls:
        try:
            r = requests.get(u, timeout=10)
            p = float(r.json().get("price", 0))
            if p > 100:
                return p
        except Exception:
            pass
    try:
        r = requests.get("https://data-asg.goldprice.org/dbXRates/USD", timeout=10)
        items = r.json().get("items", [])
        if items:
            p = float(items[0].get("xauPrice", 0))
            if p > 100:
                return p
    except Exception:
        pass
    try:
        r = requests.get(
            "https://query1.finance.yahoo.com/v8/finance/chart/GC=F",
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=10
        )
        p = float(r.json()["chart"]["result"][0]["meta"]["regularMarketPrice"])
        if p > 100:
            return p
    except Exception:
        pass
    return None
def get_indicators():
    try:
        r = requests.get(
            "https://api.binance.com/api/v3/ticker/24hr?symbol=XAUUSDT",
            timeout=10
        )
        d = r.json()
        high24 = float(d.get("highPrice", 0)) or None
        low24 = float(d.get("lowPrice", 0)) or None
        # Simple RSI proxy from 24h change - safe fallback
        change = float(d.get("priceChangePercent", 0) or 0)
        rsi = 50.0 + max(-40, min(40, change * 4))
        atr = (high24 - low24) * 0.15 if high24 and low24 else 12.0
        return rsi, atr, high24, low24
    except Exception:
        return None, None, None, None

def safe_values(price):
    rsi, atr, high24, low24 = get_indicators()
    if rsi is None:
        rsi = 50.0
    if atr is None or atr == 0:
        atr = 12.0
    if high24 is None:
        high24 = price
    if low24 is None:
        low24 = price
    return float(rsi), float(atr), float(high24), float(low24)

def build_signal(price):
    rsi, atr, high24, low24 = safe_values(price)
    if rsi > 70:
        bias = "SELL"
    elif rsi < 30:
        bias = "BUY"
    elif price > (high24 + low24) / 2:
        bias = "BUY"
    else:
        bias = "SELL"
    entry = float(price)
    if bias == "BUY":
        sl = entry - atr
        tp1 = entry + atr * 1.5
        tp2 = entry + atr * 2.5
    else:
        sl = entry + atr
        tp1 = entry - atr * 1.5
        tp2 = entry - atr * 2.5
    return {
        "bias": bias,
        "price": round(entry, 2),
        "rsi": round(rsi, 1),
        "entry": round(entry, 2),
        "sl": round(sl, 2),
        "tp1": round(tp1, 2),
        "tp2": round(tp2, 2),
        "support": round(low24, 2),
        "resistance": round(high24, 2),
    }

def send_telegram(text):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            json={"chat_id": TELEGRAM_CHAT_ID, "text": text},
            timeout=10
        )
    except Exception:
        pass
def ask_claude(prompt):
    if not ANTHROPIC_API_KEY:
        return "Claude key not set"
    try:
        r = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-sonnet-5-5",
                "max_tokens": 500,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=60
        )
        d = r.json()
        parts = []
        for block in d.get("content", []):
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        text = "".join(parts).strip()
        if text:
            return text
        return f"Claude raw: {str(d)[:500]}"
    except Exception as e:
        return f"Claude error: {e}"
    

@app.route("/", methods=["GET"])
def home():
    return jsonify({"status": "ok", "service": "Gold-claude-webhook"})

@app.route("/signal", methods=["GET"])
def signal():
    try:
        price = get_live_price()
        if price is None:
            return jsonify({"bias": "NONE", "reason": "price unavailable"})
        return jsonify(build_signal(price))
    except Exception as e:
        return jsonify({"bias": "NONE", "reason": str(e)})
@app.route("/test", methods=["GET"])
def test():
    try:
        price = get_live_price()
        if price is None:
            return jsonify({"status": "error", "reason": "price unavailable"})
        sig = build_signal(price)
        prompt = f"Gold test alert. Live price {sig['price']}, RSI {sig['rsi']}, Bias {sig['bias']}, Entry {sig['entry']}, SL {sig['sl']}, TP1 {sig['tp1']}, TP2 {sig['tp2']}. Reply in 3 short lines: Bias, Entry/SL/TP, 1-line reason."
        analysis = ask_claude(prompt)
        msg = f"🥇 GOLD SIGNAL\nBias: {sig['bias']}\nEntry: {sig['entry']}\nSL: {sig['sl']}\nTP1: {sig['tp1']} | TP2: {sig['tp2']}\n\n{analysis}"
        send_telegram(msg)
        return jsonify({"status": "ok", "signal": sig, "analysis": analysis})
    except Exception as e:
        return jsonify({"status": "error", "reason": str(e)})
@app.route("/webhook", methods=["POST"])
def webhook():
    try:
        data = request.get_json(force=True, silent=True) or {}
        price = get_live_price()
        if price is None:
            return jsonify({"status": "error", "reason": "price unavailable"})
        sig = build_signal(price)
        prompt = (
            f"Gold XAUUSD alert: {data}. "
            f"Live price {sig['price']}, RSI {sig['rsi']}, "
            f"24H High {sig['resistance']}, 24H Low {sig['support']}, "
            f"Bias {sig['bias']}, Entry {sig['entry']}, "
            f"SL {sig['sl']}, TP1 {sig['tp1']}, TP2 {sig['tp2']}. "
            "Reply in 3 short lines: Bias, Entry/SL/TP, 1-line reason."
        )
        analysis = ask_claude(prompt)
        if "low conviction" in analysis.lower():
            return jsonify({"status": "skipped", "reason": "low conviction", "signal": sig, "analysis": analysis})
        msg = f"🥇 GOLD SIGNAL\nBias: {sig['bias']}\nEntry: {sig['entry']}\nSL: {sig['sl']}\nTP1: {sig['tp1']} | TP2: {sig['tp2']}\n\n{analysis}"
        send_telegram(msg + "\n\n" + analysis)
        return jsonify({"status": "ok", "signal": sig, "analysis": analysis})
    except Exception as e:
        return jsonify({"status": "error", "reason": str(e)})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
