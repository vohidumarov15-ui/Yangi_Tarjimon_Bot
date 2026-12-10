import os
import sqlite3
import secrets
from contextlib import contextmanager

# Baza fayli har doim shu fayl turgan papkada (qaysi papkadan ishga tushirilishidan qat'i nazar)
DB_NAME = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bot_data.db")

REQUEST_TTL = "-1 day"        # suhbat so'rovi amal qilish muddati
MAX_PENDING_REQUESTS = 10     # bitta odamning bir vaqtda kutayotgan so'rovlari soni (spamga qarshi)
ROUTE_TTL = "-7 days"         # javob (reply) yo'naltirish ma'lumotlari necha kun saqlanadi


@contextmanager
def _db(immediate=False):
    """Har bir amal uchun alohida ulanish va tranzaksiya (xato bo'lsa ROLLBACK)."""
    conn = sqlite3.connect(DB_NAME, timeout=10, isolation_level=None)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
        yield conn
        conn.execute("COMMIT")
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def init_db():
    with _db(immediate=True) as c:
        c.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                first_name TEXT,
                lang TEXT,
                status TEXT,
                partner_id INTEGER
            )
        ''')
        # users.partner_id endi "hozir tanlangan suhbatdosh" (oddiy xabarlar shunga ketadi)
        for col, typ in (("ads_date", "TEXT"), ("ads_count", "INTEGER DEFAULT 0"),
                         ("link_token", "TEXT"), ("detected_lang", "TEXT")):
            try:
                c.execute(f"ALTER TABLE users ADD COLUMN {col} {typ}")
            except sqlite3.OperationalError:
                pass
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_link_token ON users(link_token)")

        # Suhbatdoshlar ro'yxati (ikki tomonlama): bitta odam bir nechta suhbatda bo'lishi mumkin
        c.execute('''
            CREATE TABLE IF NOT EXISTS contacts (
                owner_id INTEGER,
                partner_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (owner_id, partner_id)
            )
        ''')
        c.execute('''
            CREATE TABLE IF NOT EXISTS blocks (
                owner_id INTEGER,
                blocked_id INTEGER,
                PRIMARY KEY (owner_id, blocked_id)
            )
        ''')
        c.execute('''
            CREATE TABLE IF NOT EXISTS requests (
                requester_id INTEGER,
                owner_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (requester_id, owner_id)
            )
        ''')
        # Qaysi xabar kimdan kelgani (reply orqali to'g'ri odamga javob berish uchun)
        c.execute('''
            CREATE TABLE IF NOT EXISTS routes (
                chat_id INTEGER,
                message_id INTEGER,
                partner_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (chat_id, message_id)
            )
        ''')
        c.execute("CREATE INDEX IF NOT EXISTS idx_routes_created ON routes(created_at)")

        # Eski versiyadagi bir-biriga ulangan juftliklarni yangi tizimga ko'chiramiz
        old = c.execute(
            "SELECT user_id, partner_id FROM users WHERE status='chatting' AND partner_id IS NOT NULL"
        ).fetchall()
        for a, b in old:
            c.execute("INSERT OR IGNORE INTO contacts (owner_id, partner_id) VALUES (?, ?)", (a, b))
            c.execute("INSERT OR IGNORE INTO contacts (owner_id, partner_id) VALUES (?, ?)", (b, a))
        c.execute("UPDATE users SET status='idle' "
                  "WHERE status IN ('chatting', 'waiting_code', 'entering_code')")


# ---------- FOYDALANUVCHI ----------
def add_user(user_id, first_name):
    with _db(immediate=True) as c:
        c.execute("INSERT OR IGNORE INTO users (user_id, first_name, status) VALUES (?, ?, 'idle')",
                  (user_id, first_name))
        c.execute("UPDATE users SET first_name=? WHERE user_id=?", (first_name, user_id))


def set_lang(user_id, lang):
    with _db(immediate=True) as c:
        c.execute("UPDATE users SET lang=? WHERE user_id=?", (lang, user_id))


def get_user(user_id):
    """(first_name, lang, status, tanlangan_suhbatdosh) yoki None"""
    with _db() as c:
        return c.execute(
            "SELECT first_name, lang, status, partner_id FROM users WHERE user_id=?",
            (user_id,)
        ).fetchone()


def set_detected_lang(user_id, lang):
    """Foydalanuvchi oxirgi yozgan matn tili: 'uz' yoki 'zh' (ovozni tanishda ishlatiladi)."""
    with _db(immediate=True) as c:
        c.execute("UPDATE users SET detected_lang=? WHERE user_id=?", (lang, user_id))


def get_detected_lang(user_id):
    with _db() as c:
        row = c.execute("SELECT detected_lang FROM users WHERE user_id=?", (user_id,)).fetchone()
    return row[0] if row else None


def get_user_name(user_id):
    with _db() as c:
        row = c.execute("SELECT first_name FROM users WHERE user_id=?", (user_id,)).fetchone()
    return row[0] if row and row[0] else "Foydalanuvchi"


def count_users():
    with _db() as c:
        return c.execute("SELECT COUNT(*) FROM users").fetchone()[0]


# ---------- SUHBATDOSHLAR ----------
def get_partners(user_id):
    """Foydalanuvchining barcha suhbatdoshlari: [(id, ism), ...], eng yangisi birinchi."""
    with _db() as c:
        rows = c.execute(
            "SELECT c.partner_id, u.first_name FROM contacts c "
            "LEFT JOIN users u ON u.user_id = c.partner_id "
            "WHERE c.owner_id=? ORDER BY c.rowid DESC",
            (user_id,)
        ).fetchall()
    return [(pid, name or "Foydalanuvchi") for pid, name in rows]


def are_contacts(a, b):
    with _db() as c:
        return c.execute("SELECT 1 FROM contacts WHERE owner_id=? AND partner_id=?",
                         (a, b)).fetchone() is not None


def set_active(user_id, partner_id):
    """Oddiy (reply qilinmagan) xabarlar kimga ketishini belgilaydi."""
    with _db(immediate=True) as c:
        c.execute("UPDATE users SET partner_id=? WHERE user_id=?", (partner_id, user_id))


def get_active(user_id):
    with _db() as c:
        row = c.execute("SELECT partner_id FROM users WHERE user_id=?", (user_id,)).fetchone()
    return row[0] if row else None


def end_conversation(user_id, partner_id):
    """Ikki odam o'rtasidagi suhbatni tugatadi. Suhbat bor edimi: True/False."""
    with _db(immediate=True) as c:
        cur = c.execute(
            "DELETE FROM contacts WHERE (owner_id=? AND partner_id=?) OR (owner_id=? AND partner_id=?)",
            (user_id, partner_id, partner_id, user_id)
        )
        existed = cur.rowcount > 0
        c.execute("UPDATE users SET partner_id=NULL WHERE user_id=? AND partner_id=?",
                  (user_id, partner_id))
        c.execute("UPDATE users SET partner_id=NULL WHERE user_id=? AND partner_id=?",
                  (partner_id, user_id))
        return existed


# ---------- JAVOB (REPLY) YO'NALTIRISH ----------
def save_route(chat_id, message_id, partner_id):
    """chat_id dagi message_id xabar partner_id dan kelganini eslab qoladi."""
    with _db(immediate=True) as c:
        c.execute("DELETE FROM routes WHERE created_at < datetime('now', ?)", (ROUTE_TTL,))
        c.execute("INSERT OR REPLACE INTO routes (chat_id, message_id, partner_id) VALUES (?, ?, ?)",
                  (chat_id, message_id, partner_id))


def get_route(chat_id, message_id):
    with _db() as c:
        row = c.execute("SELECT partner_id FROM routes WHERE chat_id=? AND message_id=?",
                        (chat_id, message_id)).fetchone()
    return row[0] if row else None


# ---------- DOIMIY SHAXSIY HAVOLA ----------
def get_link_token(user_id):
    """Foydalanuvchining doimiy havola kaliti (yo'q bo'lsa yaratadi)."""
    with _db(immediate=True) as c:
        row = c.execute("SELECT link_token FROM users WHERE user_id=?", (user_id,)).fetchone()
        if row is None:
            return None
        if row[0]:
            return row[0]
        token = secrets.token_urlsafe(8)
        c.execute("UPDATE users SET link_token=? WHERE user_id=?", (token, user_id))
        return token


def reset_link_token(user_id):
    """Yangi havola kaliti yaratadi: eski havola ishlamay qoladi, kutayotgan so'rovlar o'chadi."""
    with _db(immediate=True) as c:
        token = secrets.token_urlsafe(8)
        c.execute("UPDATE users SET link_token=? WHERE user_id=?", (token, user_id))
        c.execute("DELETE FROM requests WHERE owner_id=?", (user_id,))
        return token


def find_user_by_link_token(token):
    token = (token or "").strip()
    if not token or len(token) > 64:
        return None
    with _db() as c:
        row = c.execute("SELECT user_id FROM users WHERE link_token=?", (token,)).fetchone()
    return row[0] if row else None


# ---------- SO'ROVLAR ----------
def create_request(requester_id, owner_id):
    """
    Suhbat so'rovi yaratadi. Natija: "ok", "blocked" (jimgina e'tiborsiz), "exists", "limit".
    """
    with _db(immediate=True) as c:
        c.execute("DELETE FROM requests WHERE created_at < datetime('now', ?)", (REQUEST_TTL,))
        if c.execute("SELECT 1 FROM blocks WHERE owner_id=? AND blocked_id=?",
                     (owner_id, requester_id)).fetchone():
            return "blocked"
        if c.execute("SELECT 1 FROM requests WHERE requester_id=? AND owner_id=?",
                     (requester_id, owner_id)).fetchone():
            return "exists"
        pending = c.execute("SELECT COUNT(*) FROM requests WHERE requester_id=?",
                            (requester_id,)).fetchone()[0]
        if pending >= MAX_PENDING_REQUESTS:
            return "limit"
        c.execute("INSERT INTO requests (requester_id, owner_id) VALUES (?, ?)",
                  (requester_id, owner_id))
        return "ok"


def accept_request(owner_id, requester_id):
    """
    So'rovni qabul qiladi va ikkalasini suhbatdosh qiladi.
    Natija: "ok", "already" (allaqachon suhbatda), "expired".
    """
    with _db(immediate=True) as c:
        req = c.execute(
            "SELECT 1 FROM requests WHERE requester_id=? AND owner_id=? "
            "AND created_at >= datetime('now', ?)",
            (requester_id, owner_id, REQUEST_TTL)
        ).fetchone()
        if not req:
            return "expired"
        owner = c.execute("SELECT 1 FROM users WHERE user_id=?", (owner_id,)).fetchone()
        other = c.execute("SELECT 1 FROM users WHERE user_id=?", (requester_id,)).fetchone()
        c.execute("DELETE FROM requests WHERE (requester_id=? AND owner_id=?) "
                  "OR (requester_id=? AND owner_id=?)",
                  (requester_id, owner_id, owner_id, requester_id))
        if owner is None or other is None:
            return "expired"
        if c.execute("SELECT 1 FROM contacts WHERE owner_id=? AND partner_id=?",
                     (owner_id, requester_id)).fetchone():
            return "already"
        c.execute("INSERT OR IGNORE INTO contacts (owner_id, partner_id) VALUES (?, ?)",
                  (owner_id, requester_id))
        c.execute("INSERT OR IGNORE INTO contacts (owner_id, partner_id) VALUES (?, ?)",
                  (requester_id, owner_id))
        # Ikkalasi ham yangi suhbatdoshni "tanlangan" qiladi
        c.execute("UPDATE users SET partner_id=? WHERE user_id=?", (requester_id, owner_id))
        c.execute("UPDATE users SET partner_id=? WHERE user_id=?", (owner_id, requester_id))
        return "ok"


def resolve_request(owner_id, requester_id):
    """So'rovni o'chiradi (rad etish uchun). So'rov bor edimi: True/False."""
    with _db(immediate=True) as c:
        cur = c.execute("DELETE FROM requests WHERE requester_id=? AND owner_id=?",
                        (requester_id, owner_id))
        return cur.rowcount > 0


def block_user(owner_id, blocked_id):
    with _db(immediate=True) as c:
        c.execute("INSERT OR IGNORE INTO blocks (owner_id, blocked_id) VALUES (?, ?)",
                  (owner_id, blocked_id))
        c.execute("DELETE FROM requests WHERE requester_id=? AND owner_id=?",
                  (blocked_id, owner_id))


def clear_blocks(owner_id):
    """Barcha bloklanganlarni ochadi. Nechta odam ochilganini qaytaradi."""
    with _db(immediate=True) as c:
        cur = c.execute("DELETE FROM blocks WHERE owner_id=?", (owner_id,))
        return cur.rowcount


# ---------- REKLAMA LIMITI ----------
def can_send_ad(user_id, limit=5):
    """
    Foydalanuvchiga bugun yana reklama yuborish mumkinmi?
    Mumkin bo'lsa hisoblagichni oshiradi va True qaytaradi.
    """
    with _db(immediate=True) as c:
        row = c.execute("SELECT ads_date, ads_count FROM users WHERE user_id=?",
                        (user_id,)).fetchone()
        if row is None:
            return False
        today = c.execute("SELECT date('now')").fetchone()[0]
        ads_date, ads_count = row
        ads_count = ads_count or 0
        if ads_date != today:
            ads_count = 0
        if ads_count >= limit:
            return False
        c.execute("UPDATE users SET ads_date=?, ads_count=? WHERE user_id=?",
                  (today, ads_count + 1, user_id))
        return True