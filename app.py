import asyncio
import os
import threading
from flask import Flask
import bot as my_bot

app = Flask(__name__)

@app.route('/')
def index():
    return "Bot is running"

@app.route('/health')
def health():
    # Этот эндпоинт должен пинговать UptimeRobot, чтобы Render не засыпал
    return "OK"

def run_bot():
    # Запускаем polling в отдельном потоке
    asyncio.run(my_bot.main())

if __name__ == "__main__":
    # Стартуем бота
    bot_thread = threading.Thread(target=run_bot, daemon=True)
    bot_thread.start()

    # Flask слушает порт, который даёт Render
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)