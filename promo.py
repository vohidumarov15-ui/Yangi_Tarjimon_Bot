"""Kanal tugmasi (ixtiyoriy). Havola .env dagi CHANNEL_LINK dan olinadi; bo'sh bo'lsa, hech narsa ko'rinmaydi."""
import os

from dotenv import load_dotenv
from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup

load_dotenv()

CHANNEL_LINK = (os.getenv("CHANNEL_LINK") or "").strip()
BUTTON_TEXT = (os.getenv("CHANNEL_BUTTON_TEXT") or "📢 Kanalimizga o'tish / 加入频道").strip()
PROMO_TEXT = "📢 Yangiliklar va foydali maslahatlar — kanalimizda. / 新闻与实用技巧，尽在我们的频道。"


def add_promo(markup=None):
    """Inline klaviaturaga kanal tugmasini qo'shadi. Havola yo'q bo'lsa, o'zgarishsiz qaytaradi."""
    if not CHANNEL_LINK:
        return markup
    if markup is None:
        markup = InlineKeyboardMarkup()
    if isinstance(markup, InlineKeyboardMarkup):
        markup.add(InlineKeyboardButton(BUTTON_TEXT, url=CHANNEL_LINK))
    return markup


def send_promo(bot, chat_id):
    """Kichik alohida xabar: matn + kanal tugmasi."""
    if not CHANNEL_LINK:
        return
    try:
        bot.send_message(chat_id, PROMO_TEXT, reply_markup=add_promo())
    except Exception:
        pass
