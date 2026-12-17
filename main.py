import json
import os
import shutil
import urllib.request
import uuid
from contextlib import asynccontextmanager
from typing import List, Optional

import aiosqlite
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from config import BOT_TOKEN, ADMIN_ID, DB_NAME
from database import (
    init_db,
    get_products,
    set_product_stock,
    adjust_stock,
    create_order,
    get_admins,
    add_admin,
    delete_admin,
    get_orders,
    get_order_by_id,
    update_order_status,
    update_order_items,
    get_admins_with_stats,
)

ADMIN_SECRET = "12345"
UPLOAD_DIR = "webapp/uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(title="Korea Cosmetic Mini App", lifespan=lifespan)

app.mount("/static", StaticFiles(directory="webapp"), name="static")


class OrderItem(BaseModel):
    id: int
    name: str
    price: int
    qty: int
    status: Optional[str] = "approved"
    alt_id: Optional[int] = None
    alt_name: Optional[str] = None
    alt_price: Optional[int] = None


class OrderRequest(BaseModel):
    user_id: Optional[int] = None
    user_name: Optional[str] = "Mehmon"
    phone: str
    location: str
    address: Optional[str] = ""
    payment_type: str
    items: List[OrderItem]
    total_price: int


class ProductDelete(BaseModel):
    secret: str
    product_id: int


class ProductStockUpdate(BaseModel):
    secret: str
    product_id: int
    stock_qty: int


class AdminCreate(BaseModel):
    secret: str
    name: str
    telegram_id: int


class AdminDelete(BaseModel):
    secret: str
    admin_id: int


class OrderStatusUpdate(BaseModel):
    secret: str
    order_id: int
    status: str
    handled_by: str


class OrderItemReview(BaseModel):
    secret: str
    order_id: int
    items: List[OrderItem]
    handled_by: str
    notify_customer: bool = True


class AdminCheckRequest(BaseModel):
    telegram_id: Optional[int] = None


def send_telegram_message(chat_id: int, text: str, reply_markup: Optional[dict] = None):
    if not BOT_TOKEN or BOT_TOKEN == "SIZNING_BOT_TOKENINGIZ":
        return
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=5)
    except Exception as e:
        print(f"Telegram xabar yuborishda xatolik ({chat_id}): {e}")


async def send_all_admins_notification(text: str):
    recipients = {int(ADMIN_ID)} if ADMIN_ID else set()
    extra_admins = await get_admins()
    for a in extra_admins:
        recipients.add(int(a["telegram_id"]))
    for chat_id in recipients:
        send_telegram_message(chat_id, text)


@app.get("/")
async def read_index():
    return FileResponse("webapp/index.html")


@app.get("/admin")
async def admin_page():
    return FileResponse("webapp/admin.html")


@app.post("/api/admin/check")
async def api_admin_check(req: AdminCheckRequest):
    if not req.telegram_id:
        return {"allowed": False}
    if int(req.telegram_id) == int(ADMIN_ID):
        return {"allowed": True, "role": "owner", "secret": ADMIN_SECRET}
    extra_admins = await get_admins()
    for a in extra_admins:
        if int(a["telegram_id"]) == int(req.telegram_id):
            return {"allowed": True, "role": "admin", "secret": ADMIN_SECRET}
    return {"allowed": False}


@app.get("/api/products")
async def api_products(category: Optional[str] = None):
    products = await get_products(category)
    return {"products": products}


