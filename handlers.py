import os
import html
import time
from urllib.parse import quote

import requests
from telebot.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton,
)

import database as db
from utils import send_ad, translate_text, voice_to_text, text_to_voice, detect_lang
from promo import add_promo, send_promo

BTN_UZ = "🇺🇿 Uzbekcha"
BTN_ZH = "🇨🇳 Xitoycha"
BTN_MYLINK = "🔗 Mening havolam / 我的链接"
BTN_CHATS = "💬 Suhbatlar / 对话"
# Eski versiyadagi tugmalar (ba'zi foydalanuvchilarda hali ko'rinib turishi mumkin)
OLD_BUTTONS = ["🆕 Xona yaratish / 创建房间", "🔑 Kod orqali ulanish / 通过代码加入"]

MAX_TEXT_LEN = 1000        # bitta xabar uchun maksimal belgilar
MAX_VOICE_SECONDS = 60     # ovozli xabar uchun maksimal davomiylik
AD_EVERY = 30              # har foydalanuvchining nechanchi xabarida reklama (reklama o'chiq bo'lsa ta'sir qilmaydi)

MSG_NEED_START = "Iltimos, /start bosing. / 请点击 /start"
MSG_NO_CHATS = (
    "ℹ️ Hozircha suhbatlar yo‘q. «Mening havolam» orqali havolangizni yuboring yoki birovning havolasini bosing.\n"
    "ℹ️ 暂无对话。请通过「我的链接」发送您的链接，或点击他人的链接。"
)
MSG_WRONG_LINK = (
    "❌ Havola eskirgan yoki noto‘g‘ri.\n"
    "❌ 链接已失效或不正确。"
)
MSG_SELF = (
    "ℹ️ Bu sizning o‘z havolangiz. Uni suhbatdoshingizga yuboring.\n"
    "ℹ️ 这是您自己的链接，请发送给对方。"
)
MSG_EXPIRED = "⌛ So‘rov muddati tugagan yoki bekor qilingan. / 请求已过期或已取消。"


# ---------- Yordamchi funksiyalar ----------
def safe_error(bot, e):
    """Xato matni (bot tokenini yashirib). Terminalda sabab ko'rinishi uchun."""
    text = f"{type(e).__name__}: {e}"
    token = getattr(bot, "token", None)
    if token:
        text = text.replace(token, "<TOKEN>")
    return text[:300]


def send_text(bot, chat_id, text, **kwargs):
    """Matn yuboradi. Tarmoq uzilsa bir marta qayta urinadi (Telegram xatolariga emas)."""
    last = None
    for _ in range(2):
        try:
            return bot.send_message(chat_id, text, **kwargs)
        except requests.exceptions.RequestException as e:
            last = e
            time.sleep(1)
    raise last


def main_menu():
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row(KeyboardButton(BTN_CHATS), KeyboardButton(BTN_MYLINK))
    return markup


def delete_message(bot, chat_id, message_id):
    try:
        bot.delete_message(chat_id, message_id)
    except Exception:
        pass


def get_bot_username(bot):
    """Botning @username ini oladi (bir marta so'raydi va eslab qoladi)."""
    if not getattr(bot, "_username", None):
        try:
            bot._username = bot.get_me().username
        except Exception as e:
            print(f"Bot nomini olib bo'lmadi: {safe_error(bot, e)}")
            return None
    return bot._username


def short(name, limit=28):
    name = name or "Foydalanuvchi"
    return name if len(name) <= limit else name[:limit - 1] + "…"


def reply_button(sender_id):
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("↩️ Javob / 回复", callback_data=f"sel:{sender_id}"))
    return markup


def is_multi(user_id):
    """Foydalanuvchining bir nechta suhbati bormi?"""
    return len(db.get_partners(user_id)) >= 2


