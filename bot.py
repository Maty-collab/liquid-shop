import asyncio
import json
import os
import sqlite3
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel
import uvicorn

from aiogram import Bot, Dispatcher, types
from aiogram.filters import CommandStart
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "TUTAJ_TWOJ_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://twoja-domena.trycloudflare.com")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
app = FastAPI()

conn = sqlite3.connect("orders.db", check_same_thread=False)
conn.execute("""
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    username TEXT,
    customer_name TEXT,
    address TEXT,
    items_json TEXT,
    total INTEGER
)
""")
conn.commit()


class OrderItem(BaseModel):
    id: int
    name: str
    vol: str
    qty: int
    price: int


class OrderPayload(BaseModel):
    user_id: int
    username: str
    customer_name: str
    address: str
    items: list[OrderItem]
    total: int


@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛒 Otwórz sklep", web_app=WebAppInfo(url=WEBAPP_URL))]
    ])
    await message.answer(
        "Cześć! Kliknij przycisk poniżej, aby przejrzeć ofertę i złożyć zamówienie:",
        reply_markup=kb
    )


@app.get("/")
async def serve_index():
    return FileResponse("index.html")


@app.post("/api/order")
async def create_order(order: OrderPayload):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO orders (user_id, username, customer_name, address, items_json, total) VALUES (?, ?, ?, ?, ?, ?)",
        (order.user_id, order.username, order.customer_name, order.address,
         json.dumps([i.model_dump() for i in order.items], ensure_ascii=False), order.total)
    )
    conn.commit()
    order_id = cur.lastrowid

    lines = "\n".join([f"• {i.name} ({i.vol}) × {i.qty} = {i.price * i.qty} zł" for i in order.items])
    client_text = (
        f"✅ **Zamówienie #{order_id} przyjęte!**\n\n"
        f"{lines}\n\n"
        f"**Razem:** {order.total} zł\n"
        f"**Odbiorca:** {order.customer_name}\n"
        f"**Wysyłka:** {order.address}"
    )

    if order.user_id:
        await bot.send_message(order.user_id, client_text, parse_mode="Markdown")

    if ADMIN_ID:
        user_tag = f"@{order.username}" if order.username else f"ID: {order.user_id}"
        admin_text = f"🔔 **Nowe zamówienie #{order_id}** od {user_tag}\n\n{client_text}"
        await bot.send_message(ADMIN_ID, admin_text, parse_mode="Markdown")

    return {"ok": True, "order_id": order_id}


async def main():
    config = uvicorn.Config(app, host="0.0.0.0", port=8000, log_level="info")
    server = uvicorn.Server(config)
    await asyncio.gather(
        server.serve(),
        dp.start_polling(bot)
    )


if __name__ == "__main__":
    asyncio.run(main())
