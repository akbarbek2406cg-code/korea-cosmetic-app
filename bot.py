import asyncio
import logging
from aiogram import Bot, Dispatcher, F, types
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.filters import Command, CommandStart
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo

from config import (
    ADMIN_ID,
    ADMIN_NAME,
    BOT_API_PROXY,
    BOT_TOKEN,
    ORDER_GROUP_ID,
    WEBAPP_URL,
)
from database import (
    accept_order,
    get_admins,
    get_order_by_id,
    register_bot_user,
    deactivate_bot_user,
    update_order_status,
)

logging.basicConfig(level=logging.INFO)

dp = Dispatcher()
_bot: Bot | None = None


def get_bot() -> Bot:
    global _bot
    token = BOT_TOKEN.strip()
    if not token or token.casefold() in {
        "sizning_bot_tokeningiz",
        "your_bot_token",
        "your_bot_token_here",
    }:
        raise RuntimeError("BOT_TOKEN serverda sozlanmagan.")
    if _bot is None:
        session = AiohttpSession(proxy=BOT_API_PROXY or None)
        _bot = Bot(token=token, session=session)
    return _bot


async def notify_admins(text: str):
    recipients = {int(ADMIN_ID)} if ADMIN_ID else set()
    extra_admins = await get_admins()
    for a in extra_admins:
        recipients.add(int(a["telegram_id"]))
    if ORDER_GROUP_ID:
        recipients.add(int(ORDER_GROUP_ID))
    for chat_id in recipients:
        try:
            await get_bot().send_message(chat_id, text, parse_mode="HTML")
        except Exception as e:
            logging.error(f"Admin xabar yuborishda xatolik ({chat_id}): {e}")


async def notify_admins_with_button(order: dict):
    delivery_label = (
        "Ombordan olib ketish"
        if order.get("delivery_type") == "warehouse_pickup"
        else "Taksi orqali (yo‘l haqi mijozdan)"
    )
    text = (
        "🆕 <b>Yangi buyurtma</b>\n"
        f"Buyurtma: <b>#{order['id']}</b>\n"
        f"Mijoz: {order.get('user_name') or 'Mehmon'}\n"
        f"Telefon: {order.get('phone') or '-'}\n"
        f"Yetkazib berish: {delivery_label}\n"
        f"Manzil: {order.get('address') or order.get('location') or '-'}"
    )
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="✅ Buyurtmani qabul qilish",
            callback_data=f"accept_order:{order['id']}",
        )
    ]])
    recipients = {int(ADMIN_ID)} if ADMIN_ID else set()
    extra_admins = await get_admins()
    for admin in extra_admins:
        try:
            recipients.add(int(admin["telegram_id"]))
        except (TypeError, ValueError):
            pass
    if ORDER_GROUP_ID:
        try:
            recipients.add(int(ORDER_GROUP_ID))
        except (TypeError, ValueError):
            logging.error("ORDER_GROUP_ID son bo‘lishi kerak.")

    for chat_id in recipients:
        try:
            await get_bot().send_message(chat_id, text, reply_markup=keyboard, parse_mode="HTML")
        except Exception as exc:
            logging.error(f"Yangi buyurtma xabari yuborilmadi ({chat_id}): {exc}")


@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    if message.from_user:
        await register_bot_user(
            message.from_user.id,
            message.from_user.first_name or "",
            message.from_user.username or "",
        )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🛍 Katalog va buyurtma",
            web_app=WebAppInfo(url=WEBAPP_URL)
        )]
    ])
    await message.answer(
        "✨ <b>Korea Cosmetic | Yangiyer & Xovos</b> do‘koniga xush kelibsiz!\n\n"
        "Original Koreya kosmetikasini tanlash va buyurtma berish uchun quyidagi tugmani bosing:"
        "\n\nYangi mahsulotlar haqidagi xabarlarni olishni to‘xtatish uchun /stop yuboring.",
        reply_markup=kb,
        parse_mode="HTML"
    )