# ---------- Suhbatni boshqarish ----------
def finish_chat(bot, user_id, partner_id):
    """Bitta suhbatni tugatadi va suhbatdoshni xabardor qiladi."""
    existed = db.end_conversation(user_id, partner_id)
    if existed:
        name = html.escape(db.get_user_name(user_id))
        try:
            bot.send_message(
                partner_id,
                f"🛑 <b>{name}</b> suhbatni tugatdi. / <b>{name}</b> 已结束对话。",
                parse_mode="HTML"
            )
        except Exception as e:
            print(f"Sherikka xabar yuborilmadi: {safe_error(bot, e)}")
    return existed


def show_chats(bot, user_id):
    """Suhbatlar ro'yxati: tanlash (✍️) va tugatish (🛑) tugmalari bilan."""
    partners = db.get_partners(user_id)
    if not partners:
        bot.send_message(user_id, MSG_NO_CHATS, reply_markup=main_menu())
        return
    active = db.get_active(user_id)
    markup = InlineKeyboardMarkup()
    for pid, name in partners:
        mark = "✅ " if (pid == active or len(partners) == 1) else ""
        markup.row(
            InlineKeyboardButton(f"{mark}✍️ {short(name)}", callback_data=f"sel:{pid}"),
            InlineKeyboardButton("🛑", callback_data=f"end:{pid}")
        )
    bot.send_message(
        user_id,
        "💬 Suhbatlaringiz / 您的对话:\n"
        "✍️ – shu odamga yozish / 写给他\n🛑 – suhbatni tugatish / 结束对话\n\n"
        "Javob berishning eng oson yo‘li: uning xabariga «Reply» qiling.\n"
        "最简单的回复方式：对他的消息使用「回复」。",
        reply_markup=markup
    )


def ask_who(bot, user_id):
    """Bir nechta suhbat bor va kim tanlanmagan bo'lsa, so'raydi."""
    partners = db.get_partners(user_id)
    markup = InlineKeyboardMarkup()
    for pid, name in partners:
        markup.add(InlineKeyboardButton(f"✍️ {short(name)}", callback_data=f"sel:{pid}"))
    bot.send_message(
        user_id,
        "❓ Kimga yuboray? Tanlang va xabarni qayta yuboring.\n"
        "❓ 发给谁？请选择后重新发送消息。\n"
        "(Yoki kimningdir xabariga «Reply» qiling / 或对某人的消息使用「回复」)",
        reply_markup=markup
    )


def resolve_target(bot, message, user_id):
    """
    Xabar kimga ketishini aniqlaydi: (suhbatdosh_id, reply_orqali) yoki None.
    1) Xabarga reply qilingan bo'lsa, o'sha xabar egasiga.
    2) Bitta suhbat bo'lsa, o'shanga.
    3) Bir nechta bo'lsa, tanlangan suhbatdoshga (tanlanmagan bo'lsa so'raydi).
    """
    partners = db.get_partners(user_id)
    ids = [p[0] for p in partners]
    if not ids:
        bot.send_message(user_id, MSG_NO_CHATS, reply_markup=main_menu())
        return None

    reply = getattr(message, "reply_to_message", None)
    if reply is not None:
        routed = db.get_route(user_id, reply.message_id)
        if routed in ids:
            db.set_active(user_id, routed)
            return routed, True

    if len(ids) == 1:
        return ids[0], False
    active = db.get_active(user_id)
    if active in ids:
        return active, False
    ask_who(bot, user_id)
    return None


def notify_target(bot, user_id, partner_id, via_reply):
    """Bir nechta suhbat bo'lib, reply qilinmagan bo'lsa, xabar kimga ketganini ko'rsatadi."""
    if via_reply or not is_multi(user_id):
        return
    try:
        bot.send_message(user_id, f"➡️ {db.get_user_name(partner_id)}")
    except Exception:
        pass


