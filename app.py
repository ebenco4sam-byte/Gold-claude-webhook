import os
import requests
from flask import Flask, request, jsonify
import google.generativeai as genai

app = Flask(__name__)

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel("gemini-3.5-flash-lite")

def send_telegram(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": CHAT_ID, "text": text, "parse_mode": "Markdown"})

def ask_gemini(prompt):
    response = model.generate_content(prompt)
    return response.text

@app.route("/")
def home():
    return "Gold Bot is Live - Gemini Version"

@app.route("/webhook", methods=["POST"])
def webhook():
    data = request.get_json()
    if not data or "message" not in data:
        return jsonify({"ok": True})
    msg = data["message"]
    text = msg.get("text", "")
    chat_id = str(msg.get("chat", {}).get("id", ""))
    if chat_id != str(CHAT_ID):
        return jsonify({"ok": True})
    if text.lower() in ["/start", "hi", "hello"]:
        send_telegram("👋 Gold Bot is live with Gemini!\nSend me: *XAUUSD analysis* or any gold question.")
        return jsonify({"ok": True})
    prompt = f"""You are an expert Gold (XAUUSD) trading analyst. User asks: {text}
Give a clear plan: Trend, Key Levels (Support/Resistance), Entry, Stop Loss, Take Profit, Risk note. Keep it short, clear, for a beginner trader in Nigeria. Always warn: Not financial advice, manage risk."""
    try:
        answer = ask_gemini(prompt)
        send_telegram(answer[:4000])
    except Exception as e:
        send_telegram(f"Error: {e}")
    return jsonify({"ok": True})

@app.route("/analyze", methods=["GET"])
def analyze():
    prompt = "Give a fresh Gold XAUUSD analysis now: Trend, Support, Resistance, Entry, Stop Loss, Take Profit, and risk warning. Keep it short and clear."
    try:
        answer = ask_gemini(prompt)
        send_telegram("📊 *Daily Gold Analysis*\n\n" + answer[:4000])
        return jsonify({"ok": True, "sent": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
