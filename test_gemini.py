import os

import requests
from dotenv import load_dotenv

load_dotenv()

key = os.getenv("GEMINI_API_KEY")
model = os.getenv("GEMINI_MODEL")

print("Model nomi:", repr(model))
if not key:
    raise SystemExit("GEMINI_API_KEY topilmadi (.env faylni tekshiring)")

# Kalitning o'zi ko'rsatilmaydi, faqat uning shakli
print("Kalit uzunligi:", len(key), "| boshi:", key[:3], "| oxiri (repr):", repr(key[-2:]))
if key != key.strip():
    print("DIQQAT: kalit boshida/oxirida bo'shliq bor!")
if key[:1] in "\"'":
    print("DIQQAT: kalit tirnoq bilan boshlanyapti, tirnoqni olib tashlang!")

url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
body = {"contents": [{"parts": [{"text": "Translate to Chinese: salom"}]}]}

attempts = [
    ("sarlavha x-goog-api-key", dict(headers={"x-goog-api-key": key})),
    ("manzil ?key=", dict(params={"key": key})),
    ("Authorization: Bearer", dict(headers={"Authorization": "Bearer " + key})),
]

for name, kwargs in attempts:
    try:
        r = requests.post(url, json=body, timeout=20, **kwargs)
        print(f"\n[{name}] -> {r.status_code}")
        print(r.text[:400])
    except Exception as e:
        print(f"\n[{name}] -> xato: {type(e).__name__}")


# ---------- Mavjud modellar ro'yxati va ularni sinash ----------
print("\n--- Modellar ro'yxati ---")
try:
    r = requests.get(
        "https://generativelanguage.googleapis.com/v1beta/models",
        headers={"x-goog-api-key": key},
        params={"pageSize": 100},
        timeout=20,
    )
    print("holat:", r.status_code)
    if r.status_code == 200:
        names = [
            m["name"].replace("models/", "")
            for m in r.json().get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])
        ]
        flash = [n for n in names if "flash" in n]
        print("Sizning model ro'yxatda bormi:", model in names)
        print("'flash' modellar:", flash[:20] if flash else names[:20])
        for name in flash[:3]:
            u = f"https://generativelanguage.googleapis.com/v1beta/models/{name}:generateContent"
            rr = requests.post(u, json=body, headers={"x-goog-api-key": key}, timeout=20)
            print(f"  {name} -> {rr.status_code}")
    else:
        print(r.text[:400])
except Exception as e:
    print("xato:", type(e).__name__)


# ---------- Vertex AI "express mode" manzili (taxminiy tekshiruv) ----------
print("\n--- Vertex AI express manzili ---")
vertex_url = f"https://aiplatform.googleapis.com/v1/publishers/google/models/{model}:generateContent"
vertex_body = {"contents": [{"role": "user", "parts": [{"text": "Translate to Chinese: salom"}]}]}
for name, kwargs in (
    ("?key=", dict(params={"key": key})),
    ("x-goog-api-key", dict(headers={"x-goog-api-key": key})),
):
    try:
        r = requests.post(vertex_url, json=vertex_body, timeout=20, **kwargs)
        print(f"[{name}] -> {r.status_code}")
        print(r.text[:300])
    except Exception as e:
        print(f"[{name}] -> xato: {type(e).__name__}")