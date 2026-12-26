import aiosqlite
import json
import sqlite3
from config import DB_NAME


async def init_db():
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                brand TEXT NOT NULL,
                category TEXT NOT NULL,
                skin_type TEXT NOT NULL,
                volume TEXT,
                price INTEGER NOT NULL,
                description TEXT,
                image_url TEXT,
                in_stock INTEGER DEFAULT 1,
                stock INTEGER DEFAULT 10
            )
        """)
        async with db.execute("PRAGMA table_info(products)") as cursor:
            product_columns = {row[1] for row in await cursor.fetchall()}
        if "stock" not in product_columns:
            if "stock_qty" in product_columns:
                try:
                    await db.execute("ALTER TABLE products RENAME COLUMN stock_qty TO stock")
                except sqlite3.OperationalError:
                    async with db.execute("PRAGMA table_info(products)") as cursor:
                        product_columns = {row[1] for row in await cursor.fetchall()}
                    if "stock" not in product_columns:
                        raise
            else:
                await db.execute("ALTER TABLE products ADD COLUMN stock INTEGER DEFAULT 10")
        await db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                user_name TEXT,
                phone TEXT NOT NULL,
                location TEXT NOT NULL,
                address TEXT,
                delivery_type TEXT NOT NULL DEFAULT 'taxi_client_paid',
                payment_type TEXT NOT NULL,
                items_json TEXT NOT NULL,
                total_price INTEGER NOT NULL,
                status TEXT DEFAULT 'Yangi',
                handled_by TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                status_updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                tracking_token_hash TEXT DEFAULT ''
            )
        """)
        async with db.execute("PRAGMA table_info(orders)") as cursor:
            order_columns = {row[1] for row in await cursor.fetchall()}
        if "delivery_type" not in order_columns:
            await db.execute(
                "ALTER TABLE orders ADD COLUMN delivery_type TEXT NOT NULL DEFAULT 'taxi_client_paid'"
            )
        await db.execute("""
            CREATE TABLE IF NOT EXISTS admins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                telegram_id INTEGER UNIQUE NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS bot_users (
                telegram_id TEXT PRIMARY KEY,
                first_name TEXT DEFAULT '',
                username TEXT DEFAULT '',
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        try:
            await db.execute("ALTER TABLE orders ADD COLUMN handled_by TEXT")
        except Exception:
            pass
        try:
            await db.execute("ALTER TABLE orders ADD COLUMN accepted_by_id TEXT DEFAULT ''")
        except Exception:
            pass
        try:
            await db.execute("ALTER TABLE orders ADD COLUMN accepted_by_name TEXT DEFAULT ''")
        except Exception:
            pass
        try:
            await db.execute("ALTER TABLE orders ADD COLUMN accepted_at TIMESTAMP")
        except Exception:
            pass
        try:
            await db.execute("ALTER TABLE orders ADD COLUMN status_updated_at TIMESTAMP")
        except Exception:
            pass
        try:
            await db.execute("ALTER TABLE orders ADD COLUMN tracking_token_hash TEXT DEFAULT ''")
        except Exception:
            pass
        await db.execute(
            "UPDATE orders SET status_updated_at = COALESCE(status_updated_at, created_at, CURRENT_TIMESTAMP)"
        )
        await db.commit()


async def register_bot_user(telegram_id: int, first_name: str, username: str):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            """
            INSERT INTO bot_users (telegram_id, first_name, username)
            VALUES (?, ?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET
                first_name = excluded.first_name,
                username = excluded.username,
                is_active = 1,
                last_seen_at = CURRENT_TIMESTAMP
            """,
            (str(telegram_id), first_name, username),
        )
        await db.commit()


async def deactivate_bot_user(telegram_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "UPDATE bot_users SET is_active = 0 WHERE telegram_id = ?",
            (str(telegram_id),),
        )
        await db.commit()


async def get_products(category=None):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        if category and category != "Barchasi":
            async with db.execute(
                "SELECT * FROM products WHERE category = ? ORDER BY (CASE WHEN stock > 0 THEN 0 ELSE 1 END), id DESC",
                (category,)
            ) as cursor:
                rows = await cursor.fetchall()
        else:
            async with db.execute(
                "SELECT * FROM products ORDER BY (CASE WHEN stock > 0 THEN 0 ELSE 1 END), id DESC"
            ) as cursor:
                rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def set_product_stock(product_id: int, qty: int):
    qty = max(0, int(qty))
    in_stock = 1 if qty > 0 else 0
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "UPDATE products SET stock = ?, in_stock = ? WHERE id = ?",
            (qty, in_stock, product_id)
        )
        await db.commit()


async def adjust_stock(product_id: int, delta: int):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT stock FROM products WHERE id = ?", (product_id,)) as cursor:
            row = await cursor.fetchone()
            if not row:
                return
            current = int(row["stock"] or 0)
        new_qty = max(0, current + int(delta))
        in_stock = 1 if new_qty > 0 else 0
        await db.execute(
            "UPDATE products SET stock = ?, in_stock = ? WHERE id = ?",
            (new_qty, in_stock, product_id)
        )
        await db.commit()


async def create_order(
    user_id,
    user_name,
    phone,
    location,
    address,
    payment_type,
    items_json,
    total_price,
    delivery_type="taxi_client_paid",
):
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("""
            INSERT INTO orders (
                user_id, user_name, phone, location, address, delivery_type,
                payment_type, items_json, total_price
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            user_id,
            user_name,
            phone,
            location,
            address,
            delivery_type,
            payment_type,
            items_json,
            total_price,
        ))
        await db.commit()
        return cursor.lastrowid


async def get_orders():
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM orders ORDER BY id DESC") as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


async def get_order_by_id(order_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def update_order_status(order_id: int, status: str, handled_by: str):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "UPDATE orders SET status = ?, handled_by = ?, status_updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (status, handled_by, order_id)
        )
        await db.commit()


async def accept_order(order_id: int, admin_id: int, admin_name: str):
    """Buyurtmani bir marta qabul qiladi, bazadagi qoldiqni va buyurtma holatini yangilaydi."""
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)) as cursor:
            order = await cursor.fetchone()
            if not order:
                return {"ok": False, "reason": "not_found", "items": []}

        claim = await db.execute(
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
            (admin_name, str(admin_id), admin_name, order_id),
        )
        if claim.rowcount != 1:
            return {"ok": False, "reason": "already_accepted", "items": []}

        try:
            items = json.loads(order["items_json"] or "[]")
        except Exception:
            items = []

        for item in items:
            try:
                qty = max(0, int(float(item.get("qty", 0) or 0)))
                product_id = int(item.get("id") or item.get("product_id") or 0)
            except (TypeError, ValueError):
                qty = 0
                product_id = 0
            if product_id and qty:
                # Get product name and price for warehouse history
                async with db.execute("SELECT name, price FROM products WHERE id = ?", (product_id,)) as p_cursor:
                    p_row = await p_cursor.fetchone()
                    product_name = str(p_row["name"]) if p_row else str(item.get("name") or "")
                    narx = int(p_row["price"]) if p_row and p_row["price"] is not None else int(float(item.get("price", 0) or 0))

                await db.execute(
                    "UPDATE products SET stock = MAX(0, stock - ?) WHERE id = ?",
                    (qty, product_id),
                )
                await db.execute(
                    """
                    INSERT INTO warehouse_history (
                        product_id, product_name, sale_type, quantity,
                        unit_price, total_price, note
                    )
                    VALUES (?, ?, 'Buyurtma', ?, ?, ?, ?)
                    """,
                    (
                        product_id,
                        product_name,
                        qty,
                        narx,
                        qty * narx,
                        f"Buyurtma #{order_id} ({admin_name})",
                    ),
                )

        await db.commit()

    normalized_items = [
        {
            "code": str(item.get("code") or ""),
            "name": str(item.get("name") or ""),
            "qty": max(0, int(float(item.get("qty", 0) or 0))),
        }
        for item in items
    ]
    return {"ok": True, "reason": "accepted", "items": normalized_items}


async def update_order_items(order_id: int, items_json: str, total_price: int, status: str, handled_by: str):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "UPDATE orders SET items_json = ?, total_price = ?, status = ?, handled_by = ?, status_updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (items_json, total_price, status, handled_by, order_id)
        )
        await db.commit()


async def get_admins():
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM admins ORDER BY id DESC") as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


async def add_admin(name: str, telegram_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT INTO admins (name, telegram_id) VALUES (?, ?)",
            (name, telegram_id)
        )
        await db.commit()


async def delete_admin(admin_row_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("DELETE FROM admins WHERE id = ?", (admin_row_id,))
        await db.commit()


async def get_admins_with_stats():
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM admins ORDER BY id DESC") as cursor:
            admins = [dict(row) for row in await cursor.fetchall()]

        for a in admins:
            async with db.execute(
                "SELECT COUNT(*) FROM orders WHERE handled_by = ? AND status IN ('Yo‘lga chiqdi', 'Bajarildi')",
                (a["name"],)
            ) as c:
                a["completed_count"] = (await c.fetchone())[0]
        return admins
