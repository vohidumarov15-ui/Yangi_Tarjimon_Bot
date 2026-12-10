import logging
import os
import time
import telebot
from dotenv import load_dotenv
import database as db
import handlers

load_dotenv()

# TeleBot'ning ortiqcha uzun tarmoq loglarini yashirish (faqat jiddiy xatolar ko'rinadi)
telebot.logger.setLevel(logging.CRITICAL)

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
bot = telebot.TeleBot(TOKEN)

db.init_db()
handlers.register_handlers(bot)

if __name__ == '__main__':
    print("Bot ishga tushdi...")
    while True:
        try:
            # long_polling_timeout doim timeout dan kichik bo'lishi kerak
            bot.infinity_polling(
                timeout=40,
                long_polling_timeout=25,
                skip_pending=True
            )
        except Exception as e:
            print(f"❌ Kutilmagan xatolik yuz berdi: {e}")
            print("⏳ 5 soniyadan keyin qayta urinaman...")
            time.sleep(5)
