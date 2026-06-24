import telebot
import os
import time
from dotenv import load_dotenv
import database as db
import handlers

load_dotenv()
bot = telebot.TeleBot(os.getenv("TELEGRAM_BOT_TOKEN"))

db.init_db()
handlers.register_handlers(bot)

if __name__ == '__main__':
    print("Bot ishga tushdi...")
    while True:
        try:
            # timeout va long_polling_timeout ni oshiramiz
            bot.infinity_polling(timeout=60, long_polling_timeout=60)
        except Exception as e:
            print(f"❌ Xatolik yuz berdi: {e}")
            print("⏳ 5 soniyadan keyin qayta urinaman...")
            time.sleep(5)
            # Bot obyektini qayta yaratish (ixtiyoriy)
            bot = telebot.TeleBot(os.getenv("TELEGRAM_BOT_TOKEN"))
            handlers.register_handlers(bot)