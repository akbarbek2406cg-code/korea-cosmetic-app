import aiosqlite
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
                stock_qty INTEGER DEFAULT 10
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                user_name TEXT,
                phone TEXT NOT NULL,
                location TEXT NOT NULL,
                address TEXT,
                payment_type TEXT NOT NULL,
                items_json TEXT NOT NULL,
                total_price INTEGER NOT NULL,
                status TEXT DEFAULT 'Yangi',
                handled_by TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS admins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                telegram_id INTEGER UNIQUE NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        try:
            await db.execute("ALTER TABLE orders ADD COLUMN handled_by TEXT")
        except Exception:
            pass
        try:
            await db.execute("ALTER TABLE products ADD COLUMN stock_qty INTEGER DEFAULT 10")
        except Exception:
            pass
        await db.commit()


async def get_products(category=None):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        if category and category != "Barchasi":
            async with db.execute(
                "SELECT * FROM products WHERE category = ? ORDER BY (CASE WHEN stock_qty > 0 THEN 0 ELSE 1 END), id DESC",
                (category,)
            ) as cursor:
                rows = await cursor.fetchall()
        else:
            async with db.execute(
                "SELECT * FROM products ORDER BY (CASE WHEN stock_qty > 0 THEN 0 ELSE 1 END), id DESC"
            ) as cursor:
                rows = await cursor.fetchall()
        return [dict(row) for row in rows]


async def set_product_stock(product_id: int, qty: int):
    qty = max(0, int(qty))
    in_stock = 1 if qty > 0 else 0
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "UPDATE products SET stock_qty = ?, in_stock = ? WHERE id = ?",
            (qty, in_stock, product_id)
        )
        await db.commit()


async def adjust_stock(product_id: int, delta: int):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT stock_qty FROM products WHERE id = ?", (product_id,)) as cursor:
            row = await cursor.fetchone()
            if not row:
                return
            current = int(row["stock_qty"] or 0)
        new_qty = max(0, current + int(delta))
        in_stock = 1 if new_qty > 0 else 0
        await db.execute(
            "UPDATE products SET stock_qty = ?, in_stock = ? WHERE id = ?",
            (new_qty, in_stock, product_id)
        )
        await db.commit()


async def create_order(user_id, user_name, phone, location, address, payment_type, items_json, total_price):
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute("""
            INSERT INTO orders (user_id, user_name, phone, location, address, payment_type, items_json, total_price)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (user_id, user_name, phone, location, address, payment_type, items_json, total_price))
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
            "UPDATE orders SET status = ?, handled_by = ? WHERE id = ?",
            (status, handled_by, order_id)
        )
        await db.commit()


async def update_order_items(order_id: int, items_json: str, total_price: int, status: str, handled_by: str):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "UPDATE orders SET items_json = ?, total_price = ?, status = ?, handled_by = ? WHERE id = ?",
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
