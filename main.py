import asyncio
import hashlib
import hmac
import logging
import ipaddress
import json
import os
import secrets
import sqlite3
import time
import uuid
from contextvars import ContextVar
from io import BytesIO
from PIL import Image, ImageOps
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import aiosqlite
import httpx
from aiogram.types import Update
from dotenv import dotenv_values
from fastapi import FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from bot import dp, get_bot
from config import DB_NAME, WEBHOOK_SECRET

app = FastAPI(title="Korea Cosmetic Admin & Mini App API")
MAX_FEATURED_PRODUCTS = 4
logger = logging.getLogger(__name__)
_local_admin_request: ContextVar[bool] = ContextVar("local_admin_request", default=False)


@app.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, bool]:
    if not WEBHOOK_SECRET:
        raise HTTPException(status_code=503, detail="WEBHOOK_SECRET serverda sozlanmagan.")
    if not hmac.compare_digest(x_telegram_bot_api_secret_token or "", WEBHOOK_SECRET):
        raise HTTPException(status_code=403, detail="Webhook secret noto‘g‘ri.")
    try:
        telegram_bot = get_bot()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    try:
        update = Update.model_validate(
            await request.json(),
            context={"bot": telegram_bot},
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Telegram update formati noto‘g‘ri.") from exc
    await dp.feed_update(telegram_bot, update)
    return {"ok": True}


@app.middleware("http")
async def identify_local_admin_request(request: Request, call_next):
    client_host = request.client.host if request.client else ""
    request_host = request.url.hostname or ""
    forwarded_host = request.headers.get("x-forwarded-host", "").split(",", 1)[0].strip()
    forwarded_hostname = urlsplit(f"//{forwarded_host}").hostname or ""
    codespaces_domain = os.getenv("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN", "").strip()
    request_hosts = (request_host, forwarded_hostname)

    def is_loopback_or_localhost(host: str) -> bool:
        if host.casefold() == "localhost":
            return True
        try:
            return ipaddress.ip_address(host).is_loopback
        except ValueError:
            return False

    is_local = (
        is_loopback_or_localhost(client_host)
        and is_loopback_or_localhost(request_host)
    ) or (
        os.getenv("CODESPACES", "").casefold() == "true"
        and bool(codespaces_domain)
        and any(
            host.casefold().endswith(f".{codespaces_domain.casefold()}")
            for host in request_hosts
        )
    )
    token = _local_admin_request.set(is_local)
    try:
        return await call_next(request)
    finally:
        _local_admin_request.reset(token)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(DB_NAME)
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

try:
    from config import ADMIN_ID as _CONFIG_ADMIN_ID  # type: ignore
except Exception:
    _CONFIG_ADMIN_ID = 8745716049

try:
    from config import ADMIN_NAME as _CONFIG_ADMIN_NAME  # type: ignore
except Exception:
    _CONFIG_ADMIN_NAME = "Bosh admin"

try:
    from config import BOT_TOKEN as _CONFIG_BOT_TOKEN  # type: ignore
except Exception:
    _CONFIG_BOT_TOKEN = ""

try:
    from config import ORDER_GROUP_ID as _CONFIG_ORDER_GROUP_ID  # type: ignore
except Exception:
    _CONFIG_ORDER_GROUP_ID = ""

SUPER_ADMIN_ID = int(os.getenv("ADMIN_ID") or _CONFIG_ADMIN_ID or 8745716049)
SUPER_ADMIN_NAME = str(os.getenv("ADMIN_NAME") or _CONFIG_ADMIN_NAME or "Bosh admin").strip()
ADMIN_ACCESS_TOKEN = str(os.getenv("ADMIN_ACCESS_TOKEN") or "").strip()
TEMPORARY_ADMIN_ID = "temporary-password-admin"
ORDER_GROUP_ID = str(os.getenv("ORDER_GROUP_ID") or _CONFIG_ORDER_GROUP_ID or "").strip()

ADMIN_TELEGRAM_USERNAME = str(os.getenv("ADMIN_TELEGRAM_USERNAME") or "").strip()
BOT_USERNAME = str(os.getenv("BOT_USERNAME") or "").strip()
PAYMENT_CARD_NUMBER = str(os.getenv("PAYMENT_CARD_NUMBER") or "").strip()
PAYMENT_CARD_HOLDER = str(os.getenv("PAYMENT_CARD_HOLDER") or "").strip()

_BOT_TOKEN_PLACEHOLDERS = {
    "",
    "sizning_bot_tokeningiz",
    "your_bot_token",
    "your_bot_token_here",
}


def _usable_bot_token(value: Any) -> str:
    token = str(value or "").strip()
    return "" if token.casefold() in _BOT_TOKEN_PLACEHOLDERS else token


def get_bot_token() -> str:
    token = _usable_bot_token(os.getenv("BOT_TOKEN"))
    if token:
        return token
    try:
        token = _usable_bot_token(dotenv_values(BASE_DIR / ".env").get("BOT_TOKEN"))
    except (OSError, UnicodeError) as exc:
        logger.warning("[telegram] .env faylini o‘qib bo‘lmadi (%s).", type(exc).__name__)
    if token:
        return token
    return _usable_bot_token(_CONFIG_BOT_TOKEN)


def telegram_webapp_user_id(init_data: str, bot_token: str) -> str:
    if not init_data or not bot_token:
        return ""
    try:
        pairs = parse_qsl(init_data, keep_blank_values=True)
        values = dict(pairs)
        received_hash = values.pop("hash", "")
        auth_date = int(values.get("auth_date", ""))
        user = json.loads(values.get("user", "{}"))
    except (TypeError, ValueError):
        return ""
    if len(values) + 1 != len(pairs) or not received_hash:
        return ""
    now = int(time.time())
    if auth_date > now + 60 or now - auth_date > 86400:
        return ""
    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_hash, received_hash):
        return ""
    user_id = user.get("id") if isinstance(user, dict) else None
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        return ""
    return str(user_id)


BOT_TOKEN = get_bot_token()

ORDER_STATUS_TELEGRAM_MESSAGES = {
    "accepted": "Buyurtmangiz #{order_id} qabul qilindi! Tez orada yetkazib beramiz.",
    "preparing": "Buyurtmangiz #{order_id} yig‘ilmoqda.",
    "shipped": "Buyurtmangiz #{order_id} kuryerga topshirildi.",
    "completed": "Buyurtmangiz #{order_id} muvaffaqiyatli yakunlandi. Xaridingiz uchun rahmat!",
    "cancelled": "Buyurtmangiz #{order_id} bekor qilindi.",
}


async def notify_customer_order_status(
    order_id: int,
    telegram_user_id: str,
    status: str,
) -> bool:
    bot_token = get_bot_token()
    if not bot_token:
        logger.warning(
            "[telegram] BOT_TOKEN bo‘sh; buyurtma #%s holati mijozga yuborilmadi.",
            order_id,
        )
        return False
    chat_id = str(telegram_user_id or "").strip()
    if not chat_id:
        logger.warning(
            "[telegram] Buyurtma #%s mijozida tasdiqlangan Telegram ID yo‘q; xabar yuborilmadi.",
            order_id,
        )
        return False
    with sqlite3.connect(DB_PATH) as conn:
        active_user = conn.execute(
            "SELECT 1 FROM bot_users WHERE telegram_id = ? AND is_active = 1",
            (chat_id,),
        ).fetchone()
    if not active_user:
        logger.warning(
            "[telegram] Buyurtma #%s mijoz botni boshlamagan yoki xabarlardan chiqqan; status yuborilmadi.",
            order_id,
        )
        return False
    message_template = ORDER_STATUS_TELEGRAM_MESSAGES.get(status)
    if not message_template:
        logger.error(
            "[telegram] Buyurtma #%s uchun noma’lum holat: %s.",
            order_id,
            status,
        )
        return False
    message = message_template.format(order_id=order_id)

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"https://api.telegram.org/bot{bot_token}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": f"📦 <b>Buyurtma #{order_id}</b>\n{message}",
                    "parse_mode": "HTML",
                },
            )
    except httpx.RequestError as exc:
        logger.warning(
            "[telegram] Buyurtma #%s xabari yuborilmadi (%s).",
            order_id,
            type(exc).__name__,
        )
        return False

    try:
        result = response.json()
    except ValueError:
        result = {}
    if not response.is_success or not isinstance(result, dict) or not result.get("ok"):
        description = str(result.get("description") or "").strip() if isinstance(result, dict) else ""
        logger.warning(
            "[telegram] Buyurtma #%s xabari yuborilmadi (HTTP %s%s).",
            order_id,
            response.status_code,
            f": {description[:200]}" if description else "",
        )
        return False
    logger.info("[telegram] Buyurtma #%s status xabari mijozga yuborildi.", order_id)
    return True


