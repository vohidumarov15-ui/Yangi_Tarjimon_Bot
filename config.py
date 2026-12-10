
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

TOKEN = os.getenv("BOT_TOKEN")  # .env fayldagi nom bilan bir xil bo'lsin

if not TOKEN:
    raise ValueError("BOT_TOKEN topilmadi! .env faylni tekshiring.")
