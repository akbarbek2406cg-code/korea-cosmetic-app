from pathlib import Path
from typing import Any
import json
import os
import sqlite3
import uuid

from fastapi import FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
import httpx

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "shop.db"
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

try:
    from config import SHEETS_WEBHOOK_URL as _CONFIG_WEBHOOK_URL  # type: ignore
except Exception:
    _CONFIG_WEBHOOK_URL = ""

SHEETS_WEBHOOK_URL = (os.getenv("SHEETS_WEBHOOK_URL") or _CONFIG_WEBHOOK_URL or "").strip()

app = FastAPI(title="Korea Cosmetic Admin & Mini App API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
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
                stock_qty INTEGER DEFAULT 0
            )
            """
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
                payment_type TEXT DEFAULT '',
                items_json TEXT NOT NULL,
                total_price INTEGER DEFAULT 0,
                status TEXT DEFAULT 'new',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS admins (
                telegram_id TEXT PRIMARY KEY,
                name TEXT DEFAULT ''
            )
            """
        )
        conn.commit()


init_db()


def _find_file(candidates: list[Path]) -> Path | None:
    for path in candidates:
        if path.exists() and path.is_file():
            return path
    return None


def require_admin_if_configured(x_telegram_id: str | None) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        count = conn.execute("SELECT COUNT(*) FROM admins").fetchone()[0]
        if count == 0:
            return
        tg_id = (x_telegram_id or "").strip()
        if not tg_id:
            raise HTTPException(status_code=403, detail="Admin Telegram ID kiriting.")
        row = conn.execute("SELECT 1 FROM admins WHERE telegram_id = ?", (tg_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=403, detail="Siz admin ro'yxatida emassiz.")


async def fetch_sheets_inventory() -> list[dict[str, Any]]:
    if not SHEETS_WEBHOOK_URL:
        return []
    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            res = await client.get(SHEETS_WEBHOOK_URL)
            res.raise_for_status()
            payload = res.json()
    except Exception:
        return []

    raw_items = (
        payload.get("products", [])
        if isinstance(payload, dict)
        else (payload if isinstance(payload, list) else [])
    )
    items: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_items, start=1):
        if not isinstance(item, dict):
            continue
        code = str(item.get("code", f"ID-{idx}")).strip()
        name = str(item.get("name", "")).strip()
        try:
            price = int(float(item.get("price", 0)))
        except (TypeError, ValueError):
            price = 0
        try:
            stock_qty = int(float(item.get("stock_qty", item.get("qty", item.get("stock", 0)))))
        except (TypeError, ValueError):
            stock_qty = 0
        items.append({"code": code, "name": name, "price": price, "stock_qty": stock_qty})
    return items


# CSS va statik sahifalar (StaticFiles mount'lardan oldin)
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
        return Response(content="/* style.css topilmadi */", media_type="text/css; charset=utf-8", status_code=404)
    return FileResponse(path, media_type="text/css; charset=utf-8")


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


# API
@app.get("/api/sheets-inventory")
async def api_sheets_inventory() -> dict[str, Any]:
    return {"ok": True, "items": await fetch_sheets_inventory()}


@app.get("/api/sheets/lookup")
async def api_sheets_lookup(name: str = Query(default="")) -> dict[str, Any]:
    """Google Sheets dan mahsulot nomi (yoki kodi) bo'yicha qoldiq soni va narxini qidiradi."""
    target = name.strip().lower()
    if not SHEETS_WEBHOOK_URL or not target:
        return {"found": False}

    items = await fetch_sheets_inventory()
    if not items:
        return {"found": False}

    match = (
        next((i for i in items if i["name"].strip().lower() == target), None)
        or next((i for i in items if i["code"].strip().lower() == target), None)
        or next((i for i in items if target in i["name"].strip().lower()), None)
    )
    if not match:
        return {"found": False}

    return {
        "found": True,
        "code": match["code"],
        "name": match["name"],
        "stock_qty": max(0, int(match.get("stock_qty") or 0)),
        "price": max(0, int(match.get("price") or 0)),
    }


@app.post("/api/admin/upload-image")
async def api_upload_image(
    file: UploadFile = File(...),
    x_telegram_id: str | None = Header(default=None),
) -> dict[str, Any]:
    require_admin_if_configured(x_telegram_id)
    ext = Path(file.filename or "image.jpg").suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
        ext = ".jpg"

    filename = f"{uuid.uuid4().hex}{ext}"
    file_path = UPLOAD_DIR / filename
    content = await file.read()
    file_path.write_bytes(content)

    return {"ok": True, "url": f"/uploads/{filename}"}


