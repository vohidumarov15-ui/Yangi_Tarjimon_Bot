import telebot
import os
from dotenv import load_dotenv
import database as db
import handlers

# 1. .env faylidagi o'zgaruvchilarni tizim xotirasiga yuklaymiz
load_dotenv()

# 2. Tokenni tizim xotirasidan xavfsiz o'qib olamiz
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

# 3. Botni ishga tushiramiz
bot = telebot.TeleBot(BOT_TOKEN)

# Ma'lumotlar bazasini tekshirish/yaratish
db.init_db()

# Handlerlarni ro'yxatdan o'tkazish
handlers.register_handlers(bot)

if __name__ == "__main__":
    print("🚀 Bot kompyuterda muvaffaqiyatli ishga tushdi va xabarlarni kutyapti...")
    bot.infinity_polling()