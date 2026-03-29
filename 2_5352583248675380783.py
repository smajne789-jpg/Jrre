import os
import sqlite3
from aiogram import Bot, Dispatcher, types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup
from aiogram.utils import executor
from aiogram.dispatcher import FSMContext
from aiogram.dispatcher.filters.state import State, StatesGroup
from aiogram.contrib.fsm_storage.memory import MemoryStorage

# --- ENV VARIABLES ---
API_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

bot = Bot(token=API_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(bot, storage=storage)

# --- DATABASE ---
conn = sqlite3.connect("bot.db")
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    url TEXT
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY
)
""")

conn.commit()

# --- STATES ---
class AdminStates(StatesGroup):
    add = State()
    edit_select = State()
    edit_value = State()
    delete = State()
    broadcast = State()

# --- KEYBOARDS ---

def user_keyboard():
    kb = InlineKeyboardMarkup()
    cursor.execute("SELECT name, url FROM links")
    for name, url in cursor.fetchall():
        kb.add(InlineKeyboardButton(text=name, url=url))
    return kb


def admin_keyboard():
    kb = ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("➕ Добавить", "✏️ Редактировать")
    kb.add("❌ Удалить", "📢 Рассылка")
    kb.add("ℹ️ Подсказки")
    return kb


def links_inline_keyboard(action):
    kb = InlineKeyboardMarkup()
    cursor.execute("SELECT id, name FROM links")
    for link_id, name in cursor.fetchall():
        kb.add(InlineKeyboardButton(text=name, callback_data=f"{action}:{link_id}"))
    return kb

# --- START ---
@dp.message_handler(commands=['start'])
async def start(message: types.Message):
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (message.from_user.id,))
    conn.commit()
    await message.answer("Выберите соцсеть:", reply_markup=user_keyboard())

# --- ADMIN PANEL ---
@dp.message_handler(commands=['admin'])
async def admin_panel(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    await message.answer("Админ панель", reply_markup=admin_keyboard())

# --- ADD ---
@dp.message_handler(lambda m: m.text == "➕ Добавить")
async def add_start(message: types.Message):
    await message.answer("Формат: Название | ссылка")
    await AdminStates.add.set()

@dp.message_handler(state=AdminStates.add)
async def add_link(message: types.Message, state: FSMContext):
    try:
        name, url = message.text.split('|')
        cursor.execute("INSERT INTO links (name, url) VALUES (?, ?)", (name.strip(), url.strip()))
        conn.commit()
        await message.answer("Добавлено ✅")
    except:
        await message.answer("Ошибка ❌")
    await state.finish()

# --- DELETE WITH BUTTONS ---
@dp.message_handler(lambda m: m.text == "❌ Удалить")
async def delete_start(message: types.Message):
    await message.answer("Выбери, что удалить:", reply_markup=links_inline_keyboard("delete"))

@dp.callback_query_handler(lambda c: c.data.startswith("delete:"))
async def delete_link(callback: types.CallbackQuery):
    link_id = int(callback.data.split(":")[1])
    cursor.execute("DELETE FROM links WHERE id=?", (link_id,))
    conn.commit()
    await callback.message.edit_text("Удалено ✅")

# --- EDIT WITH BUTTONS ---
@dp.message_handler(lambda m: m.text == "✏️ Редактировать")
async def edit_start(message: types.Message):
    await message.answer("Выбери, что редактировать:", reply_markup=links_inline_keyboard("edit"))

@dp.callback_query_handler(lambda c: c.data.startswith("edit:"))
async def edit_select(callback: types.CallbackQuery, state: FSMContext):
    link_id = int(callback.data.split(":")[1])
    await state.update_data(edit_id=link_id)
    await callback.message.answer("Отправь: Новое название | новая ссылка")
    await AdminStates.edit_value.set()

@dp.message_handler(state=AdminStates.edit_value)
async def edit_value(message: types.Message, state: FSMContext):
    data = await state.get_data()
    try:
        name, url = message.text.split('|')
        cursor.execute("UPDATE links SET name=?, url=? WHERE id=?", (name.strip(), url.strip(), data['edit_id']))
        conn.commit()
        await message.answer("Обновлено ✅")
    except:
        await message.answer("Ошибка ❌")
    await state.finish()

# --- BROADCAST ---
@dp.message_handler(lambda m: m.text == "📢 Рассылка")
async def broadcast_start(message: types.Message):
    await message.answer("Отправь сообщение")
    await AdminStates.broadcast.set()

@dp.message_handler(state=AdminStates.broadcast)
async def broadcast_send(message: types.Message, state: FSMContext):
    cursor.execute("SELECT user_id FROM users")
    users = cursor.fetchall()
    for u in users:
        try:
            await bot.send_message(u[0], message.text)
        except:
            pass
    await message.answer("Готово ✅")
    await state.finish()

# --- HELP ---
@dp.message_handler(lambda m: m.text == "ℹ️ Подсказки")
async def help_menu(message: types.Message):
    await message.answer("""
📌 Подсказки:

➕ Добавить — добавить кнопку
✏️ Редактировать — выбрать и изменить
❌ Удалить — выбрать и удалить
📢 Рассылка — сообщение всем

Формат:
Название | ссылка
""")

# --- RUN ---
if __name__ == '__main__':
    executor.start_polling(dp, skip_updates=True)