def voice_lang(user_id, selected):
    """Ovoz qaysi tilda tanilishi: oxirgi yozgan matn tili, bo'lmasa tanlangan til."""
    detected = db.get_detected_lang(user_id)
    if detected == 'zh':
        return BTN_ZH
    if detected == 'uz':
        return BTN_UZ
    return selected


def deliver_text(bot, sender_id, partner_id, body):
    """
    Suhbatdoshga matn yuboradi. Qabul qiluvchida bir nechta suhbat bo'lsa,
    xabar tepasiga ism va "Javob" tugmasi qo'shiladi (chalkashmasligi uchun).
    """
    if is_multi(partner_id):
        name = db.get_user_name(sender_id)
        sent = send_text(bot, partner_id, f"👤 {name}\n{body}", reply_markup=reply_button(sender_id))
    else:
        sent = send_text(bot, partner_id, body)
    db.save_route(partner_id, sent.message_id, sender_id)
    return sent


def send_voice_translation(bot, sender_id, partner_id, translated, target):
    """Tarjimani ovozli xabar sifatida yuboradi. target: 'zh' yoki 'uz' (hozir faqat xitoycha ovoz bor)."""
    voice_file = text_to_voice(translated, "Xitoycha" if target == 'zh' else "Uzbekcha")
    if not voice_file:
        return
    try:
        if os.path.exists(voice_file):
            kwargs = {}
            if is_multi(partner_id):
                kwargs = dict(caption=f"👤 {db.get_user_name(sender_id)}",
                              reply_markup=reply_button(sender_id))
            with open(voice_file, 'rb') as f:
                sent = bot.send_voice(partner_id, f, **kwargs)
            db.save_route(partner_id, sent.message_id, sender_id)
    except Exception as e:
        print(f"Ovoz yuborilmadi: {safe_error(bot, e)}")
    finally:
        try:
            os.remove(voice_file)
        except OSError:
            pass


def connected_text(user_id, other_name):
    name = html.escape(other_name)
    text = (
        f"🎉 <b>{name}</b> bilan bog‘landingiz! / 您已与 <b>{name}</b> 建立联系！\n"
        "Yozishni boshlang. / 开始聊天吧。"
    )
    if is_multi(user_id):
        text += (
            "\n\n↩️ Bir nechta suhbat bor: kimgadir javob berish uchun uning xabariga «Reply» qiling.\n"
            "↩️ 有多个对话：要回复某人，请对他的消息使用「回复」。"
        )
    text += "\n\n💬 /chats – suhbatlar / 对话列表\n🛑 /stop – tugatish / 结束"
    return text


def announce_connection(bot, first_id, second_id):
    """Ulanganlik haqida ikkala tomonga xabar beradi. Birinchisiga yuborib bo'lmasa, suhbatni bekor qiladi."""
    try:
        bot.send_message(first_id, connected_text(first_id, db.get_user_name(second_id)),
                         parse_mode="HTML")
    except Exception as e:
        print(f"Xabar yuborilmadi: {safe_error(bot, e)}")
        db.end_conversation(first_id, second_id)
        try:
            bot.send_message(second_id, "❌ Suhbatdosh topilmadi. / 未找到对话伙伴。",
                             reply_markup=main_menu())
        except Exception:
            pass
        return False
    bot.send_message(second_id, connected_text(second_id, db.get_user_name(first_id)),
                     parse_mode="HTML")
    send_ad(bot, first_id)
    send_ad(bot, second_id)
    return True


