import requests
import io
import random
import speech_recognition as sr
from pydub import AudioSegment
from gtts import gTTS
from deep_translator import GoogleTranslator
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton

# ==================== REKLAMA MATNLARI (HTML formatda) ====================
AD_LIST = [
    "<b>📢 Xitoydan O‘zbekistonga kargo xizmati!</b>\nEng arzon va tez yetkazib berish.\n👉 @Sanoat_Biznes_Hamkor",
    "<b>📚 Xitoy tilini o‘rganmoqchimisiz?</b>\nBepul darslar va maslahatlar.\n👉 @chinese_uz",
    "<b>✈️ Xitoyga sayohat qilmoqchimisiz?</b>\nArzon chiptalar va mehmonxonalar.\n👉 @china_travel_uz",
    "<b>💼 O‘zbekiston-Xitoy biznes hamkorlik</b>\nSavdo, eksport, import bo‘yicha maslahat.\n👉 @uzbek_china_business",
    "<b>🛒 Xitoy tovarlarini arzon narxda xarid qiling!</b>\nYetkazib berish bilan.\n👉 @china_shop_uz"
]

user_ad_counter = {}

def send_ad(bot, user_id):
    """Foydalanuvchiga reklama yuboradi (kuniga 5 martadan oshmaydi)"""
    if user_ad_counter.get(user_id, 0) >= 5:
        return
    ad_text = random.choice(AD_LIST)
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("🔗 Batafsil / Havola", url="https://t.me/Sanoat_Biznes_Hamkor"))
    # parse_mode HTML ga o‘zgartirildi
    bot.send_message(user_id, ad_text, parse_mode="HTML", reply_markup=markup)
    user_ad_counter[user_id] = user_ad_counter.get(user_id, 0) + 1

# ==================== TARJIMA ====================
def translate_text(text, from_lang):
    try:
        if "Uzbekcha" in from_lang:
            return GoogleTranslator(source='uz', target='zh-CN').translate(text)
        else:
            return GoogleTranslator(source='zh-CN', target='uz').translate(text)
    except Exception as e:
        print(f"Tarjima xatosi: {e}")
        return text

# ==================== OVOZ ====================
def voice_to_text(file_url, user_lang):
    try:
        audio_content = requests.get(file_url, timeout=20).content
        ogg_audio = AudioSegment.from_file(io.BytesIO(audio_content), format="ogg")
        wav_io = io.BytesIO()
        ogg_audio.export(wav_io, format="wav")
        wav_io.seek(0)
        recognizer = sr.Recognizer()
        with sr.AudioFile(wav_io) as source:
            audio_data = recognizer.record(source)
            lang_code = 'uz-UZ' if "Uzbekcha" in user_lang else 'zh-CN'
            return recognizer.recognize_google(audio_data, language=lang_code)
    except Exception as e:
        print(f"Ovoz xatosi: {e}")
        return None

def text_to_voice(text, target_lang):
    try:
        if "Xitoycha" in target_lang:
            tts = gTTS(text=text, lang='zh-CN', slow=False)
            file_name = "output.mp3"
            tts.save(file_name)
            return file_name
        return None
    except Exception as e:
        print(f"Ovozlashtirish xatosi: {e}")
        return None