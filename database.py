import sqlite3
import random
import string

DB_NAME = "bot_data.db"

def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            first_name TEXT,
            lang TEXT,
            status TEXT,
            partner_id INTEGER
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS rooms (
            code TEXT PRIMARY KEY,
            creator_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

def add_user(user_id, first_name):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, first_name) VALUES (?, ?)", (user_id, first_name))
    conn.commit()
    conn.close()

def set_lang(user_id, lang):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("UPDATE users SET lang=? WHERE user_id=?", (lang, user_id))
    conn.commit()
    conn.close()

def set_status(user_id, status, partner_id=None):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("UPDATE users SET status=?, partner_id=? WHERE user_id=?", (status, partner_id, user_id))
    conn.commit()
    conn.close()

def get_user(user_id):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT first_name, lang, status, partner_id FROM users WHERE user_id=?", (user_id,))
    res = c.fetchone()
    conn.close()
    return res

# ---------- KOD ORQALI ULASH ----------
def create_room(user_id):
    # 3 xonali kod
    code = ''.join(random.choices(string.digits, k=3))
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    # Eski kodlarni o'chiramiz (1 kundan eski)
    c.execute("DELETE FROM rooms WHERE datetime(created_at) < datetime('now', '-1 day')")
    c.execute("INSERT INTO rooms (code, creator_id) VALUES (?, ?)", (code, user_id))
    # Yaratuvchini 'waiting_code' holatiga o'tkazamiz
    c.execute("UPDATE users SET status='waiting_code', partner_id=NULL WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()
    return code

def join_room(user_id, code):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT creator_id FROM rooms WHERE code=?", (code,))
    res = c.fetchone()
    if not res:
        conn.close()
        return None
    creator_id = res[0]
    if creator_id == user_id:
        conn.close()
        return None  # o'z xonasiga o'zi kira olmaydi
    # Ikkala foydalanuvchini bog'laymiz (oldingi holatlar tozalangan bo'lishi kerak)
    c.execute("UPDATE users SET status='chatting', partner_id=? WHERE user_id=?", (creator_id, user_id))
    c.execute("UPDATE users SET status='chatting', partner_id=? WHERE user_id=?", (user_id, creator_id))
    c.execute("DELETE FROM rooms WHERE code=?", (code,))
    conn.commit()
    conn.close()
    return creator_id

def unpair(user_id):
    """
    Foydalanuvchini va uning sherigini chat holatidan chiqaradi.
    Agar foydalanuvchi hech kim bilan bog'lanmagan bo'lsa, faqat o'zini tozalaydi.
    """
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT partner_id FROM users WHERE user_id=?", (user_id,))
    res = c.fetchone()
    if res and res[0]:
        partner_id = res[0]
        c.execute("UPDATE users SET status='idle', partner_id=NULL WHERE user_id=?", (user_id,))
        c.execute("UPDATE users SET status='idle', partner_id=NULL WHERE user_id=?", (partner_id,))
    else:
        c.execute("UPDATE users SET status='idle', partner_id=NULL WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()