CATEGORY_DEFAULT_ICONS = {
    "Barchasi": "grid",
    "Toner": "drop",
    "Serum": "sparkles",
    "SPF": "sun",
    "Krem": "jar",
}
CATEGORY_ICON_COLORS = {
    "grid": "#cf456d",
    "drop": "#1684a0",
    "sparkles": "#8a4fc0",
    "pill": "#4979b8",
    "sun": "#c28000",
    "jar": "#cf6545",
    "leaf": "#4b8c45",
    "mask": "#7851b8",
    "foam": "#208c91",
    "lipstick": "#cc4568",
    "hair": "#348564",
    "body": "#b86822",
    "makeup": "#cc4568",
    "shampoo": "#348564",
    "perfume": "#a54669",
    "heart": "#c94f70",
    "nails": "#b24c79",
    "bag": "#a46c50",
    "bath": "#268c91",
    "gift": "#9b68b5",
}
CATEGORY_STICKER_MIGRATION = {
    "🛍️": "grid",
    "💧": "drop",
    "✨": "sparkles",
    "☀️": "sun",
    "🧴": "jar",
    "🍃": "leaf",
    "🧖": "mask",
    "🫧": "foam",
    "💄": "lipstick",
    "🪮": "hair",
    "🌸": "sparkles",
}
CATEGORY_ICON_RULES = (
    (("barchasi", "hammasi", "all", "все", "товары"), "grid"),
    (("spf", "quyosh", "zashita", "himoya", "sun", "sunscreen", "solnech", "солнц", "защит"), "sun"),
    (("toner", "tonik", "тонер", "тоник"), "drop"),
    (("serum", "essensiya", "essence", "ampoule", "ампул", "эссен"), "sparkles"),
    (("makyaj", "makiyaj", "boyoq", "bo'yoq", "pomada", "pudra", "tush", "rumyana", "tonal", "ten", "kosmetika", "qalam", "kontur", "blesk", "makeup", "lipstick", "губ"), "makeup"),
    (("soch maska", "hair mask"), "shampoo"),
    (("soch", "shanpun", "shampun", "balzam", "konditsioner", "keratinga", "hair", "волос", "шампун"), "shampoo"),
    (("dori", "darmon", "vitamin", "tabletka", "kapsula", "malham", "apteka", "tibbiy", "shifo", "dorilar", "medicine", "medication", "pharmacy", "tablet", "таблет", "лекарств", "аптек", "капсул"), "pill"),
    (("krem", "cream", "moistur", "emulsion", "эмульс", "крем"), "jar"),
    (("yuz", "penka", "essensiya", "niqob", "maska", "mask", "patch", "skrabs", "piling", "face", "очищ", "пен"), "drop"),
    (("atir", "parfyum", "parfum", "sprey", "mist", "xushbo'y", "xushbo‘y", "perfume", "fragrance"), "perfume"),
    (("bola", "bolalar", "chaqaloq", "baby", "дет"), "heart"),
    (("tirnoq", "lak", "manikyur", "pedikyur", "nail", "ногт"), "nails"),
    (("aksessuar", "cho'tka", "cho‘tka", "salfetka", "paxta", "taroq", "rezinka", "accessor", "расчес"), "bag"),
    (("tana", "sovun", "gel", "dush", "loson", "skrab", "dezodorant", "body", "soap", "shower", "wash", "yuv", "foam", "ko'pik", "ko‘pik", "koʻpik"), "bath"),
    (("oil", "moy", "масло", "yog'"), "drop"),
    (("aloe", "aloy", "leaf", "centella", "сентел", "барьер"), "leaf"),
)


def category_icon_for_name(name: str) -> str:
    normalized = (
        name.casefold()
        .replace("’", "'")
        .replace("‘", "'")
        .replace("ʻ", "'")
        .replace("ʼ", "'")
    )
    for keywords, icon in CATEGORY_ICON_RULES:
        if any(keyword in normalized for keyword in keywords):
            return icon
    return "sparkles"


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
@app.on_event("startup")
async def startup_database():
    loop = asyncio.get_running_loop()
    await loop.run_in_executor(None, init_db)




