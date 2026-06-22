import telebot
from telebot.types import ReplyKeyboardMarkup, KeyboardButton
import database as db
from deep_translator import GoogleTranslator
from gtts import gTTS
import os
import requests
import sqlite3
from dotenv import load_dotenv
import speech_recognition as sr
from pydub import AudioSegment
import io

# .env faylini xotiraga yuklaymiz
load_dotenv()

WIT_AI_TOKEN = os.getenv("WIT_AI_TOKEN")


# 1. MATNNI TARJIMA QILISH FUNKSIYASI
def translate_text(text, from_lang):
    try:
        src = 'uz' if "Uzbekcha" in from_lang else 'zh-CN'
        dest = 'zh-CN' if "Uzbekcha" in from_lang else 'uz'
        return GoogleTranslator(source=src, target=dest).translate(text)
    except Exception as e:
        print(f"❌ Tarjimada xatolik: {e}")
        return text


# 2. OVOZLI FAYLNI INTERNET ORQALI MATNGA O'GIRISH
def voice_to_text_api(file_url, user_lang):
    try:
        # 1. Telegram serveridan ovozni oqim (stream) ko'rinishida yuklab olamiz
        audio_content = requests.get(file_url, timeout=20).content

        # 2. Pydub orqali Telegram'ning siqilgan .ogg faylini xotiraning o'zida .wav formatiga o'giramiz
        ogg_audio = AudioSegment.from_file(io.BytesIO(audio_content), format="ogg")

        wav_io = io.BytesIO()
        ogg_audio.export(wav_io, format="wav")
        wav_io.seek(0)

        # 3. SpeechRecognition orqali Google API-ga yuboramiz
        recognizer = sr.Recognizer()
        with sr.AudioFile(wav_io) as source:
            audio_data = recognizer.record(source)

            # Foydalanuvchi tiliga qarab kodni belgilaymiz
            lang_code = 'uz-UZ' if "Uzbekcha" in user_lang else 'zh-CN'

            # Google ochiq API-si orqali ovozni matnga aylantiramiz
            text_result = recognizer.recognize_google(audio_data, language=lang_code)
            print(f"🎤 Ovoz muvaffaqiyatli matnga o'girdi: {text_result}")
            return text_result

    except sr.UnknownValueError:
        print("❌ Google API ovozdagi so'zlarni tushunolmadi.")
    except sr.RequestError as e:
        print(f"❌ Google API aloqa xatosi (Internet yoki DNS): {e}")
    except Exception as e:
        print(f"❌ Formatni o'girishda xatolik yuz berdi: {e}")

    return None


# 3. MATNNI OVOZGA AYLANTIRISH FUNKSIYASI
def text_to_voice(text, target_lang):
    try:
        if "Xitoycha" in target_lang:
            lang = 'zh-CN'
        else:
            lang = 'tr'  # gTTS o'zbekchani yaxshi o'qishi uchun eng zo'r muqobil variant

        tts = gTTS(text=text, lang=lang, slow=False)
        file_name = "output.mp3"
        tts.save(file_name)
        return file_name
    except Exception as e:
        print(f"❌ Ovozlashtirishda xato: {e}")
        return None