def request_chat(bot, requester_id, token):
    """Doimiy havolani bosgan odamdan egasiga suhbat so'rovi yuboradi."""
    owner_id = db.find_user_by_link_token(token)
    if not owner_id:
        bot.send_message(requester_id, MSG_WRONG_LINK, reply_markup=main_menu())
        return False
    if owner_id == requester_id:
        bot.send_message(requester_id, MSG_SELF, reply_markup=main_menu())
        return False
    if db.are_contacts(requester_id, owner_id):
        db.set_active(requester_id, owner_id)
        bot.send_message(
            requester_id,
            "ℹ️ Siz allaqachon bog‘langansiz, shu yerda yozishingiz mumkin.\n"
            "ℹ️ 您已经连接，可以直接在这里发消息。",
            reply_markup=main_menu()
        )
        return True

    result = db.create_request(requester_id, owner_id)
    if result == "limit":
        bot.send_message(
            requester_id,
            "⏳ Kutayotgan so‘rovlaringiz juda ko‘p. Birozdan keyin urinib ko‘ring.\n"
            "⏳ 待处理的请求太多，请稍后再试。",
            reply_markup=main_menu()
        )
        return False
    if result == "exists":
        bot.send_message(
            requester_id,
            "⏳ So‘rovingiz allaqachon yuborilgan, javobni kuting.\n"
            "⏳ 您的请求已发送，请等待回复。",
            reply_markup=main_menu()
        )
        return False

    if result == "ok":
        name = html.escape(db.get_user_name(requester_id))
        markup = InlineKeyboardMarkup()
        markup.row(
            InlineKeyboardButton("✅ Qabul / 接受", callback_data=f"acc:{requester_id}"),
            InlineKeyboardButton("❌ Rad etish / 拒绝", callback_data=f"rej:{requester_id}")
        )
        markup.add(InlineKeyboardButton("🚫 Bloklash / 拉黑", callback_data=f"blk:{requester_id}"))
        try:
            bot.send_message(
                owner_id,
                f"👋 <b>{name}</b> siz bilan suhbatlashmoqchi. Qabul qilasizmi?\n"
                f"👋 <b>{name}</b> 想与您聊天，是否接受？",
                parse_mode="HTML",
                reply_markup=markup
            )
        except Exception as e:
            print(f"So'rov yetkazilmadi: {safe_error(bot, e)}")
            db.resolve_request(owner_id, requester_id)
            bot.send_message(requester_id, "❌ So‘rovni yetkazib bo‘lmadi. / 请求发送失败。",
                             reply_markup=main_menu())
            return False

    # "ok" va "blocked" uchun bir xil javob (bloklanganini bildirmaymiz)
    bot.send_message(
        requester_id,
        "✅ So‘rov yuborildi. Javobni kuting, qabul qilinsa xabar keladi.\n"
        "✅ 请求已发送，对方接受后会通知您。",
        reply_markup=main_menu()
    )
    return True


def send_my_link(bot, user_id, note=""):
    """Foydalanuvchining doimiy havolasini va ulashish tugmasini yuboradi."""
    username = get_bot_username(bot)
    token = db.get_link_token(user_id)
    if not username or not token:
        bot.send_message(user_id, "⚠️ Havolani hozir yaratib bo‘lmadi. / 暂时无法生成链接。")
        return
    link = f"https://t.me/{username}?start=u_{token}"
    share_text = "Men bilan shu bot orqali yozing / 请通过这个机器人与我聊天"
    share_url = f"https://t.me/share/url?url={quote(link, safe='')}&text={quote(share_text)}"
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("📤 Havolani yuborish / 发送链接", url=share_url))
    markup = add_promo(markup)
    bot.send_message(
        user_id,
        f"{note}🔗 Sizning doimiy havolangiz / 您的永久链接:\n{link}\n\n"
        "Uni vizitka, Instagram, WeChat yoki Telegram profilingizga qo‘ying. "
        "Kimdir bossa, sizga so‘rov keladi; «Qabul» bossangiz suhbat boshlanadi. "
        "Bir vaqtda istalgancha odam bilan suhbatlashishingiz mumkin.\n"
        "把它放在名片、Instagram、微信或 Telegram 简介里。有人点击后您会收到请求，点击「接受」即可开始聊天。"
        "可以同时与多人聊天。\n\n"
        "/newlink – havolani almashtirish / 更换链接\n"
        "/unblock – bloklanganlarni ochish / 解除拉黑",
        reply_markup=markup
    )


