import asyncio
import logging
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo

from config import BOT_TOKEN, WEBAPP_URL, ADMIN_ID
from database import get_order_by_id, update_order_status, get_admins

logging.basicConfig(level=logging.INFO)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


async def notify_admins(text: str):
    recipients = {int(ADMIN_ID)} if ADMIN_ID else set()
    extra_admins = await get_admins()
    for a in extra_admins:
        recipients.add(int(a["telegram_id"]))
    for chat_id in recipients:
        try:
            await bot.send_message(chat_id, text, parse_mode="HTML")
        except Exception as e:
            logging.error(f"Admin xabar yuborishda xatolik ({chat_id}): {e}")


@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🛍 Katalog va buyurtma",
            web_app=WebAppInfo(url=WEBAPP_URL)
        )]
    ])
    await message.answer(
        "✨ <b>Korea Cosmetic | Yangiyer & Xovos</b> do‘koniga xush kelibsiz!\n\n"
        "Original Koreya kosmetikasini tanlash va buyurtma berish uchun quyidagi tugmani bosing:",
        reply_markup=kb,
        parse_mode="HTML"
    )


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


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