@app.post("/api/order")
async def api_order(order: OrderRequest):
    if not order.items:
        raise HTTPException(status_code=400, detail="Savatcha bo'sh")

    items_list = []
    for item in order.items:
        d = item.model_dump()
        d["status"] = "approved"
        items_list.append(d)
        await adjust_stock(item.id, -item.qty)

    items_json = json.dumps(items_list, ensure_ascii=False)
    order_id = await create_order(
        user_id=order.user_id,
        user_name=order.user_name,
        phone=order.phone,
        location=order.location,
        address=order.address,
        payment_type=order.payment_type,
        items_json=items_json,
        total_price=order.total_price
    )

    items_text = "\n".join(
        [f"• {item.name} x{item.qty} = {item.price * item.qty:,} so'm".replace(",", " ") for item in order.items]
    )
    total_fmt = f"{order.total_price:,}".replace(",", " ")

    msg = (
        f"🛍 <b>Yangi buyurtma #{order_id}</b>\n\n"
        f"👤 <b>Mijoz:</b> {order.user_name}\n"
        f"📞 <b>Telefon:</b> {order.phone}\n"
        f"📍 <b>Hudud:</b> {order.location}\n"
        f"🏠 <b>Manzil:</b> {order.address or 'Ko‘rsatilmagan'}\n"
        f"💳 <b>To‘lov:</b> {order.payment_type}\n\n"
        f"<b>Mahsulotlar:</b>\n{items_text}\n\n"
        f"💰 <b>Jami:</b> {total_fmt} so‘m"
    )
    await send_all_admins_notification(msg)

    return {"status": "ok", "order_id": order_id}


@app.post("/api/admin/products")
async def add_product(
    secret: str = Form(...),
    name: str = Form(...),
    brand: str = Form(...),
    category: str = Form(...),
    skin_type: str = Form(...),
    volume: str = Form(...),
    price: int = Form(...),
    stock_qty: int = Form(10),
    description: str = Form(""),
    image: UploadFile = File(...)
):
    if secret != ADMIN_SECRET:
        raise HTTPException(status_code=403, detail="Parol noto'g'ri")

    ext = os.path.splitext(image.filename)[1] or ".jpg"
    filename = f"{uuid.uuid4().hex}{ext}"
    file_path = os.path.join(UPLOAD_DIR, filename)

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(image.file, buffer)

    image_url = f"/static/uploads/{filename}"
    in_stock = 1 if stock_qty > 0 else 0

    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT INTO products (name, brand, category, skin_type, volume, price, description, image_url, in_stock, stock_qty) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (name, brand, category, skin_type, volume, price, description, image_url, in_stock, stock_qty)
        )
        await db.commit()
    return {"status": "ok", "image_url": image_url}


@app.post("/api/admin/products/stock")
async def update_stock(item: ProductStockUpdate):
    if item.secret != ADMIN_SECRET:
        raise HTTPException(status_code=403, detail="Parol noto'g'ri")
    await set_product_stock(item.product_id, item.stock_qty)
    return {"status": "ok"}


@app.post("/api/admin/products/delete")
async def delete_product(item: ProductDelete):
    if item.secret != ADMIN_SECRET:
        raise HTTPException(status_code=403, detail="Parol noto'g'ri")
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("DELETE FROM products WHERE id = ?", (item.product_id,))
        await db.commit()
    return {"status": "ok"}


@app.get("/api/admin/orders")
async def api_get_orders():
    orders = await get_orders()
    return {"orders": orders}


@app.post("/api/admin/orders/status")
async def api_update_order_status(item: OrderStatusUpdate):
    if item.secret != ADMIN_SECRET:
        raise HTTPException(status_code=403, detail="Parol noto'g'ri")

    order = await get_order_by_id(item.order_id)
    prev_status = order.get("status") if order else None

    await update_order_status(item.order_id, item.status, item.handled_by)

    # Buyurtma bekor qilinganda tovarlar sonini omborga qaytarish
    if order and item.status == "Bekor qilindi" and prev_status != "Bekor qilindi":
        try:
            items = json.loads(order.get("items_json") or "[]")
            for it in items:
                if (it.get("status") or "approved") == "approved":
                    await adjust_stock(int(it["id"]), int(it["qty"]))
        except Exception:
            pass

    if order and order.get("user_id"):
        if item.status == "Qabul qilindi":
            send_telegram_message(int(order["user_id"]), f"✅ <b>Buyurtmangiz #{item.order_id} qabul qilindi!</b>\nTez orada yig‘ib yo‘lga chiqaramiz.")
        elif item.status == "Yo‘lga chiqdi":
            send_telegram_message(int(order["user_id"]), f"🚚 <b>Buyurtmangiz #{item.order_id} yo‘lga chiqdi!</b>\nKuryer tez orada siz bilan bog‘lanadi.")
        elif item.status == "Bekor qilindi":
            send_telegram_message(int(order["user_id"]), f"❌ <b>Buyurtmangiz #{item.order_id} bekor qilindi.</b>")
    return {"status": "ok"}