@app.get("/api/products")
async def api_products(category: str = Query(default="Barchasi")) -> dict[str, Any]:
    sheets_items = await fetch_sheets_inventory()
    by_code = {i["code"].lower(): i for i in sheets_items if i["code"]}
    by_name = {i["name"].lower(): i for i in sheets_items if i["name"]}

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        if category and category != "Barchasi":
            rows = conn.execute(
                "SELECT * FROM products WHERE LOWER(category) = LOWER(?) ORDER BY id DESC",
                (category,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM products ORDER BY id DESC").fetchall()

    products: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        match = by_code.get(str(item.get("code", "")).lower()) or by_name.get(
            str(item.get("name", "")).lower()
        )
        if match:
            item["price"] = match["price"]
            item["stock_qty"] = match["stock_qty"]
        item["in_stock"] = int(item.get("stock_qty", 0)) > 0
        products.append(item)
    return {"ok": True, "products": products}


@app.post("/api/admin/products")
async def api_add_product(
    payload: dict[str, Any], x_telegram_id: str | None = Header(default=None)
) -> dict[str, Any]:
    require_admin_if_configured(x_telegram_id)
    name = str(payload.get("name", "")).strip()
    if not name:
        raise HTTPException(status_code=400, detail="Mahsulot nomi majburiy.")
    code = str(payload.get("code", "")).strip() or name.lower().replace(" ", "-")
    brand = str(payload.get("brand", "")).strip()
    volume = str(payload.get("volume", "")).strip()
    category = str(payload.get("category", "Barchasi")).strip()
    description = str(payload.get("description", "")).strip()
    image_url = str(payload.get("image_url", "")).strip()
    price = int(float(payload.get("price", 0) or 0))
    stock_qty = int(float(payload.get("stock_qty", 0) or 0))

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO products (code, name, brand, volume, category, description, image_url, price, stock_qty)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(code) DO UPDATE SET
                name = excluded.name,
                brand = excluded.brand,
                volume = excluded.volume,
                category = excluded.category,
                description = excluded.description,
                image_url = excluded.image_url,
                price = excluded.price,
                stock_qty = excluded.stock_qty
            """,
            (code, name, brand, volume, category, description, image_url, price, stock_qty),
        )
        conn.commit()
    return {"ok": True}


@app.delete("/api/admin/products/{product_id}")
async def api_delete_product(
    product_id: int, x_telegram_id: str | None = Header(default=None)
) -> dict[str, Any]:
    require_admin_if_configured(x_telegram_id)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
        conn.commit()
    return {"ok": True}


@app.post("/api/order")
async def api_create_order(order: dict[str, Any]) -> dict[str, Any]:
    user_name = str(order.get("user_name", "")).strip()
    phone = str(order.get("phone", "")).strip()
    if not user_name or not phone:
        raise HTTPException(status_code=400, detail="Ism va telefon majburiy.")
    items = order.get("items", [])
    total_price = int(float(order.get("total_price", 0) or 0))

    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            """
            INSERT INTO orders (user_id, user_name, phone, location, address, payment_type, items_json, total_price, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'new')
            """,
            (
                str(order.get("user_id") or ""),
                user_name,
                phone,
                str(order.get("location", "")),
                str(order.get("address", "")),
                str(order.get("payment_type", "")),
                json.dumps(items, ensure_ascii=False),
                total_price,
            ),
        )
        conn.commit()
        order_id = cur.lastrowid

    return {"ok": True, "order_id": order_id}


@app.get("/api/admin/orders")
async def api_list_orders(x_telegram_id: str | None = Header(default=None)) -> dict[str, Any]:
    require_admin_if_configured(x_telegram_id)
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
    order_id: int, x_telegram_id: str | None = Header(default=None)
) -> dict[str, Any]:
    require_admin_if_configured(x_telegram_id)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Buyurtma topilmadi.")
        try:
            items = json.loads(row["items_json"] or "[]")
        except Exception:
            items = []

        if row["status"] != "accepted":
            for it in items:
                qty = int(float(it.get("qty", 0) or 0))
                pid = it.get("id")
                if pid and qty > 0:
                    conn.execute(
                        "UPDATE products SET stock_qty = MAX(0, stock_qty - ?) WHERE id = ?",
                        (qty, pid),
                    )
            conn.execute("UPDATE orders SET status = 'accepted' WHERE id = ?", (order_id,))
            conn.commit()

    sheets_updated = False
    if SHEETS_WEBHOOK_URL and items:
        payload = {
            "action": "deduct_stock",
            "order_id": order_id,
            "items": [
                {
                    "code": str(it.get("code") or ""),
                    "name": str(it.get("name") or ""),
                    "qty": int(float(it.get("qty", 0) or 0)),
                }
                for it in items
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
                res = await client.post(SHEETS_WEBHOOK_URL, json=payload)
                res.raise_for_status()
                sheets_updated = True
        except Exception:
            sheets_updated = False

    return {"ok": True, "sheets_updated": sheets_updated}


@app.delete("/api/admin/orders/{order_id}")
async def api_delete_order(
    order_id: int, x_telegram_id: str | None = Header(default=None)
) -> dict[str, Any]:
    require_admin_if_configured(x_telegram_id)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM orders WHERE id = ?", (order_id,))
        conn.commit()
    return {"ok": True}


@app.get("/api/admin/admins")
async def api_list_admins(x_telegram_id: str | None = Header(default=None)) -> dict[str, Any]:
    require_admin_if_configured(x_telegram_id)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT telegram_id, name FROM admins ORDER BY telegram_id").fetchall()
    return {"ok": True, "admins": [dict(r) for r in rows]}


@app.post("/api/admin/admins")
async def api_add_admin(
    payload: dict[str, Any], x_telegram_id: str | None = Header(default=None)
) -> dict[str, Any]:
    require_admin_if_configured(x_telegram_id)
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
    telegram_id: str, x_telegram_id: str | None = Header(default=None)
) -> dict[str, Any]:
    require_admin_if_configured(x_telegram_id)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM admins WHERE telegram_id = ?", (telegram_id,))
        conn.commit()
    return {"ok": True}


app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

for mount_name in ("webapp", "static", "frontend"):
    folder = BASE_DIR / mount_name
    if folder.exists() and folder.is_dir():
        app.mount(f"/{mount_name}", StaticFiles(directory=folder), name=mount_name)