# ASOSIY HANDLERLAR RO'YXATI
def register_handlers(bot: telebot.TeleBot):
    @bot.message_handler(commands=['start'])
    def salom_ber(message):
        user_id = message.chat.id
        conn = sqlite3.connect(db.DB_NAME)
        cursor = conn.cursor()
        cursor.execute("SELECT status FROM users WHERE user_id=?", (user_id,))
        res = cursor.fetchone()
        conn.close()

        if res and res[0] == "chatting":
            bot.send_message(user_id, "⚠️ Siz hozir faol suhbatdasiz! Chiqish uchun /stop yuboring.")
            return

        text = (
            "Salom! Tilni tanlang! 你好！请选择一种语言!👇\n\n"
            "Sizga xuddi shu tilda bo'lmagan odam bilan juftlik hosil qilamiz!"
        )
        markup = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
        markup.add(KeyboardButton("🇺🇿 Uzbekcha"), KeyboardButton("🇨🇳 Xitoycha"))
        bot.send_message(message.chat.id, text, reply_markup=markup)

    @bot.message_handler(commands=['stop'])
    def stop_chat(message):
        user_id = message.chat.id
        conn = sqlite3.connect(db.DB_NAME)
        cursor = conn.cursor()
        cursor.execute("SELECT partner_id FROM users WHERE user_id=?", (user_id,))
        res = cursor.fetchone()
        conn.close()

        if res and res[0]:
            partner_id = res[0]
            db.set_status(user_id, "idle", None)
            db.set_status(partner_id, "idle", None)
            bot.send_message(user_id, "🛑 Suhbat tugatildi. Yangi suhbat uchun /start bosing.")
            bot.send_message(partner_id, "🛑 Suhbatdosh suhbatni tugatdi. Yangi suhbat uchun /start bosing.")
        else:
            db.set_status(user_id, "idle", None)
            bot.send_message(user_id, "Siz hozir suhbatda emassiz. /start bosing.")

    # 👑 BOT EGASI (ADMIN) UCHUN MAXSUS NAZORAT BUYRUG'I
    @bot.message_handler(commands=['admin'])
    def admin_panel(message):
        user_id = message.chat.id

        # O'zingizning shaxsiy Telegram ID raqamingiz
        ADMIN_ID = 1595352398

        if user_id == ADMIN_ID:
            try:
                conn = sqlite3.connect(db.DB_NAME)
                cursor = conn.cursor()

                # 1. Jami foydalanuvchilar sonini sanaymiz
                cursor.execute("SELECT COUNT(*) FROM users")
                total_users = cursor.fetchone()[0]

                # 2. Hozir faol gaplashayotgan juftliklarni topamiz
                cursor.execute("SELECT user_id, partner_id, lang FROM users WHERE status='chatting'")
                active_chats = cursor.fetchall()
                conn.close()

                report = f"👑 **Boshqaruv paneli** 👑\n\n"
                report += f"👥 Jami ro'yxatdan o'tganlar: {total_users} ta foydalanuvchi\n"
                report += f"💬 Hozirgi faol suhbatlar:\n\n"

                if active_chats:
                    seen = set()
                    for u_id, p_id, lang in active_chats:
                        if u_id not in seen and p_id not in seen:
                            report += f"🔗 [{u_id}] 🔄 [{p_id}] ({lang})\n"
                            seen.add(u_id)
                            seen.add(p_id)
                else:
                    report += "⭕️ Hozircha hech kim gaplashmayapti."

                bot.send_message(user_id, report, parse_mode="Markdown")
            except Exception as e:
                bot.send_message(user_id, f"❌ Bazadan ma'lumot olishda xato: {e}")
        else:
            bot.send_message(user_id, "❌ Bu buyruq faqat bot egasi uchun ochiq!")

    @bot.message_handler(func=lambda message: message.text in ["🇺🇿 Uzbekcha", "🇨🇳 Xitoycha"])
    def til_tanlandi(message):
        user_id = message.chat.id
        first_name = message.from_user.first_name
        tanlangan_til = message.text

        db.add_or_update_user(user_id, first_name, tanlangan_til)

        # 🌐 BARCHA ZAVOD, KORXONA VA TADBIRKORLAR UCHUN UMUMIY BIZNES REKLAMASI
        if "Uzbekcha" in tanlangan_til:
            reklama_matni = (
                f"Ajoyib! Tizimga kirdingiz. Suhbatdosh qidirilmoqda... 🔍\n\n"
                f"📊 **Biznes hamkorimiz:** Xitoydan barcha turdagi zavod va fabrikalar uchun "
                f"**ishlab chiqarish dastgohlari, uskunalar, xomashyo va tayyor mahsulotlarni** "
                f"eng qulay shartlarda import qilish va kargo xizmati!\n"
                f"📞 Hamkorlik uchun: @Sanoat_Biznes_Hamkor"
            )
        else:
            # Xitoylik zavod va kargo egalari uchun jiddiy biznes taklif
            reklama_matni = (
                f"太棒了！您已成功登录。正在寻找对话伙伴... 🔍\n\n"
                f"📊 **商务合作伙伴：** 专注于为乌兹别克斯坦各类**工厂、企业和各类制造工业**"
                f"提供中国先进机械设备、原材料及高效物流（供应链）对接服务！\n"
                f"📞 商务合作请联系: @Sanoat_Biznes_Hamkor"
            )

        bot.send_message(user_id, reklama_matni, parse_mode="Markdown")

        db.set_status(user_id, "searching")
        partner = db.find_partner(user_id, tanlangan_til)

        if partner:
            partner_id, partner_name = partner
            db.set_status(user_id, "chatting", partner_id)
            db.set_status(partner_id, "chatting", user_id)

            bot.send_message(user_id,
                             f"🎉 Suhbatdosh topildi! {partner_name} bilan suhbatni boshlashingiz mumkin.\nTugatish uchun: /stop")
            bot.send_message(partner_id,
                             f"🎉 Suhbatdosh topildi! {first_name} bilan suhbatni boshlashingiz mumkin.\nTugatish uchun: /stop")
        else:
            if "Uzbekcha" in tanlangan_til:
                bot.send_message(user_id,
                                 "Hozircha mos suhbatdosh yo'q. Kimdir tarmoqqa kirishi bilan sizni bog'laymiz! ⏳")
            else:
                bot.send_message(user_id, "目前没有合适的对话伙伴。有人上线时我们会立即为您连接！ ⏳")

    # 🎤 OVOZLI XABARLAR REJIMINI MUSTAHKAMLASH
    @bot.message_handler(content_types=['voice'])
    def handle_voice(message):
        user_id = message.chat.id

        conn = sqlite3.connect(db.DB_NAME)
        cursor = conn.cursor()
        cursor.execute("SELECT status, partner_id, lang FROM users WHERE user_id=?", (user_id,))
        user_data = cursor.fetchone()
        conn.close()

        if user_data and user_data[0] == "chatting" and user_data[1]:
            status, partner_id, my_lang = user_data
            loading_msg = bot.send_message(user_id, "⏳ Ovozingiz yuklanmoqda va tarjima qilinmoqda, kuting...")

            try:
                file_info = bot.get_file(message.voice.file_id)
                file_url = f"https://api.telegram.org/file/bot{bot.token}/{file_info.file_path}"

                ovozli_matn = voice_to_text_api(file_url, my_lang)

                if ovozli_matn:
                    tarjima = translate_text(ovozli_matn, from_lang=my_lang)
                    bot.delete_message(user_id, loading_msg.message_id)

                    # Sherigiga tarjimani matn ko'rinishida yuboramiz
                    bot.send_message(partner_id,
                                     f"🎤 Ovozli tarjima:\n\n💬 {tarjima}\n\n_(Original matn: {ovozli_matn})_")

                    if "Uzbekcha" in my_lang:
                        voice_file = text_to_voice(tarjima, target_lang="Xitoycha")
                    else:
                        voice_file = text_to_voice(tarjima, target_lang="Uzbekcha")

                    if voice_file and os.path.exists(voice_file):
                        with open(voice_file, 'rb') as voice:
                            bot.send_voice(partner_id, voice)
                        os.remove(voice_file)
                else:
                    bot.delete_message(user_id, loading_msg.message_id)
                    bot.send_message(user_id, "❌ Ovozdagi gapni aniqlab bo'lmadi. Qaytadan urinib ko'ring.")

            except Exception as e:
                print(f"❌ Ovoz yuklashda xato: {e}")
                bot.delete_message(user_id, loading_msg.message_id)
                bot.send_message(user_id, "⚠️ Aloqa sustligi sababli ovoz yetib bormadi.")
        else:
            bot.send_message(user_id, "Suhbat boshlash uchun avval /start bosing.")

    # 📸 RASMLARNI SHERIGIGA O'TKAZISH (O'z o'rniga — echo_all dan tepaga joylandi!)
    @bot.message_handler(content_types=['photo'])
    def rasm_yuborish(message):
        user_id = message.chat.id

        conn = sqlite3.connect(db.DB_NAME)
        cursor = conn.cursor()
        cursor.execute("SELECT status, partner_id FROM users WHERE user_id=?", (user_id,))
        user_data = cursor.fetchone()
        conn.close()

        if user_data and user_data[0] == "chatting" and user_data[1]:
            partner_id = user_data[1]
            photo_id = message.photo[-1].file_id
            caption_text = message.caption if message.caption else ""
            bot.send_photo(partner_id, photo_id, caption=caption_text)
        else:
            bot.send_message(user_id, "Suhbatdosh topilmadi yoki siz faol suhbatda emassiz. ❌")

    # 🎥 VIDEOLARNI SHERIGIGA O'TKAZISH
    @bot.message_handler(content_types=['video'])
    def video_yuborish(message):
        user_id = message.chat.id

        conn = sqlite3.connect(db.DB_NAME)
        cursor = conn.cursor()
        cursor.execute("SELECT status, partner_id FROM users WHERE user_id=?", (user_id,))
        user_data = cursor.fetchone()
        conn.close()

        if user_data and user_data[0] == "chatting" and user_data[1]:
            partner_id = user_data[1]
            video_id = message.video.file_id
            caption_text = message.caption if message.caption else ""
            bot.send_video(partner_id, video_id, caption=caption_text)
        else:
            bot.send_message(user_id, "Suhbatdosh topilmadi yoki siz faol suhbatda emassiz. ❌")

    # 💬 MATNLARNI TARJIMA QILISH (Har doim ENG OXIRIDA turishi shart!)
        # 💰 DAROMAD VA REKLAMA TIZIMI UCHUN XABARLAR HISOBLAGICHI
        # (Funksiya tashqarisida, register_handlers ichida bitta o'zgaruvchi ochamiz)
        if not hasattr(register_handlers, "message_counter"):
            register_handlers.message_counter = 0

        # 💬 MATNLARNI TARJIMA QILISH VA REKLAMA QISTIRISH
        @bot.message_handler(func=lambda message: True)
        def echo_all(message):
            user_id = message.chat.id
            text = message.text

            conn = sqlite3.connect(db.DB_NAME)
            cursor = conn.cursor()
            cursor.execute("SELECT status, partner_id, lang FROM users WHERE user_id=?", (user_id,))
            user_data = cursor.fetchone()
            conn.close()

            if user_data and user_data[0] == "chatting" and user_data[1]:
                status, partner_id, my_lang = user_data
                tarjima = translate_text(text, from_lang=my_lang)

                # 🔄 1. Tarjimani yuborish qismi
                if "Uzbekcha" in my_lang:
                    voice_file = text_to_voice(tarjima, target_lang="Xitoycha")
                    if voice_file and os.path.exists(voice_file):
                        bot.send_message(partner_id, f"💬 {tarjima}\n\n_(Original: {text})_")
                        with open(voice_file, 'rb') as voice:
                            bot.send_voice(partner_id, voice)
                        os.remove(voice_file)
                    else:
                        bot.send_message(partner_id, f"💬 {tarjima}\n\n_(Original: {text})_")
                else:
                    bot.send_message(partner_id, f"💬 {tarjima}\n\n_(Original: {text})_")

                # 💰 2. AVTOMATIK DAROMAD (REKLAMA) QISMI
                # Har bir muvaffaqiyatli xabardan keyin hisoblagichni 1 taga oshiramiz
                register_handlers.message_counter += 1

                # Har 7 ta xabardan keyin ikkala suhbatdoshga ham reklama boradi
                if register_handlers.message_counter >= 7:
                    # Reklama matnini tayyorlaymiz (Buni keyinchalik kargo nomiga almashtirasiz)
                    reklama_uz = (
                        "🔥 **Bot Homiyidan Tavsiya!**\n"
                        "Xitoydan O'zbekistonga yuklarni qisqa muddatda va xavfsiz yetkazib beruvchi ishonchli kargo xizmati! 🚚\n"
                        "👉 Murojaat uchun: @Sanoat_Biznes_Hamkor"
                    )
                    reklama_zh = (
                        "🔥 **赞助商巨献！**\n"
                        "为您提供从中国到乌兹别克斯坦最快速、最安全的高效物流与清关服务！ 🚚\n"
                        "👉 商务合作请联系: @Sanoat_Biznes_Hamkor"
                    )

                    # Kim qaysi tilda gaplashayotganiga qarab mos reklamani yuboramiz
                    # 1. Hozirgi xabar yuborgan odamga va uning sherigiga
                    if "Uzbekcha" in my_lang:
                        bot.send_message(user_id, reklama_uz, parse_mode="Markdown")
                        bot.send_message(partner_id, reklama_zh, parse_mode="Markdown")
                    else:
                        bot.send_message(user_id, reklama_zh, parse_mode="Markdown")
                        bot.send_message(partner_id, reklama_uz, parse_mode="Markdown")

                    # Reklama ketgandan keyin hisoblagichni qaytadan 0 ga tushiramiz
                    register_handlers.message_counter = 0
            else:
                bot.send_message(user_id, "Suhbat boshlash uchun avval /start bosing.")