@dp.message(Command("stop"))
async def cmd_stop(message: types.Message):
    if message.from_user:
        await deactivate_bot_user(message.from_user.id)
    await message.answer(
        "Yangi mahsulotlar haqidagi xabarlar o‘chirildi. Qayta yoqish uchun /start yuboring."
    )


async def is_authorized_admin(admin_id: int) -> bool:
    if admin_id == int(ADMIN_ID):
        return True
    admins = await get_admins()
    return any(str(admin.get("telegram_id")) == str(admin_id) for admin in admins)


async def get_admin_name(admin_id: int) -> str:
    if admin_id == int(ADMIN_ID):
        return ADMIN_NAME
    admins = await get_admins()
    for admin in admins:
        if str(admin.get("telegram_id")) == str(admin_id):
            return str(admin.get("name") or "").strip() or str(admin_id)
    return str(admin_id)


@dp.callback_query(F.data.startswith("accept_order:"))
async def accept_order_callback(callback: types.CallbackQuery):
    admin_id = int(callback.from_user.id)
    if not await is_authorized_admin(admin_id):
        await callback.answer("Siz admin ro‘yxatida emassiz.", show_alert=True)
        return

    try:
        order_id = int(callback.data.split(":")[1])
    except (IndexError, ValueError):
        await callback.answer("Buyurtma raqami xato.", show_alert=True)
        return

    admin_name = await get_admin_name(admin_id)
    result = await accept_order(order_id, admin_id, admin_name)
    if not result["ok"]:
        if result["reason"] == "already_accepted":
            await callback.answer("Bu buyurtma allaqachon qabul qilingan.", show_alert=True)
        else:
            await callback.answer("Buyurtma topilmadi.", show_alert=True)
        return

    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await callback.message.answer(
        f"✅ <b>Buyurtma #{order_id} qabul qilindi.</b>\n"
        f"Qabul qilgan admin: <b>{admin_name}</b>",
        parse_mode="HTML",
    )
    await callback.answer("Buyurtma qabul qilindi!")


@dp.callback_query(F.data.startswith("confirm_order:"))
async def confirm_order_callback(callback: types.CallbackQuery):
    order_id = int(callback.data.split(":")[1])
    order = await get_order_by_id(order_id)
    if not order:
        await callback.answer("Buyurtma topilmadi.", show_alert=True)
        return

    handled_by = order.get("handled_by") or "Bosh admin"
    await update_order_status(order_id, "Mijoz tasdiqladi", handled_by)

    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        f"✅ <b>Rahmat! Buyurtma #{order_id} tasdiqlandi.</b>\n"
        "Tez orada yig‘ib, yo‘lga chiqaramiz!",
        parse_mode="HTML"
    )
    await notify_admins(
        f"✅ <b>Mijoz buyurtmani tasdiqladi!</b>\n"
        f"Buyurtma: <b>#{order_id}</b>\n"
        f"Mijoz: {order.get('user_name') or 'Mehmon'} ({order.get('phone')})"
    )
    await callback.answer("Buyurtma tasdiqlandi!")


@dp.callback_query(F.data.startswith("cancel_order:"))
async def cancel_order_callback(callback: types.CallbackQuery):
    order_id = int(callback.data.split(":")[1])
    order = await get_order_by_id(order_id)
    if not order:
        await callback.answer("Buyurtma topilmadi.", show_alert=True)
        return

    handled_by = order.get("handled_by") or "Bosh admin"
    await update_order_status(order_id, "Bekor qilindi", handled_by)

    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        f"❌ <b>Buyurtma #{order_id} bekor qilindi.</b>\n"
        "Savollaringiz bo‘lsa, biz bilan bog‘lanishingiz mumkin.",
        parse_mode="HTML"
    )
    await notify_admins(
        f"❌ <b>Mijoz buyurtmani bekor qildi!</b>\n"
        f"Buyurtma: <b>#{order_id}</b>\n"
        f"Mijoz: {order.get('user_name') or 'Mehmon'} ({order.get('phone')})"
    )
    await callback.answer("Buyurtma bekor qilindi.")


if __name__ == "__main__":
    bot = get_bot()
    asyncio.run(dp.start_polling(bot))
