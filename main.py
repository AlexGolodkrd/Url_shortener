import hashlib
import sqlite3
import string
from pathlib import Path

import redis
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, HttpUrl

app = FastAPI(title="Clck-Clone URL Shortener")

# Подключение к Redis (если не установлен — работает через БД без ошибок)
try:
    cache = redis.Redis(host="localhost", port=6379, decode_responses=True)
    cache.ping()
    REDIS_AVAILABLE = True
except redis.ConnectionError:
    REDIS_AVAILABLE = False

# Инициализация SQLite
conn = sqlite3.connect("links.db", check_same_thread=False)
cursor = conn.cursor()
cursor.execute("""
    CREATE TABLE IF NOT EXISTS urls (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        url_hash TEXT UNIQUE NOT NULL,
        original_url TEXT NOT NULL,
        clicks INTEGER DEFAULT 0
    )
""")
conn.commit()

ALPHABET = string.digits + string.ascii_lowercase + string.ascii_uppercase
BASE = len(ALPHABET)


def encode_base62(num: int) -> str:
    if num == 0:
        return ALPHABET
    chars = []
    while num > 0:
        chars.append(ALPHABET[num % BASE])
        num //= BASE
    return "".join(reversed(chars))


def decode_base62(short_code: str) -> int:
    num = 0
    for char in short_code:
        num = num * BASE + ALPHABET.index(char)
    return num


def get_url_hash(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


class URLRequest(BaseModel):
    url: HttpUrl


@app.get("/", response_class=HTMLResponse)
def read_root() -> str:
    html_path = Path("index.html")
    if not html_path.exists():
        return "<h1>Файл index.html не найден</h1>"
    return html_path.read_text(encoding="utf-8")


@app.post("/shorten")
def create_short_url(request: URLRequest, req: Request) -> dict[str, str | bool]:
    original_url = str(request.url)
    url_hash = get_url_hash(original_url)
    base_url = str(req.base_url).rstrip("/")

    cursor.execute("SELECT id FROM urls WHERE url_hash = ?", (url_hash,))
    existing_row = cursor.fetchone()

    if existing_row:
        url_id = existing_row
        short_code = encode_base62(url_id + 100000)
        return {
            "short_url": f"{base_url}/{short_code}",
            "code": short_code,
            "is_duplicate": True,
        }

    try:
        cursor.execute(
            "INSERT INTO urls (url_hash, original_url) VALUES (?, ?)",
            (url_hash, original_url),
        )
        conn.commit()
        url_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        cursor.execute("SELECT id FROM urls WHERE url_hash = ?", (url_hash,))
        url_id = cursor.fetchone()

    short_code = encode_base62(url_id + 100000)

    if REDIS_AVAILABLE:
        cache.setex(short_code, 86400, original_url)

    return {
        "short_url": f"{base_url}/{short_code}",
        "code": short_code,
        "is_duplicate": False,
    }


@app.get("/{short_code}")
def redirect_to_original(short_code: str) -> RedirectResponse:
    if REDIS_AVAILABLE:
        cached_url = cache.get(short_code)
        if cached_url:
            return RedirectResponse(url=cached_url, status_code=302)

    try:
        url_id = decode_base62(short_code) - 100000
    except ValueError as err:
        raise HTTPException(status_code=404, detail="Неверный формат ссылки") from err

    cursor.execute("SELECT original_url FROM urls WHERE id = ?", (url_id,))
    row = cursor.fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="Ссылка не найдена")

    original_url = row

    if REDIS_AVAILABLE:
        cache.setex(short_code, 86400, original_url)

    return RedirectResponse(url=original_url, status_code=302)