@app.post("/api/admin/orders/review")
async def api_review_order_items(req: OrderItemReview):
    if req.secret != ADMIN_SECRET:
        raise HTTPException(status_code=403, detail="Parol noto'g'ri")

    order = await get_order_by_id(req.order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Buyurtma topilmadi")

    new_total = 0
    lines = []
    items_dump = []

    for it in req.items:
        d = it.model_dump()
        st = d.get("status") or "approved"
        d["status"] = st
        items_dump.append(d)
        line_sum = f"{it.price * it.qty:,}".replace(",", " ")
        if st == "approved":
            new_total += it.price * it.qty
            lines.append(f"✅ {it.name} x{it.qty} ({line_sum} so‘m)")
        else:
            lines.append(f"❌ {it.name} x{it.qty} (hozir yo‘q)")
            if d.get("alt_name") and d.get("alt_price"):
                alt_sum = f"{int(d['alt_price']) * it.qty:,}".replace(",", " ")
                new_total += int(d["alt_price"]) * it.qty
                lines.append(f"   💡 O‘rniga taklif: <b>{d['alt_name']}</b> x{it.qty} ({alt_sum} so‘m)")

    new_status = "Mijoz tasdig‘ida" if req.notify_customer else order["status"]
    await update_order_items(
        req.order_id,
        json.dumps(items_dump, ensure_ascii=False),
        new_total,
        new_status,
        req.handled_by
    )

    if req.notify_customer and order.get("user_id"):
        total_fmt = f"{new_total:,}".replace(",", " ")
        text = (
            f"🔄 <b>Buyurtma #{req.order_id} bo‘yicha yangilanish</b>\n\n"
            + "\n".join(lines)
            + f"\n\n💰 <b>Yangi jami summa:</b> {total_fmt} so‘m\n\n"
            f"Yuqoridagi o‘zgarishlar (va taklif qilingan o‘xshash tovar) sizga ma’qulmi?"
        )
        keyboard = {
            "inline_keyboard": [[
                {"text": "✅ Tasdiqlayman", "callback_data": f"confirm_order:{req.order_id}"},
                {"text": "❌ Bekor qilaman", "callback_data": f"cancel_order:{req.order_id}"}
            ]]
        }
        send_telegram_message(int(order["user_id"]), text, reply_markup=keyboard)

    return {"status": "ok", "total_price": new_total, "order_status": new_status}


@app.get("/api/admin/admins")
async def api_get_admins():
    admins = await get_admins_with_stats()
    return {"admins": admins}


@app.post("/api/admin/admins")
async def api_add_admin(item: AdminCreate):
    if item.secret != ADMIN_SECRET:
        raise HTTPException(status_code=403, detail="Parol noto'g'ri")
    try:
        await add_admin(item.name, item.telegram_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Bu Telegram ID allaqachon qo‘shilgan")
    return {"status": "ok"}


@app.post("/api/admin/admins/delete")
async def api_delete_admin(item: AdminDelete):
    if item.secret != ADMIN_SECRET:
        raise HTTPException(status_code=403, detail="Parol noto'g'ri")
    await delete_admin(item.admin_id)
    return {"status": "ok"}
