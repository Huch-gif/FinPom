import asyncio
import random
import logging
import aiosqlite
import aiohttp
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

from config import BOT_TOKEN, EXCHANGE_API_KEY

# Настройка логирования
logging.basicConfig(level=logging.INFO)

# Инициализация бота и диспетчера
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# URL API курсов валют
EXCHANGE_RATE_URL = f"https://v6.exchangerate-api.com/v6/{EXCHANGE_API_KEY}/latest/USD"

# Клавиатура
keyboard = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="Регистрация в телеграм боте"), KeyboardButton(text="Курс валют")],
        [KeyboardButton(text="Советы по экономии"), KeyboardButton(text="Личные финансы")],
        [KeyboardButton(text="Показать мои расходы")]  # ← НОВАЯ КНОПКА!
    ],
    resize_keyboard=True
)

# FSM для ввода финансов
class FinancesForm(StatesGroup):
    category1 = State()
    expenses1 = State()
    category2 = State()
    expenses2 = State()
    category3 = State()
    expenses3 = State()

# === ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ БД ===

async def init_db():
    async with aiosqlite.connect("user.db") as db:
        await db.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                telegram_id INTEGER UNIQUE,
                name TEXT,
                category1 TEXT,
                category2 TEXT,
                category3 TEXT,
                expenses1 REAL,
                expenses2 REAL,
                expenses3 REAL
            )
        ''')
        await db.commit()

async def register_user(telegram_id: int, name: str):
    async with aiosqlite.connect("user.db") as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (telegram_id, name) VALUES (?, ?)",
            (telegram_id, name)
        )
        await db.commit()

async def is_user_registered(telegram_id: int) -> bool:
    async with aiosqlite.connect("user.db") as db:
        async with db.execute("SELECT 1 FROM users WHERE telegram_id = ?", (telegram_id,)) as cursor:
            return await cursor.fetchone() is not None

async def update_user_finances(
    telegram_id: int,
    category1: str, expenses1: float,
    category2: str, expenses2: float,
    category3: str, expenses3: float
):
    async with aiosqlite.connect("user.db") as db:
        await db.execute('''
            UPDATE users
            SET category1 = ?, expenses1 = ?, category2 = ?, expenses2 = ?, category3 = ?, expenses3 = ?
            WHERE telegram_id = ?
        ''', (category1, expenses1, category2, expenses2, category3, expenses3, telegram_id))
        await db.commit()

async def get_user_finances(telegram_id: int):
    async with aiosqlite.connect("user.db") as db:
        async with db.execute(
            "SELECT category1, expenses1, category2, expenses2, category3, expenses3 FROM users WHERE telegram_id = ?",
            (telegram_id,)
        ) as cursor:
            return await cursor.fetchone()

# === ХЕНДЛЕРЫ ===

@dp.message(CommandStart())
async def send_start(message: Message):
    await message.answer(
        "Привет! Я ваш личный финансовый помощник. Выберите одну из опций в меню:",
        reply_markup=keyboard
    )

@dp.message(F.text == "Регистрация в телеграм боте")
async def registration(message: Message):
    telegram_id = message.from_user.id
    name = message.from_user.full_name
    if await is_user_registered(telegram_id):
        await message.answer("Вы уже зарегистрированы!")
    else:
        await register_user(telegram_id, name)
        await message.answer("Вы успешно зарегистрированы!")

@dp.message(F.text == "Курс валют")
async def exchange_rates(message: Message):
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(EXCHANGE_RATE_URL) as response:
                if response.status != 200:
                    await message.answer("Не удалось получить данные о курсе валют.")
                    return
                data = await response.json()

        usd_to_rub = data['conversion_rates']['RUB']
        usd_to_eur = data['conversion_rates']['EUR']
        eur_to_rub = usd_to_rub / usd_to_eur

        await message.answer(
            f"💱 Курсы валют:\n"
            f"1 USD = {usd_to_rub:.2f} RUB\n"
            f"1 EUR = {eur_to_rub:.2f} RUB"
        )
    except Exception as e:
        logging.error(f"Ошибка при получении курса: {e}")
        await message.answer("Произошла ошибка при получении курса валют. Попробуйте позже.")

@dp.message(F.text == "Советы по экономии")
async def send_tips(message: Message):
    tips = [
        "Совет 1: Ведите бюджет и следите за своими расходами.",
        "Совет 2: Откладывайте часть доходов на сбережения.",
        "Совет 3: Покупайте товары по скидкам и распродажам.",
        "Совет 4: Избегайте импульсивных покупок — дайте себе 24 часа на размышление.",
        "Совет 5: Используйте cashback-сервисы и бонусные программы."
    ]
    tip = random.choice(tips)
    await message.answer(f"💡 {tip}")

@dp.message(F.text == "Личные финансы")
async def finances_start(message: Message, state: FSMContext):
    await state.set_state(FinancesForm.category1)
    await message.answer("Введите первую категорию расходов:")

def is_float(value: str) -> bool:
    try:
        float(value)
        return True
    except ValueError:
        return False

@dp.message(FinancesForm.category1)
async def process_category1(message: Message, state: FSMContext):
    await state.update_data(category1=message.text)
    await state.set_state(FinancesForm.expenses1)
    await message.answer("Введите расходы для категории 1 (в числовом формате):")

@dp.message(FinancesForm.expenses1)
async def process_expenses1(message: Message, state: FSMContext):
    if not is_float(message.text):
        await message.answer("Пожалуйста, введите число (например: 1500 или 230.5).")
        return
    await state.update_data(expenses1=float(message.text))
    await state.set_state(FinancesForm.category2)
    await message.answer("Введите вторую категорию расходов:")

@dp.message(FinancesForm.category2)
async def process_category2(message: Message, state: FSMContext):
    await state.update_data(category2=message.text)
    await state.set_state(FinancesForm.expenses2)
    await message.answer("Введите расходы для категории 2 (в числовом формате):")

@dp.message(FinancesForm.expenses2)
async def process_expenses2(message: Message, state: FSMContext):
    if not is_float(message.text):
        await message.answer("Пожалуйста, введите число.")
        return
    await state.update_data(expenses2=float(message.text))
    await state.set_state(FinancesForm.category3)
    await message.answer("Введите третью категорию расходов:")

@dp.message(FinancesForm.category3)
async def process_category3(message: Message, state: FSMContext):
    await state.update_data(category3=message.text)
    await state.set_state(FinancesForm.expenses3)
    await message.answer("Введите расходы для категории 3 (в числовом формате):")

@dp.message(FinancesForm.expenses3)
async def process_expenses3(message: Message, state: FSMContext):
    if not is_float(message.text):
        await message.answer("Пожалуйста, введите число.")
        return

    data = await state.get_data()
    telegram_id = message.from_user.id

    if not await is_user_registered(telegram_id):
        await message.answer("Сначала пройдите регистрацию через кнопку 'Регистрация в телеграм боте'.")
        await state.clear()
        return

    await update_user_finances(
        telegram_id=telegram_id,
        category1=data['category1'],
        expenses1=data['expenses1'],
        category2=data['category2'],
        expenses2=data['expenses2'],
        category3=data['category3'],
        expenses3=float(message.text)
    )
    await state.clear()
    await message.answer("✅ Ваши категории и расходы успешно сохранены!")

# === НОВЫЙ ХЕНДЛЕР: ПОКАЗАТЬ РАСХОДЫ ===

@dp.message(F.text == "Показать мои расходы")
@dp.message(Command("show"))
async def show_finances(message: Message):
    telegram_id = message.from_user.id
    finances = await get_user_finances(telegram_id)

    if not finances or not any(finances):  # Если все поля пустые
        await message.answer(
            "Вы ещё не сохранили ни одной категории расходов.\n"
            "Нажмите 'Личные финансы', чтобы ввести данные."
        )
        return

    cat1, exp1, cat2, exp2, cat3, exp3 = finances

    # Форматируем только заполненные категории
    lines = []
    if cat1 and exp1 is not None:
        lines.append(f"1️⃣ {cat1}: {exp1:.2f} RUB")
    if cat2 and exp2 is not None:
        lines.append(f"2️⃣ {cat2}: {exp2:.2f} RUB")
    if cat3 and exp3 is not None:
        lines.append(f"3️⃣ {cat3}: {exp3:.2f} RUB")

    if not lines:
        await message.answer("Нет сохранённых расходов.")
        return

    total = (exp1 or 0) + (exp2 or 0) + (exp3 or 0)
    text = "📊 Ваши сохранённые расходы:\n\n" + "\n".join(lines)
    text += f"\n\n💰 **Итого**: {total:.2f} RUB"

    await message.answer(text)

# === ЗАПУСК ===

async def main():
    await init_db()
    await dp.start_polling(bot)

if __name__ == '__main__':
    asyncio.run(main())