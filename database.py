import sqlite3

DB_NAME = "bot_users.db"


def init_db():
    """Baza va foydalanuvchilar jadvalini yaratish"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    # Foydalanuvchilar jadvali
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            first_name TEXT,
            lang TEXT,
            status TEXT DEFAULT 'idle',  -- idle, searching, chatting
            partner_id INTEGER DEFAULT NULL
        )
    ''')

    conn.commit()
    conn.close()
    print("💾 Ma'lumotlar bazasi muvaffaqiyatli tayyorlandi!")


def add_or_update_user(user_id, first_name, lang):
    """Foydalanuvchi tilni tanlaganda bazaga yozish yoki yangilash"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute('''
        INSERT INTO users (user_id, first_name, lang, status, partner_id)
        VALUES (?, ?, ?, 'idle', NULL)
        ON CONFLICT(user_id) DO UPDATE SET lang=?, status='idle', partner_id=NULL
    ''', (user_id, first_name, lang, lang))

    conn.commit()
    conn.close()


def set_status(user_id, status, partner_id=None):
    """Foydalanuvchi holatini o'zgartirish (searching, chatting, idle)"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('UPDATE users SET status=?, partner_id=? WHERE user_id=?', (status, partner_id, user_id))
    conn.commit()
    conn.close()


def find_partner(user_id, my_lang):
    """Suhbatdosh qidirish: o'zi bo'lmagan va boshqa tildagi 'searching' holatdagi odamni topish"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    # Bizga qarama-qarshi tilni aniqlaymiz
    target_lang = "🇨🇳 Xitoycha" if my_lang == "🇺🇿 Uzbekcha" else "🇺🇿 Uzbekcha"

    cursor.execute('''
        SELECT user_id, first_name FROM users 
        WHERE lang=? AND status='searching' AND user_id!=? 
        LIMIT 1
    ''', (target_lang, user_id))

    partner = cursor.fetchone()
    conn.close()
    return partner  # (partner_id, partner_name) qaytadi yoki None