# ---------- Handlerlarni ro'yxatdan o'tkazish ----------
def register_handlers(bot):
    if not hasattr(bot, "msg_counts"):
        bot.msg_counts = {}
    if not hasattr(bot, "pending_links"):
        bot.pending_links = {}   # {user_id: token}: havolani bosgan, lekin hali til tanlamagan odamlar

    def ask_language(user_id, note=""):
        markup = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
        markup.add(KeyboardButton(BTN_UZ), KeyboardButton(BTN_ZH))
        bot.send_message(user_id, note + "Salom! Tilni tanlang / 请选择您的语言! 👇", reply_markup=markup)

    # ---------- /start (havola bilan ham, havolasiz ham) ----------
    @bot.message_handler(commands=['start'])
    def start(message):
        user_id = message.chat.id
        db.add_user(user_id, message.from_user.first_name or "Foydalanuvchi")

        # Havola: https://t.me/BotNomi?start=u_<kalit>
        parts = (message.text or "").split(maxsplit=1)
        payload = parts[1].strip() if len(parts) > 1 else ""
        token = payload[2:] if payload.startswith("u_") and len(payload) > 2 else None

        user_data = db.get_user(user_id)
        lang = user_data[1] if user_data else None

        if token:
            if not lang:
                # Yangi odam: avval til tanlaydi, keyin so'rov o'zi ketadi
                bot.pending_links[user_id] = token
                ask_language(user_id, "🔗 Suhbat so‘rovini yuborish uchun avval tilni tanlang.\n"
                                      "🔗 要发送聊天请求，请先选择语言。\n\n")
                return
            request_chat(bot, user_id, token)
            return

        bot.pending_links.pop(user_id, None)
        if payload.startswith("room_"):
            bot.send_message(
                user_id,
                "ℹ️ Bu eski turdagi havola, endi ishlamaydi. Suhbatdoshingiz sizga doimiy havolasini yuborsin.\n"
                "ℹ️ 这是旧版链接，已失效。请让对方发送其永久链接。"
            )
        if lang:
            bot.send_message(
                user_id,
                "👋 Salom! Havolangizni yuborish uchun «Mening havolam» tugmasini bosing.\n"
                "Tilni o‘zgartirish: /lang\n\n"
                "👋 您好！点击「我的链接」发送您的链接。更换语言：/lang",
                reply_markup=main_menu()
            )
            send_promo(bot, user_id)
        else:
            ask_language(user_id)

    @bot.message_handler(commands=['lang'])
    def change_lang(message):
        ask_language(message.chat.id)

    # ---------- Til tanlash ----------
    @bot.message_handler(func=lambda m: m.text in [BTN_UZ, BTN_ZH])
    def set_lang(message):
        user_id = message.chat.id
        db.add_user(user_id, message.from_user.first_name or "Foydalanuvchi")
        db.set_lang(user_id, message.text)

        token = bot.pending_links.pop(user_id, None)
        if token:
            bot.send_message(
                user_id,
                "✅ Til saqlandi! So‘rov yuborilmoqda... / 语言已保存！正在发送请求...",
                reply_markup=main_menu()
            )
            request_chat(bot, user_id, token)
            return

        bot.send_message(
            user_id,
            "✅ Til saqlandi! / 语言已保存！\n\n"
            "🔹 Mening havolam – doimiy havolangiz. Uni vizitkangizga qo‘ying, kimdir bossa sizga so‘rov keladi.\n"
            "🔹 Suhbatlar – barcha suhbatlaringiz ro‘yxati.\n"
            "🔹 Bir vaqtda bir nechta odam bilan yozishingiz mumkin: javob berish uchun uning xabariga «Reply» qiling.\n\n"
            "🔹 我的链接 – 您的永久链接，放在名片上，有人点击后您会收到请求。\n"
            "🔹 对话 – 所有对话的列表。\n"
            "🔹 可以同时与多人聊天：要回复某人，请对他的消息使用「回复」。\n\n"
            "📝 Matn va ovozli xabarlar avtomatik tarjima qilinadi.\n"
            "📝 文字和语音消息会自动翻译。",
            reply_markup=main_menu()
        )
        send_promo(bot, user_id)

    # ---------- Eski tugmalar ----------
    @bot.message_handler(func=lambda m: m.text in OLD_BUTTONS)
    def old_buttons(message):
        bot.send_message(
            message.chat.id,
            "ℹ️ Xona va kod endi yo‘q. «Mening havolam» orqali doimiy havolangizni yuboring.\n"
            "ℹ️ 房间和代码已取消。请通过「我的链接」发送您的永久链接。",
            reply_markup=main_menu()
        )

    # ---------- Doimiy havola ----------
    @bot.message_handler(func=lambda m: m.text == BTN_MYLINK)
    def my_link_button(message):
        user_id = message.chat.id
        user_data = db.get_user(user_id)
        if not user_data or not user_data[1]:
            bot.send_message(user_id, MSG_NEED_START)
            return
        send_my_link(bot, user_id)

    @bot.message_handler(commands=['mylink'])
    def my_link_command(message):
        my_link_button(message)

    @bot.message_handler(commands=['newlink'])
    def new_link(message):
        user_id = message.chat.id
        user_data = db.get_user(user_id)
        if not user_data or not user_data[1]:
            bot.send_message(user_id, MSG_NEED_START)
            return
        db.reset_link_token(user_id)
        send_my_link(
            bot, user_id,
            note="♻️ Havola almashtirildi, eskisi endi ishlamaydi. / 链接已更换，旧链接失效。\n\n"
        )

    @bot.message_handler(commands=['unblock'])
    def unblock(message):
        user_id = message.chat.id
        n = db.clear_blocks(user_id)
        bot.send_message(user_id, f"✅ Bloklanganlar ochildi ({n}). / 已解除拉黑（{n}）。")

    # ---------- Suhbatlar ----------
    @bot.message_handler(func=lambda m: m.text == BTN_CHATS)
    def chats_button(message):
        user_data = db.get_user(message.chat.id)
        if not user_data or not user_data[1]:
            bot.send_message(message.chat.id, MSG_NEED_START)
            return
        show_chats(bot, message.chat.id)

    @bot.message_handler(commands=['chats'])
    def chats_command(message):
        chats_button(message)

    @bot.message_handler(commands=['stop'])
    def stop_chat(message):
        user_id = message.chat.id
        partners = db.get_partners(user_id)
        if not partners:
            bot.send_message(user_id, MSG_NO_CHATS, reply_markup=main_menu())
        elif len(partners) == 1:
            finish_chat(bot, user_id, partners[0][0])
            send_ad(bot, user_id)
            bot.send_message(
                user_id,
                "🛑 Suhbat tugatildi. / 对话已结束。",
                reply_markup=main_menu()
            )
        else:
            markup = InlineKeyboardMarkup()
            for pid, name in partners:
                markup.add(InlineKeyboardButton(f"🛑 {short(name)}", callback_data=f"end:{pid}"))
            bot.send_message(
                user_id,
                "Qaysi suhbatni tugatamiz? / 要结束哪个对话？",
                reply_markup=markup
            )

    # ---------- Tugmalar: so'rov (Qabul/Rad/Blok) va suhbat (tanlash/tugatish) ----------
    @bot.callback_query_handler(
        func=lambda c: bool(c.data) and c.data.split(":")[0] in ("acc", "rej", "blk", "sel", "end"))
    def handle_buttons(call):
        user_id = call.from_user.id
        action, _, raw = call.data.partition(":")

        def answer(text=None, alert=False):
            try:
                bot.answer_callback_query(call.id, text=text, show_alert=alert)
            except Exception:
                pass

        def finish(text):
            answer()
            try:
                bot.edit_message_text(text, call.message.chat.id, call.message.message_id)
            except Exception:
                pass

        try:
            other_id = int(raw)
        except ValueError:
            answer()
            return

        if action == "acc":
            result = db.accept_request(user_id, other_id)
            if result == "ok":
                finish("✅ Qabul qilindi. / 已接受。")
                announce_connection(bot, other_id, user_id)
            elif result == "already":
                db.set_active(user_id, other_id)
                finish("ℹ️ Allaqachon bog‘langansiz. / 已经连接。")
            else:
                finish(MSG_EXPIRED)
        elif action == "rej":
            if db.resolve_request(user_id, other_id):
                try:
                    bot.send_message(
                        other_id,
                        "ℹ️ Suhbatdosh hozir suhbatlasha olmaydi. / 对方暂时无法聊天。",
                        reply_markup=main_menu()
                    )
                except Exception:
                    pass
                finish("❌ Rad etildi. / 已拒绝。")
            else:
                finish(MSG_EXPIRED)
        elif action == "blk":
            db.block_user(user_id, other_id)
            finish("🚫 Bloklandi. Ochish: /unblock / 已拉黑。解除：/unblock")
        elif action == "sel":
            if db.are_contacts(user_id, other_id):
                db.set_active(user_id, other_id)
                answer(f"✍️ Endi {db.get_user_name(other_id)} ga yozasiz / 现在写给 {db.get_user_name(other_id)}")
            else:
                answer("Bu suhbat tugagan. / 该对话已结束。", alert=True)
        else:  # end
            if finish_chat(bot, user_id, other_id):
                finish("🛑 Suhbat tugatildi. / 对话已结束。")
            else:
                finish("ℹ️ Bu suhbat allaqachon tugagan. / 该对话已结束。")

    # ---------- Ovozli xabar ----------
    @bot.message_handler(content_types=['voice'])
    def handle_voice(message):
        user_id = message.chat.id
        user_data = db.get_user(user_id)
        if not user_data or not user_data[1]:
            bot.send_message(user_id, MSG_NEED_START)
            return
        lang = user_data[1]
        if message.voice.duration and message.voice.duration > MAX_VOICE_SECONDS:
            bot.send_message(
                user_id,
                f"❌ Ovozli xabar {MAX_VOICE_SECONDS} soniyadan uzun bo‘lmasin. / 语音不能超过{MAX_VOICE_SECONDS}秒。"
            )
            return
        target = resolve_target(bot, message, user_id)
        if target is None:
            return
        partner_id, via_reply = target

        loading_msg = bot.send_message(user_id, "⏳ Ovoz tarjima qilinmoqda... / 语音翻译中...")
        try:
            file_info = bot.get_file(message.voice.file_id)
            file_url = f"https://api.telegram.org/file/bot{bot.token}/{file_info.file_path}"
            text = voice_to_text(file_url, voice_lang(user_id, lang))
            delete_message(bot, user_id, loading_msg.message_id)
            if not text:
                bot.send_message(user_id, "❌ Ovoz tushunilmadi. / 无法识别语音。")
                return
            translated = translate_text(text)
            if not translated:
                bot.send_message(user_id, "⚠️ Tarjima qilib bo‘lmadi, qayta urinib ko‘ring. / 翻译失败，请重试。")
                return
            deliver_text(bot, user_id, partner_id, f"🎤 Ovozli tarjima:\n💬 {translated}\n(Original: {text})")
            if detect_lang(text) == 'uz':
                send_voice_translation(bot, user_id, partner_id, translated, 'zh')
            notify_target(bot, user_id, partner_id, via_reply)
        except Exception as e:
            # Xato matnini foydalanuvchiga ko'rsatmaymiz (ichida maxfiy ma'lumot bo'lishi mumkin)
            print(f"Ovozli xabar xatosi: {safe_error(bot, e)}")
            delete_message(bot, user_id, loading_msg.message_id)
            bot.send_message(user_id, "⚠️ Xatolik yuz berdi, qayta urinib ko‘ring. / 出错了，请重试。")

    # ---------- Rasm va video ----------
    @bot.message_handler(content_types=['photo', 'video'])
    def handle_media(message):
        user_id = message.chat.id
        user_data = db.get_user(user_id)
        if not user_data or not user_data[1]:
            bot.send_message(user_id, MSG_NEED_START)
            return
        target = resolve_target(bot, message, user_id)
        if target is None:
            return
        partner_id, via_reply = target
        caption = message.caption or ""
        kwargs = {}
        if is_multi(partner_id):
            caption = f"👤 {db.get_user_name(user_id)}\n{caption}".strip()
            kwargs["reply_markup"] = reply_button(user_id)
        try:
            if message.content_type == 'photo':
                sent = bot.send_photo(partner_id, message.photo[-1].file_id, caption=caption, **kwargs)
            else:
                sent = bot.send_video(partner_id, message.video.file_id, caption=caption, **kwargs)
            db.save_route(partner_id, sent.message_id, user_id)
        except Exception as e:
            print(f"Media yuborilmadi: {safe_error(bot, e)}")
            bot.send_message(user_id, "⚠️ Yetkazib bo‘lmadi. / 发送失败。")
            return
        notify_target(bot, user_id, partner_id, via_reply)

    # ---------- Matn ----------
    @bot.message_handler(func=lambda m: True)
    def handle_text(message):
        user_id = message.chat.id
        text = message.text or ""
        user_data = db.get_user(user_id)
        if not user_data or not user_data[1]:
            bot.send_message(user_id, MSG_NEED_START)
            return
        lang = user_data[1]

        # Noma'lum buyruqlar suhbatdoshga tarjima bo'lib ketmasin
        if text.startswith('/'):
            bot.send_message(
                user_id,
                "ℹ️ Buyruqlar / 命令: /start, /chats, /stop, /mylink, /newlink, /unblock, /lang"
            )
            return

        target = resolve_target(bot, message, user_id)
        if target is None:
            return
        partner_id, via_reply = target

        if len(text) > MAX_TEXT_LEN:
            bot.send_message(
                user_id,
                f"❌ Xabar juda uzun (ko‘pi bilan {MAX_TEXT_LEN} belgi). / 消息太长（最多{MAX_TEXT_LEN}个字符）。"
            )
            return

        source = detect_lang(text)
        if source:
            db.set_detected_lang(user_id, source)
        translated = translate_text(text)
        if not translated:
            bot.send_message(user_id, "⚠️ Tarjima qilib bo‘lmadi, qayta urinib ko‘ring. / 翻译失败，请重试。")
            return

        try:
            deliver_text(bot, user_id, partner_id, f"💬 {translated}")
        except Exception as e:
            print(f"Xabar yetkazilmadi: {safe_error(bot, e)}")
            blocked = getattr(e, "error_code", None) == 403 or "chat not found" in str(e).lower()
            if blocked:
                db.end_conversation(user_id, partner_id)
                bot.send_message(
                    user_id,
                    f"❌ {db.get_user_name(partner_id)} botni bloklagan yoki topilmadi, suhbat tugatildi. / "
                    "对方已屏蔽机器人或未找到，对话已结束。",
                    reply_markup=main_menu()
                )
            else:
                bot.send_message(user_id, "⚠️ Xabar yetkazilmadi, qayta urinib ko‘ring. / 消息未送达，请重试。")
            return
        if source == 'uz':
            send_voice_translation(bot, user_id, partner_id, translated, 'zh')
        notify_target(bot, user_id, partner_id, via_reply)

        count = bot.msg_counts.get(user_id, 0) + 1
        bot.msg_counts[user_id] = count
        if count % AD_EVERY == 0:
            send_ad(bot, user_id)
            send_ad(bot, partner_id)