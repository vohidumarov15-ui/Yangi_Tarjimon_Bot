import telebot
from telebot.types import ReplyKeyboardMarkup, KeyboardButton
import database as db
import sqlite3
import os
from utils import send_ad, translate_text, voice_to_text, text_to_voice

def register_handlers(bot):
    if not hasattr(bot, "global_msg_counter"):
        bot.global_msg_counter = 0

    @bot.message_handler(commands=['start'])
    def start(message):
        user_id = message.chat.id
        db.add_user(user_id, message.from_user.first_name or "Foydalanuvchi")
        db.set_status(user_id, "idle", None)
        markup = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
        markup.add(KeyboardButton("🇺🇿 Uzbekcha"), KeyboardButton("🇨🇳 Xitoycha"))
        bot.send_message(user_id, "Salom! Tilni tanlang / 请选择您的语言! 👇", reply_markup=markup)

    @bot.message_handler(func=lambda m: m.text in ["🇺🇿 Uzbekcha", "🇨🇳 Xitoycha"])
    def set_lang(message):
        user_id = message.chat.id
        db.set_lang(user_id, message.text)
        markup = ReplyKeyboardMarkup(resize_keyboard=True)
        markup.row(
            KeyboardButton("🆕 Xona yaratish / 创建房间"),
            KeyboardButton("🔑 Kod orqali ulanish / 通过代码加入")
        )
        bot.send_message(
            user_id,
            "✅ Til saqlandi! / 语言已保存！\n\n"
            "🔹 **Xona yaratish** – siz 3 xonali kod olasiz. Kodni suhbatdoshga yuboring.\n"
            "🔹 **Kod orqali ulanish** – olingan kodni kiriting va aniq odam bilan bog‘laning.\n\n"
            "🔹 **创建房间** – 您将获得一个3位数字代码。将代码发送给对话伙伴。\n"
            "🔹 **通过代码加入** – 输入收到的代码并与特定的人建立联系。\n\n"
            "📢 Bot bepul, lekin vaqti-vaqti bilan reklamalar chiqadi (kuniga 5 tadan ko‘p emas).\n"
            "📢 机器人免费，但会偶尔显示广告（每天不超过5条）。",
            reply_markup=markup
        )

    @bot.message_handler(func=lambda m: m.text == "🆕 Xona yaratish / 创建房间")
    def create_room(message):
        user_id = message.chat.id
        # Avval eski suhbatni tugatamiz (agar mavjud bo'lsa)
        db.unpair(user_id)
        code = db.create_room(user_id)
        bot.send_message(
            user_id,
            f"✅ Xona yaratildi! / 房间已创建！\n\n"
            f"🔑 **Kod / 代码:** `{code}`\n\n"
            f"📤 Ushbu kodni suhbatlashmoqchi bo‘lgan odamga **Telegram orqali yuboring**.\n"
            f"U **'Kod orqali ulanish'** tugmasini bosib, kodni kiritsin.\n\n"
            f"📤 请将此代码通过 **Telegram** 发送给您想要对话的人。\n"
            f"让对方点击 **'通过代码加入'** 并输入该代码。\n\n"
            f"⏳ Kod 1 kun amal qiladi. / 代码有效期为1天。",
            parse_mode="Markdown"
        )

    @bot.message_handler(func=lambda m: m.text == "🔑 Kod orqali ulanish / 通过代码加入")
    def ask_code(message):
        user_id = message.chat.id
        # Avval eski suhbatni tugatamiz
        db.unpair(user_id)
        db.set_status(user_id, "entering_code", None)
        bot.send_message(
            user_id,
            "🔑 Iltimos, 3 xonali kodni kiriting:\n"
            "🔑 请输入3位数字代码："
        )

    @bot.message_handler(commands=['stop'])
    def stop_chat(message):
        user_id = message.chat.id
        db.unpair(user_id)
        send_ad(bot, user_id)
        markup = ReplyKeyboardMarkup(resize_keyboard=True)
        markup.row(
            KeyboardButton("🆕 Xona yaratish / 创建房间"),
            KeyboardButton("🔑 Kod orqali ulanish / 通过代码加入")
        )
        bot.send_message(
            user_id,
            "🛑 Suhbat tugatildi. / 对话已结束。\nYangi suhbat uchun tugmalardan birini tanlang. / 请选择以下按钮开始新对话。",
            reply_markup=markup
        )

    @bot.message_handler(content_types=['voice'])
    def handle_voice(message):
        user_id = message.chat.id
        user_data = db.get_user(user_id)
        if not user_data:
            bot.send_message(user_id, "Iltimos, /start bosing. / 请点击 /start")
            return
        first_name, lang, status, partner_id = user_data
        if status != "chatting" or not partner_id:
            bot.send_message(user_id, "❌ Avval suhbatdosh toping! / 请先找到对话伙伴！")
            return
        loading_msg = bot.send_message(user_id, "⏳ Ovoz tarjima qilinmoqda... / 语音翻译中...")
        try:
            file_info = bot.get_file(message.voice.file_id)
            file_url = f"https://api.telegram.org/file/bot{bot.token}/{file_info.file_path}"
            text = voice_to_text(file_url, lang)
            if text:
                translated = translate_text(text, lang)
                bot.delete_message(user_id, loading_msg.message_id)
                bot.send_message(partner_id, f"🎤 Ovozli tarjima:\n💬 {translated}\n(Original: {text})")
                target_lang = "Xitoycha" if "Uzbekcha" in lang else "Uzbekcha"
                voice_file = text_to_voice(translated, target_lang)
                if voice_file and os.path.exists(voice_file):
                    with open(voice_file, 'rb') as f:
                        bot.send_voice(partner_id, f)
                    os.remove(voice_file)
            else:
                bot.delete_message(user_id, loading_msg.message_id)
                bot.send_message(user_id, "❌ Ovoz tushunilmadi. / 无法识别语音。")
        except Exception as e:
            bot.delete_message(user_id, loading_msg.message_id)
            bot.send_message(user_id, f"⚠️ Xatolik: {e}")

    @bot.message_handler(content_types=['photo', 'video'])
    def handle_media(message):
        user_id = message.chat.id
        user_data = db.get_user(user_id)
        if not user_data or user_data[2] != "chatting" or not user_data[3]:
            bot.send_message(user_id, "❌ Avval suhbatdosh toping! / 请先找到对话伙伴！")
            return
        partner_id = user_data[3]
        caption = message.caption or ""
        if message.content_type == 'photo':
            bot.send_photo(partner_id, message.photo[-1].file_id, caption=caption)
        else:
            bot.send_video(partner_id, message.video.file_id, caption=caption)

    @bot.message_handler(func=lambda m: True)
    def handle_text(message):
        user_id = message.chat.id
        user_data = db.get_user(user_id)
        if not user_data:
            bot.send_message(user_id, "Iltimos, /start bosing. / 请点击 /start")
            return
        first_name, lang, status, partner_id = user_data

        if status == "entering_code":
            code = message.text.strip()
            creator_id = db.join_room(user_id, code)
            if creator_id:
                conn = sqlite3.connect(db.DB_NAME)
                c = conn.cursor()
                c.execute("SELECT first_name FROM users WHERE user_id=?", (creator_id,))
                p_name = c.fetchone()[0]
                conn.close()
                send_ad(bot, user_id)
                send_ad(bot, creator_id)
                bot.send_message(
                    user_id,
                    f"🎉 **{p_name}** bilan bog‘landingiz! / 您已与 **{p_name}** 建立联系！\n"
                    f"Yozishni boshlang. / 开始聊天吧。\nTugatish: /stop"
                )
                bot.send_message(
                    creator_id,
                    f"🎉 **{message.from_user.first_name}** bilan bog‘landingiz! / 您已与 **{message.from_user.first_name}** 建立联系！\n"
                    f"Yozishni boshlang. / 开始聊天吧。\nTugatish: /stop"
                )
            else:
                bot.send_message(
                    user_id,
                    "❌ Xato kod yoki xona muddati tugagan. Qayta urinib ko‘ring.\n"
                    "❌ 代码错误或房间已过期，请重试。"
                )
            return

        if status != "chatting" or not partner_id:
            bot.send_message(
                user_id,
                "❌ Siz hali suhbatdoshga ulanmagansiz. Tugmalardan birini tanlang.\n"
                "❌ 您尚未连接到任何伙伴。请选择一个按钮。"
            )
            return

        translated = translate_text(message.text, lang)
        bot.send_message(partner_id, f"💬 {translated}")
        target_lang = "Xitoycha" if "Uzbekcha" in lang else "Uzbekcha"
        voice_file = text_to_voice(translated, target_lang)
        if voice_file and os.path.exists(voice_file):
            with open(voice_file, 'rb') as f:
                bot.send_voice(partner_id, f)
            os.remove(voice_file)

        bot.global_msg_counter += 1
        if bot.global_msg_counter % 30 == 0:
            send_ad(bot, user_id)
            send_ad(bot, partner_id)