def init_db() -> None:
    with sqlite3.connect(DB_PATH, timeout=30.0) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE,
                name TEXT NOT NULL,
                brand TEXT DEFAULT '',
                volume TEXT DEFAULT '',
                category TEXT DEFAULT 'Barchasi',
                skin_type TEXT DEFAULT 'Barcha teri turlariga',
                description TEXT DEFAULT '',
                image_url TEXT DEFAULT '',
                price INTEGER DEFAULT 0,
                stock INTEGER DEFAULT 0
            )
            """
        )
        product_columns = {
            row[1]: row
            for row in conn.execute("PRAGMA table_info(products)").fetchall()
        }
        if "stock" not in product_columns:
            if "stock_qty" in product_columns:
                try:
                    conn.execute("ALTER TABLE products RENAME COLUMN stock_qty TO stock")
                except sqlite3.OperationalError:
                    product_columns = {
                        row[1]: row
                        for row in conn.execute("PRAGMA table_info(products)").fetchall()
                    }
                    if "stock" not in product_columns:
                        raise
            else:
                conn.execute("ALTER TABLE products ADD COLUMN stock INTEGER DEFAULT 0")
            product_columns = {
                row[1]: row
                for row in conn.execute("PRAGMA table_info(products)").fetchall()
            }
        if "image_urls" not in product_columns:
            conn.execute("ALTER TABLE products ADD COLUMN image_urls TEXT DEFAULT '[]'")
            products_with_images = conn.execute(
                "SELECT id, image_url FROM products"
            ).fetchall()
            conn.executemany(
                "UPDATE products SET image_urls = ? WHERE id = ?",
                [
                    (
                        json.dumps([str(row[1]).strip()] if row[1] else []),
                        row[0],
                    )
                    for row in products_with_images
                ],
            )
        if "is_featured" not in product_columns:
            conn.execute("ALTER TABLE products ADD COLUMN is_featured INTEGER DEFAULT 0")
        featured_ids = conn.execute(
            "SELECT id FROM products WHERE is_featured = 1 ORDER BY id DESC"
        ).fetchall()
        conn.executemany(
            "UPDATE products SET is_featured = 0 WHERE id = ?",
            [(row[0],) for row in featured_ids[MAX_FEATURED_PRODUCTS:]],
        )
        conn.execute(
            "UPDATE products SET is_featured = 0 WHERE is_featured = 1 AND COALESCE(stock, 0) <= 0"
        )
        featured_count = conn.execute(
            "SELECT COUNT(*) FROM products WHERE is_featured = 1"
        ).fetchone()[0]
        available_slots = MAX_FEATURED_PRODUCTS - featured_count
        if available_slots > 0:
            unfeatured_ids = conn.execute(
                """
                SELECT id FROM products
                WHERE COALESCE(is_featured, 0) = 0 AND COALESCE(stock, 0) > 0
                ORDER BY id DESC LIMIT ?
                """,
                (available_slots,),
            ).fetchall()
            conn.executemany(
                "UPDATE products SET is_featured = 1 WHERE id = ?",
                [(row[0],) for row in unfeatured_ids],
            )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS stock_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                product_name TEXT NOT NULL,
                previous_stock INTEGER NOT NULL,
                new_stock INTEGER NOT NULL,
                previous_price INTEGER NOT NULL,
                new_price INTEGER NOT NULL,
                reason TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        stock_log_columns = {
            row[1]
            for row in conn.execute("PRAGMA table_info(stock_logs)").fetchall()
        }
        if "reason" not in stock_log_columns:
            conn.execute(
                "ALTER TABLE stock_logs ADD COLUMN reason TEXT NOT NULL DEFAULT ''"
            )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_stock_logs_created_at ON stock_logs(created_at DESC, id DESC)"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS warehouse_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                product_name TEXT NOT NULL,
                sale_type TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                unit_price INTEGER NOT NULL,
                total_price INTEGER NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_warehouse_history_created_at "
            "ON warehouse_history(created_at DESC, id DESC)"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT DEFAULT '',
                user_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                location TEXT DEFAULT '',
                address TEXT DEFAULT '',
                delivery_type TEXT NOT NULL DEFAULT 'taxi_client_paid',
                payment_type TEXT DEFAULT '',
                items_json TEXT NOT NULL,
                total_price INTEGER DEFAULT 0,
                status TEXT DEFAULT 'new',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                status_updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                tracking_token_hash TEXT DEFAULT ''
            )
            """
        )
        order_columns = {
            row[1]: row
            for row in conn.execute("PRAGMA table_info(orders)").fetchall()
        }
        if "delivery_type" not in order_columns:
            conn.execute(
                "ALTER TABLE orders ADD COLUMN delivery_type TEXT NOT NULL DEFAULT 'taxi_client_paid'"
            )
        if "handled_by" not in order_columns:
            conn.execute("ALTER TABLE orders ADD COLUMN handled_by TEXT DEFAULT ''")
        if "accepted_by_id" not in order_columns:
            conn.execute("ALTER TABLE orders ADD COLUMN accepted_by_id TEXT DEFAULT ''")
        if "accepted_by_name" not in order_columns:
            conn.execute("ALTER TABLE orders ADD COLUMN accepted_by_name TEXT DEFAULT ''")
        if "accepted_at" not in order_columns:
            conn.execute("ALTER TABLE orders ADD COLUMN accepted_at TIMESTAMP")
        if "status_updated_at" not in order_columns:
            conn.execute("ALTER TABLE orders ADD COLUMN status_updated_at TIMESTAMP")
        if "tracking_token_hash" not in order_columns:
            conn.execute("ALTER TABLE orders ADD COLUMN tracking_token_hash TEXT DEFAULT ''")
        conn.execute(
            "UPDATE orders SET status_updated_at = COALESCE(status_updated_at, created_at, CURRENT_TIMESTAMP)"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS admins (
                telegram_id TEXT PRIMARY KEY,
                name TEXT DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bot_users (
                telegram_id TEXT PRIMARY KEY,
                first_name TEXT DEFAULT '',
                username TEXT DEFAULT '',
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                sort_order INTEGER DEFAULT 0,
                icon TEXT NOT NULL DEFAULT 'sparkles',
                icon_color TEXT NOT NULL DEFAULT '#8a4fc0',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        category_columns = {
            row[1]: row
            for row in conn.execute("PRAGMA table_info(categories)").fetchall()
        }
        category_icon_added = "icon" not in category_columns
        category_icon_color_added = "icon_color" not in category_columns
        if category_icon_color_added:
            conn.execute(
                "ALTER TABLE categories ADD COLUMN icon_color TEXT NOT NULL DEFAULT '#8a4fc0'"
            )
        if category_icon_added:
            conn.execute(
                "ALTER TABLE categories ADD COLUMN icon TEXT NOT NULL DEFAULT 'sparkles'"
            )
            for name, icon in CATEGORY_DEFAULT_ICONS.items():
                conn.execute(
                    "UPDATE categories SET icon = ? WHERE LOWER(name) = LOWER(?)",
                    (icon, name),
                )
        for sticker, icon in CATEGORY_STICKER_MIGRATION.items():
            conn.execute(
                "UPDATE categories SET icon = ? WHERE icon = ?",
                (icon, sticker),
            )
        if category_icon_added:
            for name, icon in conn.execute("SELECT name, icon FROM categories").fetchall():
                inferred_icon = category_icon_for_name(name)
                if icon == "sparkles" and inferred_icon != "sparkles":
                    conn.execute(
                        "UPDATE categories SET icon = ? WHERE name = ?",
                        (inferred_icon, name),
                    )
        if category_icon_color_added:
            for name, icon in conn.execute("SELECT name, icon FROM categories").fetchall():
                conn.execute(
                    "UPDATE categories SET icon_color = ? WHERE name = ?",
                    (CATEGORY_ICON_COLORS.get(icon, CATEGORY_ICON_COLORS["sparkles"]), name),
                )
        for index, name in enumerate(("Barchasi", "Toner", "Serum", "SPF", "Krem"), start=1):
            icon = CATEGORY_DEFAULT_ICONS[name]
            conn.execute(
                "INSERT OR IGNORE INTO categories (name, sort_order, icon, icon_color) VALUES (?, ?, ?, ?)",
                (name, index, icon, CATEGORY_ICON_COLORS[icon]),
            )
        conn.commit()


init_db()


def _find_file(candidates: list[Path]) -> Path | None:
    for path in candidates:
        if path.exists() and path.is_file():
            return path
    return None


def require_admin_access_token(access_token: str | None, request: Request | None = None) -> str:
    if not access_token and _local_admin_request.get():
        return TEMPORARY_ADMIN_ID

    if request is not None:
        init_data = request.headers.get("x-telegram-init-data") or request.headers.get("X-Telegram-Init-Data")
        if init_data:
            telegram_id = telegram_webapp_user_id(init_data, get_bot_token())
            if telegram_id:
                if telegram_id == str(SUPER_ADMIN_ID):
                    return telegram_id
                with sqlite3.connect(DB_PATH) as conn:
                    is_db_admin = conn.execute(
                        "SELECT 1 FROM admins WHERE telegram_id = ?",
                        (telegram_id,),
                    ).fetchone() is not None
                if is_db_admin:
                    return telegram_id

    if not ADMIN_ACCESS_TOKEN:
        raise HTTPException(
            status_code=403,
            detail="Admin huquqi yo‘q (ADMIN_ACCESS_TOKEN sozlanmagan va Telegram initData mos emas).",
        )
    if len(ADMIN_ACCESS_TOKEN) < 32:
        raise HTTPException(
            status_code=503,
            detail="ADMIN_ACCESS_TOKEN kamida 32 belgidan iborat bo‘lishi kerak.",
        )
    if not access_token or not hmac.compare_digest(
        access_token.strip().encode("utf-8"),
        ADMIN_ACCESS_TOKEN.encode("utf-8"),
    ):
        raise HTTPException(status_code=403, detail="403 Forbidden: Admin ruxsati berilmagan.")
    return TEMPORARY_ADMIN_ID


@app.get("/api/admin/me")
async def api_admin_me(
    x_admin_access_token: str | None = Header(default=None),
):
    require_admin_access_token(x_admin_access_token)

    return {
        "ok": True,
        "is_admin": True,
        "is_super_admin": True,
        "telegram_id": None,
        "name": "Vaqtinchalik admin",
        "auth_method": "local" if _local_admin_request.get() else "password",
    }


@app.get("/api/admin/check")
async def api_admin_check(
    x_telegram_init_data: str | None = Header(default=None),
) -> dict[str, Any]:
    telegram_id = telegram_webapp_user_id(
        x_telegram_init_data or "",
        get_bot_token(),
    )
    if not telegram_id:
        return {"user_id": None, "is_admin": _local_admin_request.get()}
    if telegram_id == str(SUPER_ADMIN_ID):
        return {"user_id": telegram_id, "is_admin": True}

    with sqlite3.connect(DB_PATH) as conn:
        is_admin = conn.execute(
            "SELECT 1 FROM admins WHERE telegram_id = ?",
            (telegram_id,),
        ).fetchone() is not None
    return {"user_id": telegram_id, "is_admin": is_admin}



@app.get("/api/admin/visibility")
async def api_admin_visibility(
    x_telegram_init_data: str | None = Header(default=None),
) -> dict[str, bool]:
    telegram_id = telegram_webapp_user_id(
        x_telegram_init_data or "",
        get_bot_token(),
    )
    if not telegram_id:
        return {"is_admin": _local_admin_request.get()}
    if telegram_id == str(SUPER_ADMIN_ID):
        return {"is_admin": True}

    with sqlite3.connect(DB_PATH) as conn:
        is_admin = conn.execute(
            "SELECT 1 FROM admins WHERE telegram_id = ?",
            (telegram_id,),
        ).fetchone() is not None
    return {"is_admin": is_admin}


@app.get("/api/admin/bot-users/count")
async def api_admin_bot_user_count(
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    with sqlite3.connect(DB_PATH) as conn:
        active_users = conn.execute(
            "SELECT COUNT(*) FROM bot_users WHERE is_active = 1"
        ).fetchone()[0]
    return {"ok": True, "active_users": active_users}


def get_accepting_admin_name(
    x_telegram_id: str | None,
    x_telegram_name: str | None = None,
) -> str:
    tg_id = (x_telegram_id or "").strip()
    telegram_name = str(x_telegram_name or "").strip()
    if tg_id == TEMPORARY_ADMIN_ID:
        return "Vaqtinchalik admin"
    if not tg_id:
        return telegram_name or "Noma'lum admin"
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT name FROM admins WHERE telegram_id = ?",
            (tg_id,),
        ).fetchone()
    name = str(row[0]).strip() if row and row[0] else ""
    if name:
        return name
    if tg_id == str(SUPER_ADMIN_ID):
        return telegram_name or SUPER_ADMIN_NAME
    return telegram_name or tg_id


@app.get("/static/style.css")
async def serve_css():
    path = _find_file(
        [
            BASE_DIR / "static" / "style.css",
            BASE_DIR / "webapp" / "style.css",
            BASE_DIR / "frontend" / "style.css",
        ]
    )
    if not path:
        return Response(
            content="/* style.css topilmadi */",
            media_type="text/css; charset=utf-8",
            status_code=404,
        )
    return FileResponse(path, media_type="text/css; charset=utf-8")

@app.get("/api/config")
async def api_config() -> dict[str, Any]:
    return {
        "ok": True,
        "admin_username": ADMIN_TELEGRAM_USERNAME,
        "bot_username": BOT_USERNAME,
        "payment_card_number": PAYMENT_CARD_NUMBER,
        "payment_card_holder": PAYMENT_CARD_HOLDER,
    }






@app.get("/")
async def serve_index():
    path = _find_file([BASE_DIR / "webapp" / "index.html", BASE_DIR / "index.html"])
    if not path:
        return {"ok": False, "detail": "index.html topilmadi"}
    return FileResponse(path, media_type="text/html; charset=utf-8")


@app.get("/admin")
async def serve_admin():
    path = _find_file([BASE_DIR / "webapp" / "admin.html", BASE_DIR / "admin.html"])
    if not path:
        return {"ok": False, "detail": "admin.html topilmadi"}
    return FileResponse(path, media_type="text/html; charset=utf-8")


@app.get("/favicon.ico")
async def favicon():
    return Response(status_code=204)


@app.get("/undefined")
async def undef():
    return Response(status_code=204)


@app.post("/api/admin/upload-image")
async def api_upload_image(
    file: UploadFile = File(...),
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    ext = Path(file.filename or "image.jpg").suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
        ext = ".jpg"

    content = await file.read()
    final_content = content
    final_ext = ext

    try:
        with Image.open(BytesIO(content)) as img:
            img = ImageOps.exif_transpose(img)
            if img.width > 1200 or img.height > 1200:
                img.thumbnail((1200, 1200))
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                img = img.convert("RGBA")
            else:
                img = img.convert("RGB")
            
            output = BytesIO()
            img.save(output, format="WEBP", quality=82, method=6)
            final_content = output.getvalue()
            final_ext = ".webp"
    except Exception:
        pass

    file_hash = hashlib.sha256(final_content).hexdigest()
    filename = f"{file_hash}{final_ext}"
    file_path = UPLOAD_DIR / filename

    if not file_path.exists():
        file_path.write_bytes(final_content)

    return {"ok": True, "url": f"/uploads/{filename}"}


@app.get("/api/products")
async def api_products(category: str = Query(default="Barchasi")) -> dict[str, Any]:
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        if category and category != "Barchasi":
            async with conn.execute(
                "SELECT * FROM products WHERE LOWER(category) = LOWER(?) ORDER BY id DESC",
                (category,),
            ) as cursor:
                rows = await cursor.fetchall()
        else:
            async with conn.execute("SELECT * FROM products ORDER BY id DESC") as cursor:
                rows = await cursor.fetchall()
        async with conn.execute(
            "SELECT * FROM products WHERE is_featured = 1 ORDER BY id DESC LIMIT ?",
            (MAX_FEATURED_PRODUCTS,),
        ) as cursor:
            featured_rows = await cursor.fetchall()

    def enrich_product(row: aiosqlite.Row) -> dict[str, Any]:
        item = dict(row)
        try:
            raw_image_urls = json.loads(item.get("image_urls") or "[]")
        except json.JSONDecodeError:
            logger.warning(
                "Invalid image_urls JSON for product %s; using image_url",
                item.get("id"),
            )
            raw_image_urls = []
        if not isinstance(raw_image_urls, list):
            logger.warning(
                "Invalid image_urls value for product %s; using image_url",
                item.get("id"),
            )
            raw_image_urls = []
        image_urls = list(
            dict.fromkeys(
                image.strip()
                for image in raw_image_urls
                if isinstance(image, str) and image.strip()
            )
        )
        primary_image = str(item.get("image_url") or "").strip()
        if not image_urls and primary_image:
            image_urls = [primary_image]
        item["image_urls"] = image_urls
        item["image_url"] = image_urls[0] if image_urls else ""
        item["stock"] = max(0, int(item.get("stock") or 0))
        item["stock_qty"] = item["stock"]
        item["price"] = max(0, int(item.get("price") or 0))
        item["in_stock"] = item["stock"] > 0
        return item

    products = [enrich_product(row) for row in rows]
    featured_products = [enrich_product(row) for row in featured_rows]
    return {
        "ok": True,
        "products": products,
        "featured_products": featured_products,
    }


@app.get("/api/admin/products/search")
async def api_search_admin_products(
    q: str = Query(min_length=1, max_length=120),
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    query = q.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Kamida 1 ta harf yoki belgi kiriting.")
    escaped_query = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT id, code, name, brand, volume, category, description,
                   image_url, image_urls, price, stock
            FROM products
            WHERE name LIKE ? ESCAPE char(92) COLLATE NOCASE
            ORDER BY CASE WHEN lower(name) = lower(?) THEN 0 ELSE 1 END, id DESC
            LIMIT 10
            """,
            (f"%{escaped_query}%", query),
        ).fetchall()

    products = []
    for row in rows:
        product = dict(row)
        try:
            image_urls = json.loads(product.get("image_urls") or "[]")
        except json.JSONDecodeError:
            image_urls = []
        if not isinstance(image_urls, list):
            image_urls = []
        product["image_urls"] = [
            image.strip()
            for image in image_urls
            if isinstance(image, str) and image.strip()
        ]
        if not product["image_urls"] and product.get("image_url"):
            product["image_urls"] = [product["image_url"]]
        product["stock"] = max(0, int(product.get("stock") or 0))
        product["stock_qty"] = product["stock"]
        product["price"] = max(0, int(product.get("price") or 0))
        products.append(product)
    return {"ok": True, "products": products}


@app.get("/api/admin/stock-logs")
async def api_stock_logs(
    limit: int = Query(default=100, ge=1, le=200),
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT * FROM (
                SELECT id, product_id, product_name, previous_stock, new_stock,
                       previous_price, new_price, reason, created_at,
                       'Ombor' AS type, 0 AS quantity, 0 AS unit_price,
                       0 AS total_price
                FROM stock_logs
                UNION ALL
                SELECT id, product_id, product_name, NULL AS previous_stock,
                       NULL AS new_stock, NULL AS previous_price,
                       NULL AS new_price, note AS reason, created_at,
                       sale_type AS type, quantity, unit_price, total_price
                FROM warehouse_history
            )
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return {"ok": True, "logs": [dict(row) for row in rows]}


@app.post("/api/warehouse/quick-sale")
async def api_warehouse_quick_sale(
    payload: dict[str, Any],
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    raw_items = payload.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise HTTPException(status_code=400, detail="Sotuv uchun kamida bitta tovar qo‘shing.")
    if len(raw_items) > 100:
        raise HTTPException(status_code=400, detail="Bir sotuvda ko‘pi bilan 100 ta tovar bo‘lishi mumkin.")

    items_by_product: dict[int, dict[str, int]] = {}
    for item in raw_items:
        if not isinstance(item, dict):
            raise HTTPException(status_code=400, detail="Sotuvdagi tovar ma’lumoti noto‘g‘ri.")
        try:
            raw_product_id = item.get("product_id")
            raw_quantity = item.get("qty")
            raw_price = item.get("price")
            if any(isinstance(value, bool) for value in (raw_product_id, raw_quantity, raw_price)):
                raise ValueError
            product_id = int(raw_product_id)
            quantity = int(raw_quantity)
            price = int(raw_price)
            if (
                float(raw_product_id) != product_id
                or float(raw_quantity) != quantity
                or float(raw_price) != price
                or product_id <= 0
                or quantity <= 0
                or price <= 0
            ):
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            raise HTTPException(
                status_code=400,
                detail="Tovar raqami, soni va narxi musbat butun son bo‘lishi kerak.",
            )

        existing = items_by_product.get(product_id)
        if existing and existing["price"] != price:
            raise HTTPException(status_code=400, detail="Bir tovar uchun narxlar mos kelmaydi.")
        if existing:
            existing["qty"] += quantity
        else:
            items_by_product[product_id] = {"qty": quantity, "price": price}

    note = str(payload.get("note") or "").strip()[:500]
    sale_items = []
    total_price = 0
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("BEGIN IMMEDIATE")
        for product_id, sale in items_by_product.items():
            product = conn.execute(
                "SELECT name, stock, price FROM products WHERE id = ?",
                (product_id,),
            ).fetchone()
            if not product:
                raise HTTPException(status_code=404, detail="Sotuvdagi mahsulot topilmadi.")

            product_name = str(product[0])
            stock = max(0, int(product[1] or 0))
            current_price = max(0, int(product[2] or 0))
            if sale["price"] != current_price:
                raise HTTPException(
                    status_code=409,
                    detail=f"“{product_name}” narxi o‘zgargan. Mahsulotni qayta tanlang.",
                )
            if stock < sale["qty"]:
                raise HTTPException(
                    status_code=409,
                    detail=f"“{product_name}” qoldig‘i yetarli emas. Omborda {stock} ta bor.",
                )

            new_stock = stock - sale["qty"]
            updated = conn.execute(
                """
                UPDATE products
                SET stock = ?, is_featured = CASE WHEN ? <= 0 THEN 0 ELSE is_featured END
                WHERE id = ? AND COALESCE(stock, 0) >= ?
                """,
                (new_stock, new_stock, product_id, sale["qty"]),
            )
            if updated.rowcount != 1:
                raise HTTPException(
                    status_code=409,
                    detail=f"“{product_name}” qoldig‘i yetarli emas. Qoldiqni yangilang.",
                )

            line_total = sale["qty"] * current_price
            conn.execute(
                """
                INSERT INTO warehouse_history (
                    product_id, product_name, sale_type, quantity,
                    unit_price, total_price, note
                )
                VALUES (?, ?, 'Tez sotuv', ?, ?, ?, ?)
                """,
                (
                    product_id,
                    product_name,
                    sale["qty"],
                    current_price,
                    line_total,
                    note,
                ),
            )
            sale_items.append(
                {
                    "product_id": product_id,
                    "id": product_id,
                    "product_name": product_name,
                    "name": product_name,
                    "qty": sale["qty"],
                    "price": current_price,
                    "total_price": line_total,
                    "stock": new_stock,
                }
            )
            total_price += line_total

        # Insert quick-sale order into orders table
        orders_items_json = json.dumps([
            {
                "id": si["product_id"],
                "product_id": si["product_id"],
                "name": si["product_name"],
                "qty": si["qty"],
                "price": si["price"],
                "total_price": si["total_price"]
            }
            for si in sale_items
        ], ensure_ascii=False)

        conn.execute(
            """
            INSERT INTO orders (
                user_name, phone, location, address, delivery_type,
                payment_type, items_json, total_price, status,
                handled_by, accepted_by_name, status_updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'completed', ?, ?, CURRENT_TIMESTAMP)
            """,
            (
                "Tez sotuv",
                "—",
                "Ombor",
                note,
                "warehouse_pickup",
                "Tez sotuv",
                orders_items_json,
                total_price,
                "Tez sotuv",
                "Tez sotuv",
            ),
        )

        conn.commit()

    return {"ok": True, "items": sale_items, "total_price": total_price}


@app.post("/api/admin/warehouse/intake")
async def api_warehouse_intake(
    payload: dict[str, Any],
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    name = str(payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Mahsulot nomi majburiy.")

    try:
        raw_stock = payload.get("stock")
        if isinstance(raw_stock, bool):
            raise ValueError
        stock_value = float(raw_stock)
        if not stock_value.is_integer() or stock_value < 0:
            raise ValueError
        incoming_stock = int(stock_value)
        raw_price = payload.get("price")
        if isinstance(raw_price, bool):
            raise ValueError
        price_value = float(raw_price)
        if not price_value.is_integer() or price_value <= 0:
            raise ValueError
        price = int(price_value)
    except (TypeError, ValueError, OverflowError):
        raise HTTPException(
            status_code=400,
            detail="Qoldiq butun va 0 dan kam bo‘lmasin, narx esa 0 dan katta bo‘lsin.",
        )

    raw_product_id = payload.get("product_id")
    product_id = None
    if raw_product_id is not None:
        try:
            if isinstance(raw_product_id, bool):
                raise ValueError
            product_id = int(raw_product_id)
            if float(raw_product_id) != product_id or product_id <= 0:
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            raise HTTPException(status_code=400, detail="Mahsulot raqami noto‘g‘ri.")

    note = str(payload.get("note") or "").strip()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing_product = None
        if product_id is not None:
            existing_product = conn.execute(
                "SELECT id, name, stock, price FROM products WHERE id = ?",
                (product_id,),
            ).fetchone()
            if not existing_product:
                raise HTTPException(status_code=404, detail="Mahsulot topilmadi.")
        else:
            existing_product = conn.execute(
                """
                SELECT id, name, stock, price FROM products
                WHERE LOWER(TRIM(name)) = LOWER(?) ORDER BY id DESC LIMIT 1
                """,
                (name,),
            ).fetchone()
            if existing_product:
                raise HTTPException(
                    status_code=409,
                    detail="Bu mahsulot mavjud. Omborga kirim qilish uchun dropdown ro‘yxatidan tanlang.",
                )

        if existing_product:
            product_id = int(existing_product[0])
            product_name = str(existing_product[1])
            previous_stock = max(0, int(existing_product[2] or 0))
            previous_price = max(0, int(existing_product[3] or 0))
            new_stock = previous_stock + incoming_stock
            new_price = price
            conn.execute(
                "UPDATE products SET stock = ?, price = ? WHERE id = ?",
                (new_stock, new_price, product_id),
            )
            reason = note or (
                "Tezkor kirim" if incoming_stock else "Mahsulot narxi yangilandi"
            )
            created = False
        else:
            cursor = conn.execute(
                "INSERT INTO products (name, stock, price) VALUES (?, ?, ?)",
                (name, incoming_stock, price),
            )
            product_id = int(cursor.lastrowid)
            product_name = name
            previous_stock = 0
            previous_price = 0
            new_stock = incoming_stock
            new_price = price
            reason = note or "Yangi tovar qo‘shildi"
            created = True

        conn.execute(
            """
            INSERT INTO stock_logs (
                product_id, product_name, previous_stock, new_stock,
                previous_price, new_price, reason
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                product_id,
                product_name,
                previous_stock,
                new_stock,
                previous_price,
                new_price,
                reason,
            ),
        )
        conn.commit()

    return {
        "ok": True,
        "product_id": product_id,
        "name": product_name,
        "stock": new_stock,
        "price": new_price,
        "created": created,
        "reason": reason,
    }


@app.put("/api/admin/warehouse/products/{product_id}")
async def api_update_warehouse_product(
    product_id: int,
    payload: dict[str, Any],
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    name = str(payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Mahsulot nomi majburiy.")
    try:
        raw_stock = payload.get("stock")
        if isinstance(raw_stock, bool):
            raise ValueError
        stock_value = float(raw_stock)
        if not stock_value.is_integer() or stock_value < 0:
            raise ValueError
        stock = int(stock_value)
        raw_price = payload.get("price")
        if isinstance(raw_price, bool):
            raise ValueError
        price_value = float(raw_price)
        if not price_value.is_integer() or price_value <= 0:
            raise ValueError
        price = int(price_value)
    except (TypeError, ValueError, OverflowError):
        raise HTTPException(
            status_code=400,
            detail="Qoldiq butun va 0 dan kam bo‘lmasin, narx esa 0 dan katta bo‘lsin.",
        )

    note = str(payload.get("note") or "").strip()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("BEGIN IMMEDIATE")
        product = conn.execute(
            "SELECT name, stock, price FROM products WHERE id = ?",
            (product_id,),
        ).fetchone()
        if not product:
            raise HTTPException(status_code=404, detail="Mahsulot topilmadi.")
        previous_name = str(product[0])
        previous_stock = max(0, int(product[1] or 0))
        previous_price = max(0, int(product[2] or 0))
        conn.execute(
            "UPDATE products SET name = ?, stock = ?, price = ? WHERE id = ?",
            (name, stock, price, product_id),
        )
        if previous_stock != stock or previous_price != price:
            reason = note or (
                "Qoldiq tahrirlandi"
                if previous_stock != stock
                else "Mahsulot narxi tahrirlandi"
            )
            conn.execute(
                """
                INSERT INTO stock_logs (
                    product_id, product_name, previous_stock, new_stock,
                    previous_price, new_price, reason
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    product_id,
                    name,
                    previous_stock,
                    stock,
                    previous_price,
                    price,
                    reason,
                ),
            )
        else:
            reason = note
        conn.commit()

    return {
        "ok": True,
        "product_id": product_id,
        "name": name,
        "stock": stock,
        "price": price,
        "previous_name": previous_name,
        "reason": reason,
    }


async def send_product_announcement(product: dict[str, Any]) -> dict[str, Any]:
    if int(product.get("stock") or 0) <= 0:
        return {
            "ok": True,
            "skipped": True,
            "sent": 0,
            "total": 0,
            "failed": 0,
            "error": "Omborda mahsulot qolmagani uchun e’lon yuborilmadi.",
        }
    bot_token = get_bot_token()
    if not bot_token:
        return {
            "ok": False,
            "sent": 0,
            "total": 0,
            "failed": 0,
            "error": "BOT_TOKEN serverda sozlanmagan.",
        }

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        recipients = conn.execute(
            "SELECT telegram_id FROM bot_users WHERE is_active = 1 ORDER BY telegram_id"
        ).fetchall()

    if not recipients:
        return {
            "ok": False,
            "sent": 0,
            "total": 0,
            "failed": 0,
            "error": "Faol oluvchi topilmadi. Foydalanuvchilar botda /start qilishi kerak.",
        }

    message_lines = [
        "🌸 <b>Yangi mahsulot!</b>",
        "",
        f"<b>{html_escape(str(product['name'])[:200])}</b>",
    ]
    brand = str(product["brand"] or "").strip()
    volume = str(product["volume"] or "").strip()
    category = str(product["category"] or "").strip()
    description = str(product["description"] or "").strip()
    if brand:
        message_lines.append(f"Brend: {html_escape(brand[:100])}")
    if volume:
        message_lines.append(f"Hajmi: {html_escape(volume[:80])}")
    if category:
        message_lines.append(f"Kategoriya: {html_escape(category[:80])}")
    message_lines.append(
        f"Narxi: <b>{int(product['price'] or 0):,}</b> so‘m".replace(",", " ")
    )
    if description:
        message_lines.extend(["", html_escape(description[:1000])])
    message_text = "\n".join(message_lines)
    sent = 0
    failed = 0
    inactive_ids: list[str] = []
    delivery_error = ""
    telegram_url = f"https://api.telegram.org/bot{bot_token}/sendMessage"

    async with httpx.AsyncClient(timeout=20.0) as client:
        for index, recipient in enumerate(recipients):
            chat_id = str(recipient["telegram_id"])
            if index:
                await asyncio.sleep(0.05)
            try:
                response = await client.post(
                    telegram_url,
                    json={"chat_id": chat_id, "text": message_text, "parse_mode": "HTML"},
                )
            except httpx.HTTPError as exc:
                failed += 1
                logger.warning(
                    "Product notification failed for a bot user (%s).",
                    type(exc).__name__,
                )
                delivery_error = "Telegram serveriga ulanishda xato yuz berdi."
                continue

            try:
                result = response.json()
            except ValueError:
                failed += 1
                delivery_error = "Telegram serveridan noto‘g‘ri javob olindi."
                continue

            if response.status_code == 401:
                failed += len(recipients) - sent - failed
                delivery_error = "Telegram bot tokeni yaroqsiz."
                break
            if not isinstance(result, dict):
                failed += 1
                delivery_error = "Telegram serveridan noto‘g‘ri javob olindi."
                continue
            if response.is_success and result.get("ok"):
                sent += 1
                continue

            failed += 1
            delivery_error = "Ayrim foydalanuvchilarga xabar yuborilmadi."
            error_code = result.get("error_code", response.status_code)
            error_description = str(result.get("description", "")).casefold()
            if (
                error_code == 403
                or "bot was blocked" in error_description
                or "chat not found" in error_description
                or "user is deactivated" in error_description
            ):
                inactive_ids.append(chat_id)

    if inactive_ids:
        with sqlite3.connect(DB_PATH) as conn:
            conn.executemany(
                "UPDATE bot_users SET is_active = 0 WHERE telegram_id = ?",
                [(telegram_id,) for telegram_id in inactive_ids],
            )
            conn.commit()

    return {
        "ok": failed == 0,
        "total": len(recipients),
        "sent": sent,
        "failed": failed,
        "inactive": len(inactive_ids),
        "error": delivery_error,
    }


@app.post("/api/admin/products/{product_id}/notify")
async def api_notify_product_to_bot_users(
    product_id: int,
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        product = conn.execute(
            """
            SELECT name, brand, volume, category, description, price, stock
            FROM products WHERE id = ?
            """,
            (product_id,),
        ).fetchone()

    if not product:
        raise HTTPException(status_code=404, detail="Mahsulot topilmadi.")
    return await send_product_announcement(dict(product))


@app.post("/api/admin/products")
async def api_add_product(
    payload: dict[str, Any],
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    name = str(payload.get("name", "")).strip()
    if not name:
        raise HTTPException(status_code=400, detail="Mahsulot nomi majburiy.")
    code = str(payload.get("code", "")).strip() or name.lower().replace(" ", "-")
    brand = str(payload.get("brand", "")).strip()
    volume = str(payload.get("volume", "")).strip()
    category = str(payload.get("category", "Barchasi")).strip()
    description = str(payload.get("description", "")).strip()
    image_url = str(payload.get("image_url", "")).strip()
    raw_image_urls = payload.get("image_urls")
    if raw_image_urls is None:
        image_urls = [image_url] if image_url else []
    elif not isinstance(raw_image_urls, list):
        raise HTTPException(status_code=400, detail="Mahsulot rasmlari noto‘g‘ri.")
    else:
        image_urls = []
        for raw_image_url in raw_image_urls:
            if not isinstance(raw_image_url, str):
                raise HTTPException(status_code=400, detail="Mahsulot rasmlari noto‘g‘ri.")
            image_url_value = raw_image_url.strip()
            if image_url_value and image_url_value not in image_urls:
                image_urls.append(image_url_value)
    image_url = image_urls[0] if image_urls else ""
    image_urls_json = json.dumps(image_urls, ensure_ascii=False)
    price = int(float(payload.get("price", 0) or 0))
    stock = int(float(payload.get("stock", payload.get("stock_qty", 0)) or 0))
    raw_product_id = payload.get("product_id")
    requested_product_id = None
    if raw_product_id is not None:
        try:
            if isinstance(raw_product_id, bool):
                raise ValueError
            requested_product_id = int(raw_product_id)
            if float(raw_product_id) != requested_product_id or requested_product_id <= 0:
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            raise HTTPException(status_code=400, detail="Mahsulot raqami noto‘g‘ri.")

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("BEGIN IMMEDIATE")
        if requested_product_id is not None:
            existing_product = conn.execute(
                "SELECT id, stock, price FROM products WHERE id = ?", (requested_product_id,)
            ).fetchone()
            if not existing_product:
                raise HTTPException(status_code=404, detail="Mahsulot topilmadi.")
            is_new_product = False
            product_id = requested_product_id
            previous_stock = max(0, int(existing_product[1] or 0))
            previous_price = max(0, int(existing_product[2] or 0))
            conn.execute(
                """
                UPDATE products SET
                    name = ?, brand = ?, volume = ?, category = ?, description = ?,
                    image_url = ?, image_urls = ?, price = ?, stock = ?,
                    is_featured = CASE WHEN ? <= 0 THEN 0 ELSE is_featured END
                WHERE id = ?
                """,
                (
                    name,
                    brand,
                    volume,
                    category,
                    description,
                    image_url,
                    image_urls_json,
                    price,
                    stock,
                    stock,
                    product_id,
                ),
            )
        else:
            existing_product = conn.execute(
                "SELECT id, stock, price FROM products WHERE code = ?", (code,)
            ).fetchone()
            is_new_product = existing_product is None
            previous_stock = max(0, int(existing_product[1] or 0)) if existing_product else 0
            previous_price = max(0, int(existing_product[2] or 0)) if existing_product else 0
            is_featured = is_new_product and stock > 0
            if is_featured:
                conn.execute(
                    "UPDATE products SET is_featured = 0 WHERE is_featured = 1 AND COALESCE(stock, 0) <= 0"
                )
                featured_ids = conn.execute(
                    "SELECT id FROM products WHERE is_featured = 1 ORDER BY id ASC"
                ).fetchall()
                excess_removals = max(0, len(featured_ids) - MAX_FEATURED_PRODUCTS + 1)
                featured_ids_to_remove = featured_ids[:excess_removals]
                conn.executemany(
                    "UPDATE products SET is_featured = 0 WHERE id = ?",
                    [(row[0],) for row in featured_ids_to_remove],
                )
                if len(featured_ids) < MAX_FEATURED_PRODUCTS - 1:
                    available_slots = MAX_FEATURED_PRODUCTS - len(featured_ids) - 1
                    unfeatured_ids = conn.execute(
                        """
                        SELECT id FROM products
                        WHERE COALESCE(is_featured, 0) = 0 AND COALESCE(stock, 0) > 0
                        ORDER BY id DESC LIMIT ?
                        """,
                        (available_slots,),
                    ).fetchall()
                    conn.executemany(
                        "UPDATE products SET is_featured = 1 WHERE id = ?",
                        [(row[0],) for row in unfeatured_ids],
                    )
            conn.execute(
                """
                INSERT INTO products (code, name, brand, volume, category, description, image_url, image_urls, price, stock, is_featured)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(code) DO UPDATE SET
                    name = excluded.name,
                    brand = excluded.brand,
                    volume = excluded.volume,
                    category = excluded.category,
                    description = excluded.description,
                    image_url = excluded.image_url,
                    image_urls = excluded.image_urls,
                    price = excluded.price,
                    stock = excluded.stock,
                    is_featured = CASE
                        WHEN excluded.stock <= 0 THEN 0
                        ELSE products.is_featured
                    END
                """,
                (
                    code,
                    name,
                    brand,
                    volume,
                    category,
                    description,
                    image_url,
                    image_urls_json,
                    price,
                    stock,
                    int(is_featured),
                ),
            )
            product_id = conn.execute(
                "SELECT id FROM products WHERE code = ?", (code,)
            ).fetchone()[0]
        if previous_stock != stock or previous_price != price:
            conn.execute(
                """
                INSERT INTO stock_logs (
                    product_id, product_name, previous_stock, new_stock,
                    previous_price, new_price, reason
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    product_id,
                    name,
                    previous_stock,
                    stock,
                    previous_price,
                    price,
                    "Mahsulot ma’lumoti saqlandi",
                ),
            )
        conn.commit()

    return {
        "ok": True,
        "product_id": product_id,
        "created": is_new_product,
    }


@app.delete("/api/admin/products/{product_id}")
async def api_delete_product(
    product_id: int,
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        product = conn.execute(
            "SELECT image_url, image_urls FROM products WHERE id = ?",
            (product_id,),
        ).fetchone()

        images_to_check = set()
        if product:
            img_url = str(product["image_url"] or "").strip()
            if img_url.startswith("/uploads/"):
                images_to_check.add(img_url.removeprefix("/uploads/"))
            
            raw_urls = str(product["image_urls"] or "[]")
            try:
                parsed_urls = json.loads(raw_urls)
                if isinstance(parsed_urls, list):
                    for u in parsed_urls:
                        u_str = str(u or "").strip()
                        if u_str.startswith("/uploads/"):
                            images_to_check.add(u_str.removeprefix("/uploads/"))
            except Exception:
                pass

        conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
        conn.commit()

        for filename in images_to_check:
            if not filename:
                continue
            used_count = conn.execute(
                """
                SELECT COUNT(*) FROM products 
                WHERE image_url = ? OR image_urls LIKE ?
                """,
                (f"/uploads/{filename}", f'%"{filename}"%')
            ).fetchone()[0]

            if used_count == 0:
                target_file = UPLOAD_DIR / filename
                try:
                    target_file.unlink(missing_ok=True)
                except Exception:
                    pass

    return {"ok": True}


@app.post("/api/order")
async def api_create_order(order: dict[str, Any]) -> dict[str, Any]:
    bot_token = get_bot_token()
    telegram_user_id = telegram_webapp_user_id(
        str(order.get("init_data") or ""),
        bot_token,
    )
    if bot_token and not telegram_user_id and order.get("init_data"):
        logger.warning("[telegram] Mijozning Mini App ma’lumoti tasdiqlanmadi; status xabarlari yuborilmaydi.")

    user_name = str(order.get("user_name", "")).strip()
    phone = str(order.get("phone", "")).strip()
    if not user_name or not phone:
        raise HTTPException(status_code=400, detail="Ism va telefon majburiy.")
    delivery_type = str(order.get("delivery_type") or "taxi_client_paid").strip()
    delivery_labels = {
        "taxi_client_paid": "Taksi orqali (yo‘l haqi mijozdan)",
        "warehouse_pickup": "Ombordan olib ketish",
    }
    if delivery_type not in delivery_labels:
        raise HTTPException(status_code=400, detail="Yetkazib berish usuli noto‘g‘ri.")
    requested_items = order.get("items")
    if not isinstance(requested_items, list) or not requested_items:
        raise HTTPException(status_code=400, detail="Savatda kamida bitta mahsulot bo‘lishi kerak.")

    quantities: dict[int, int] = {}
    for item in requested_items:
        if not isinstance(item, dict):
            raise HTTPException(status_code=400, detail="Savat tarkibi noto‘g‘ri.")
        raw_product_id = item.get("id")
        raw_quantity = item.get("qty")
        try:
            if isinstance(raw_product_id, bool) or isinstance(raw_quantity, bool):
                raise ValueError
            product_id = int(raw_product_id)
            quantity = int(raw_quantity)
            if float(raw_product_id) != product_id or float(raw_quantity) != quantity:
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            raise HTTPException(status_code=400, detail="Mahsulot yoki miqdor noto‘g‘ri.")
        if product_id <= 0 or quantity <= 0:
            raise HTTPException(status_code=400, detail="Mahsulot miqdori kamida 1 bo‘lishi kerak.")
        quantities[product_id] = quantities.get(product_id, 0) + quantity

    placeholders = ",".join("?" for _ in quantities)
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        async with conn.execute(
            f"SELECT id, code, name, price, stock FROM products WHERE id IN ({placeholders})",
            tuple(quantities),
        ) as cursor:
            rows = await cursor.fetchall()
    products_by_id = {int(row["id"]): dict(row) for row in rows}
    missing_ids = set(quantities) - products_by_id.keys()
    if missing_ids:
        raise HTTPException(status_code=404, detail="Savatdagi mahsulot topilmadi.")

    items: list[dict[str, Any]] = []
    total_price = 0
    for product_id, quantity in quantities.items():
        product = products_by_id[product_id]
        code = str(product.get("code") or "").strip()
        name = str(product["name"]).strip()
        available = max(0, int(product.get("stock") or 0))
        if quantity > available:
            raise HTTPException(
                status_code=409,
                detail=f"{name} uchun faqat {available} dona mavjud.",
            )
        unit_price = int(product.get("price") or 0)
        if unit_price < 0:
            raise HTTPException(
                status_code=409,
                detail=f"{name} mahsulotining narxi noto‘g‘ri.",
            )
        total_price += unit_price * quantity
        items.append({
            "id": product_id,
            "code": code,
            "name": name,
            "price": unit_price,
            "qty": quantity,
        })

    tracking_token = secrets.token_urlsafe(32)
    tracking_token_hash = hashlib.sha256(tracking_token.encode()).hexdigest()
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            """
            INSERT INTO orders (
                user_id, user_name, phone, location, address, delivery_type, payment_type,
                items_json, total_price, status, status_updated_at, tracking_token_hash
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'new', CURRENT_TIMESTAMP, ?)
            """,
            (
                telegram_user_id,
                user_name,
                phone,
                str(order.get("location", "")),
                str(order.get("address", "")),
                delivery_type,
                str(order.get("payment_type", "")),
                json.dumps(items, ensure_ascii=False),
                total_price,
                tracking_token_hash,
            ),
        )
        conn.commit()
        order_id = cur.lastrowid

    if bot_token:
        recipients: set[str] = {str(SUPER_ADMIN_ID)}
        with sqlite3.connect(DB_PATH) as conn:
            for (telegram_id,) in conn.execute("SELECT telegram_id FROM admins").fetchall():
                recipients.add(str(telegram_id))
        if ORDER_GROUP_ID:
            recipients.add(ORDER_GROUP_ID)

        text = (
            "🆕 <b>Yangi buyurtma</b>\n"
            f"Buyurtma: <b>#{order_id}</b>\n"
            f"Mijoz: {html_escape(user_name)}\n"
            f"Telefon: {html_escape(phone)}\n"
            f"Yetkazib berish: {html_escape(delivery_labels[delivery_type])}\n"
            f"Manzil: {html_escape(str(order.get('address') or order.get('location') or '-').strip())}"
        )
        payload = {
            "text": text,
            "parse_mode": "HTML",
            "reply_markup": {
                "inline_keyboard": [[{
                    "text": "✅ Buyurtmani qabul qilish",
                    "callback_data": f"accept_order:{order_id}",
                }]]
            },
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            for chat_id in recipients:
                try:
                    res = await client.post(
                        f"https://api.telegram.org/bot{bot_token}/sendMessage",
                        json={"chat_id": chat_id, **payload},
                    )
                    res.raise_for_status()
                except httpx.HTTPError as exc:
                    error_status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else type(exc).__name__
                    logger.warning(
                        "[telegram] Yangi buyurtma #%s admin xabari yuborilmadi (%s).",
                        order_id,
                        error_status,
                    )
    else:
        logger.warning("[telegram] BOT_TOKEN bo‘sh; yangi buyurtma adminlarga yuborilmadi.")

    if bot_token and telegram_user_id:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.post(
                    f"https://api.telegram.org/bot{bot_token}/sendMessage",
                    json={
                        "chat_id": telegram_user_id,
                        "text": f"📦 <b>Buyurtma #{order_id}</b>\nBuyurtmangiz #{order_id} qabul qilish uchun yuborildi. Admin tasdiqlashini kuting.",
                        "parse_mode": "HTML",
                    },
                )
        except Exception as exc:
            logger.warning("[telegram] Yangi buyurtma #%s mijozga bildirishnoma yuborilmadi (%s).", order_id, type(exc).__name__)

    return {
        "ok": True,
        "order_id": order_id,
        "total_price": total_price,
        "tracking_token": tracking_token,
    }


@app.get("/api/orders/{order_id}/status")
async def api_order_status(
    order_id: int,
    x_order_tracking_token: str | None = Header(default=None),
) -> dict[str, Any]:
    if not x_order_tracking_token:
        raise HTTPException(status_code=404, detail="Buyurtma topilmadi.")
    token_hash = hashlib.sha256(x_order_tracking_token.encode()).hexdigest()
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            """
            SELECT id, status, created_at, status_updated_at, tracking_token_hash,
                   total_price, delivery_type, items_json
            FROM orders WHERE id = ?
            """,
            (order_id,),
        ).fetchone()
    if (
        not row
        or not row["tracking_token_hash"]
        or not hmac.compare_digest(str(row["tracking_token_hash"]), token_hash)
    ):
        raise HTTPException(status_code=404, detail="Buyurtma topilmadi.")
    try:
        items = json.loads(row["items_json"] or "[]")
    except (TypeError, ValueError):
        items = []
    if not isinstance(items, list):
        items = []
    return {
        "ok": True,
        "order_id": row["id"],
        "status": row["status"],
        "created_at": row["created_at"],
        "status_updated_at": row["status_updated_at"],
        "total_price": row["total_price"],
        "delivery_type": row["delivery_type"],
        "items": items,
    }


@app.get("/api/admin/orders")
async def api_list_orders(
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
    orders = []
    for r in rows:
        d = dict(r)
        try:
            d["items"] = json.loads(d.pop("items_json") or "[]")
        except Exception:
            d["items"] = []
        orders.append(d)
    return {"ok": True, "orders": orders}


@app.post("/api/admin/orders/{order_id}/accept")
async def api_accept_order(
    order_id: int,
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    accepting_admin_id = require_admin_access_token(x_admin_access_token)
    accepting_admin_name = get_accepting_admin_name(accepting_admin_id)
    newly_accepted = False
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi.")
        customer_telegram_id = str(row["user_id"] or "").strip()
        try:
            items = json.loads(row["items_json"] or "[]")
        except Exception:
            items = []

        claim = conn.execute(
            """
            UPDATE orders
            SET status = 'accepted',
                handled_by = ?,
                accepted_by_id = ?,
                accepted_by_name = ?,
                accepted_at = CURRENT_TIMESTAMP,
                status_updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND lower(trim(status)) IN ('new', 'yangi')
            """,
            (
                accepting_admin_name,
                accepting_admin_id,
                accepting_admin_name,
                order_id,
            ),
        )
        newly_accepted = claim.rowcount == 1
        if newly_accepted:
            for it in items:
                qty = int(float(it.get("qty", 0) or 0))
                pid = it.get("id") or it.get("product_id")
                if pid and qty > 0:
                    p_row = conn.execute("SELECT name, price FROM products WHERE id = ?", (pid,)).fetchone()
                    product_name = str(p_row["name"]) if p_row else str(it.get("name") or "")
                    narx = int(p_row["price"]) if p_row and p_row["price"] is not None else int(float(it.get("price", 0) or 0))

                    conn.execute(
                        "UPDATE products SET stock = MAX(0, stock - ?) WHERE id = ?",
                        (qty, pid),
                    )
                    conn.execute(
                        """
                        INSERT INTO warehouse_history (
                            product_id, product_name, sale_type, quantity,
                            unit_price, total_price, note
                        )
                        VALUES (?, ?, 'Buyurtma', ?, ?, ?, ?)
                        """,
                        (
                            pid,
                            product_name,
                            qty,
                            narx,
                            qty * narx,
                            f"Buyurtma #{order_id} ({accepting_admin_name})",
                        ),
                    )
            conn.commit()

    if newly_accepted:
        await notify_customer_order_status(order_id, customer_telegram_id, "accepted")

    return {"ok": True}


@app.post("/api/admin/orders/{order_id}/status")
async def api_update_order_status(
    order_id: int,
    payload: dict[str, Any],
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    next_status = str(payload.get("status", "")).strip().lower()
    previous_statuses = {
        "preparing": "accepted",
        "shipped": "preparing",
        "completed": "shipped",
    }
    if next_status not in previous_statuses:
        raise HTTPException(status_code=400, detail="Buyurtma holati noto‘g‘ri.")

    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT status, user_id FROM orders WHERE id = ?", (order_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi.")
        current_status = str(row[0] or "").strip().lower()
        customer_telegram_id = str(row[1] or "").strip()
        if current_status != previous_statuses[next_status]:
            raise HTTPException(
                status_code=409,
                detail="Buyurtma holati o‘zgargan. Ro‘yxatni yangilang.",
            )
        conn.execute(
            "UPDATE orders SET status = ?, status_updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (next_status, order_id),
        )
        conn.commit()
    await notify_customer_order_status(order_id, customer_telegram_id, next_status)
    return {"ok": True, "status": next_status}


@app.delete("/api/admin/orders/{order_id}")
async def api_delete_order(
    order_id: int,
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT status FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi.")
        if str(row[0] or "").strip().casefold() not in {"new", "yangi"}:
            raise HTTPException(status_code=409, detail="Qabul qilingan buyurtmani o‘chirib bo‘lmaydi.")
        conn.execute("DELETE FROM orders WHERE id = ?", (order_id,))
        conn.commit()
    return {"ok": True}


@app.get("/api/admin/admins")
async def api_list_admins(
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT telegram_id, name FROM admins ORDER BY telegram_id").fetchall()
    return {"ok": True, "admins": [dict(r) for r in rows]}


@app.get("/api/categories")
async def api_list_categories() -> dict[str, Any]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, name, icon, icon_color FROM categories ORDER BY sort_order, name"
        ).fetchall()
    return {"ok": True, "categories": [dict(r) for r in rows]}


@app.get("/api/admin/categories")
async def api_admin_list_categories(
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, name, sort_order, icon, icon_color FROM categories ORDER BY sort_order, name"
        ).fetchall()
    return {"ok": True, "categories": [dict(r) for r in rows]}


@app.post("/api/admin/categories")
async def api_add_category(
    payload: dict[str, Any],
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    name = str(payload.get("name", "")).strip()
    if not name:
        raise HTTPException(status_code=400, detail="Kategoriya nomi majburiy.")
    if len(name) > 80:
        raise HTTPException(status_code=400, detail="Kategoriya nomi 80 belgidan oshmasligi kerak.")
    if name.lower() == "barchasi":
        raise HTTPException(status_code=400, detail="Barchasi kategoriya sifatida qo‘shiladi.")
    icon = str(payload.get("icon") or category_icon_for_name(name)).strip()
    if icon not in CATEGORY_ICON_COLORS:
        raise HTTPException(status_code=400, detail="Noto‘g‘ri kategoriya ikonasi.")
    icon_color = CATEGORY_ICON_COLORS[icon]

    with sqlite3.connect(DB_PATH) as conn:
        exists = conn.execute(
            "SELECT 1 FROM categories WHERE LOWER(name) = LOWER(?)",
            (name,),
        ).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="Bunday kategoriya mavjud.")
        sort_row = conn.execute(
            "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM categories"
        ).fetchone()
        conn.execute(
            "INSERT INTO categories (name, sort_order, icon, icon_color) VALUES (?, ?, ?, ?)",
            (name, sort_row[0], icon, icon_color),
        )
        conn.commit()
    return {"ok": True, "icon": icon, "icon_color": icon_color}


@app.delete("/api/admin/categories/{category_id}")
async def api_delete_category(
    category_id: int,
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT name FROM categories WHERE id = ?",
            (category_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Kategoriya topilmadi.")
        if str(row[0]).lower() == "barchasi":
            raise HTTPException(status_code=409, detail="Barchasi kategoriyasini o‘chirib bo‘lmaydi.")
        used = conn.execute(
            "SELECT COUNT(*) FROM products WHERE LOWER(category) = LOWER(?)",
            (row[0],),
        ).fetchone()[0]
        if used:
            raise HTTPException(
                status_code=409,
                detail="Bu kategoriya mahsulotlarda ishlatilgan; avval o‘zgartiring.",
            )
        conn.execute("DELETE FROM categories WHERE id = ?", (category_id,))
        conn.commit()
    return {"ok": True}


@app.post("/api/admin/admins")
async def api_add_admin(
    payload: dict[str, Any],
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    tg_id = str(payload.get("telegram_id", "")).strip()
    if not tg_id:
        raise HTTPException(status_code=400, detail="Telegram ID majburiy.")
    name = str(payload.get("name", "")).strip()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO admins (telegram_id, name) VALUES (?, ?) ON CONFLICT(telegram_id) DO UPDATE SET name = excluded.name",
            (tg_id, name),
        )
        conn.commit()
    return {"ok": True}


@app.delete("/api/admin/admins/{telegram_id}")
async def api_delete_admin(
    telegram_id: str,
    x_admin_access_token: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_access_token(x_admin_access_token)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM admins WHERE telegram_id = ?", (telegram_id,))
        conn.commit()
    return {"ok": True}


app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

for mount_name in ("webapp", "static", "frontend"):
    folder = BASE_DIR / mount_name
    if folder.exists() and folder.is_dir():
        app.mount(f"/{mount_name}", StaticFiles(directory=folder), name=mount_name)
