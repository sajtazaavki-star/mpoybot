import asyncio
import json
import os
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.date import DateTrigger

# Загрузить переменные окружения
load_dotenv()

# Конфигурация
TOKEN = os.getenv("BOT_TOKEN")
CHANNEL_ID = int(os.getenv("CHANNEL_ID"))
MESSAGES_FILE = "scheduled_messages.json"

# Инициализация
bot = Bot(token=TOKEN)
dp = Dispatcher()
scheduler = AsyncIOScheduler()

# Состояния FSM
class AddMessage(StatesGroup):
    waiting_for_message = State()
    waiting_for_date = State()


def load_messages():
    """Загрузить сохраненные сообщения"""
    if Path(MESSAGES_FILE).exists():
        with open(MESSAGES_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


def save_messages(messages):
    """Сохранить сообщения"""
    with open(MESSAGES_FILE, 'w', encoding='utf-8') as f:
        json.dump(messages, f, ensure_ascii=False, indent=2)


async def send_scheduled_messages(date_str, times_list):
    """Отправить запланированные сообщения"""
    messages = load_messages()
    
    for time_str in times_list:
        datetime_key = f"{date_str} {time_str}"
        if datetime_key in messages:
            message_text = messages[datetime_key]
            try:
                await bot.send_message(CHANNEL_ID, message_text)
                await asyncio.sleep(1)  # Небольшая задержка между сообщениями
            except Exception as e:
                print(f"Ошибка при отправке сообщения: {e}")


def schedule_messages():
    """Расписание отправки сообщений"""
    messages = load_messages()
    
    # Расписание отправки: 00:01, 00:11, 00:21, 00:31, 00:41
    times = ['00:01', '00:11', '00:21', '00:31', '00:41']
    
    # Получаем все уникальные даты из сообщений
    dates = set()
    for key in messages.keys():
        date_part = key.split(' ')[0]  # Извлекаем дату (YYYY-MM-DD)
        dates.add(date_part)
    
    # Для каждой даты создаём задачу отправки всех сообщений
    for date_str in dates:
        try:
            # Парсим дату
            date_obj = datetime.strptime(date_str, "%Y-%m-%d")
            
            # Для каждого времени отправки
            for time_str in times:
                hour, minute = map(int, time_str.split(':'))
                # Создаём время отправки
                send_datetime = date_obj.replace(hour=hour, minute=minute)
                
                # Если время уже прошло, пропускаем
                if send_datetime > datetime.now():
                    trigger = DateTrigger(run_date=send_datetime)
                    scheduler.add_job(
                        send_scheduled_messages,
                        trigger=trigger,
                        args=(date_str, times),
                        id=f"send_{date_str}_{time_str}",
                        replace_existing=True
                    )
        except ValueError:
            print(f"Неверный формат даты: {date_str}")


# Команды
@dp.message(Command("start"))
async def cmd_start(message: Message):
    """Стартовая команда"""
    await message.answer(
        "Привет! Я - бот для планирования сообщений в канал на конкретные даты.\n\n"
        "Команды:\n"
        "/add - добавить новое сообщение\n"
        "/list - показать все запланированные сообщения\n"
        "/delete - удалить сообщение по дате\n"
        "/help - помощь"
    )


@dp.message(Command("help"))
async def cmd_help(message: Message):
    """Команда помощи"""
    await message.answer(
        "📋 Инструкция:\n\n"
        "1️⃣ /add - добавить сообщение\n"
        "Введите текст сообщения, затем дату (YYYY-MM-DD, например 2025-02-10)\n\n"
        "2️⃣ /list - просмотреть сообщения\n"
        "Показывает все сообщения, запланированные на конкретные даты.\n\n"
        "3️⃣ /delete - удалить сообщения по дате\n"
        "Удалить все сообщения для определенной даты.\n\n"
        "⏰ Сообщения отправляются автоматически:\n"
        "Время: 00:01, 00:11, 00:21, 00:31, 00:41\n"
        "На конкретную дату, которую вы указали"
    )


@dp.message(Command("add"))
async def cmd_add(message: Message, state: FSMContext):
    """Начать добавление сообщения"""
    await message.answer("Напишите текст сообщения, которое хотите отправлять в канал:")
    await state.set_state(AddMessage.waiting_for_message)


@dp.message(AddMessage.waiting_for_message)
async def process_message_text(message: Message, state: FSMContext):
    """Получить текст сообщения"""
    await state.update_data(message_text=message.text)
    await message.answer("Введите дату в формате YYYY-MM-DD (например, 2025-02-10):")
    await state.set_state(AddMessage.waiting_for_date)


@dp.message(AddMessage.waiting_for_date)
async def process_date_input(message: Message, state: FSMContext):
    """Получить дату и сохранить сообщение"""
    date_str = message.text.strip()
    
    # Проверим формат даты
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError:
        await message.answer("❌ Неверный формат даты. Используйте YYYY-MM-DD (например, 2025-02-10)")
        return
    
    data = await state.get_data()
    message_text = data['message_text']
    
    # Сохраняем сообщения для каждого времени отправки
    messages = load_messages()
    times = ['00:01', '00:11', '00:21', '00:31', '00:41']
    
    for time_str in times:
        datetime_key = f"{date_str} {time_str}"
        messages[datetime_key] = message_text
    
    save_messages(messages)
    
    # Перезагружаем расписание
    schedule_messages()
    
    await message.answer(
        f"✅ Сообщение добавлено!\n"
        f"Дата: {date_str}\n"
        f"Время отправки: 00:01, 00:11, 00:21, 00:31, 00:41\n"
        f"Текст: {message_text[:100]}..."
    )
    await state.clear()


@dp.message(Command("list"))
async def cmd_list(message: Message):
    """Показать все запланированные сообщения"""
    messages = load_messages()
    
    if not messages:
        await message.answer("📭 Нет запланированных сообщений.")
        return
    
    # Группируем по датам
    messages_by_date = {}
    for datetime_key, msg_text in messages.items():
        date_part = datetime_key.split(' ')[0]
        if date_part not in messages_by_date:
            messages_by_date[date_part] = msg_text
    
    response = "📋 Запланированные сообщения:\n\n"
    for date_str in sorted(messages_by_date.keys()):
        msg_text = messages_by_date[date_str]
        response += f"<b>📅 {date_str}</b>\n"
        response += f"  ⏰ 00:01, 00:11, 00:21, 00:31, 00:41\n"
        response += f"  📝 {msg_text[:100]}{'...' if len(msg_text) > 100 else ''}\n\n"
    
    await message.answer(response, parse_mode="HTML")


@dp.message(Command("delete"))
async def cmd_delete(message: Message):
    """Удалить сообщение"""
    messages = load_messages()
    
    if not messages:
        await message.answer("📭 Нет сообщений для удаления.")
        return
    
    # Получаем уникальные даты
    dates = sorted(set(key.split(' ')[0] for key in messages.keys()))
    
    if not dates:
        await message.answer("📭 Нет сообщений для удаления.")
        return
    
    # Создаем кнопки для каждой даты (максимум 10)
    buttons = []
    for date_str in dates[:10]:
        buttons.append([types.InlineKeyboardButton(text=date_str, callback_data=f"del_date_{date_str}")])
    
    keyboard = types.InlineKeyboardMarkup(inline_keyboard=buttons)
    await message.answer("Выберите дату для удаления всех сообщений:", reply_markup=keyboard)


@dp.callback_query(F.data.startswith("del_date_"))
async def process_delete(callback: types.CallbackQuery):
    """Удалить все сообщения даты"""
    date_str = callback.data.replace("del_date_", "")
    messages = load_messages()
    
    # Удаляем все записи с этой датой
    deleted_count = 0
    keys_to_delete = [key for key in messages.keys() if key.startswith(date_str)]
    
    for key in keys_to_delete:
        del messages[key]
        deleted_count += 1
    
    if deleted_count > 0:
        save_messages(messages)
        # Перезагружаем расписание
        schedule_messages()
        await callback.message.edit_text(f"✅ Удалено {deleted_count} сообщений(я) на дату {date_str}.")
    else:
        await callback.message.edit_text(f"❌ Нет сообщений на дату {date_str}.")


async def main():
    """Главная функция"""
    # Запустить планировщик
    schedule_messages()
    scheduler.start()
    
    print("🤖 Бот запущен...")
    print(f"📅 Расписание сообщений по конкретным датам настроено")
    print(f"📝 Используется файл: {MESSAGES_FILE}")
    print(f"📢 Канал ID: {CHANNEL_ID}")
    print(f"⏰ Время отправки: 00:01, 00:11, 00:21, 00:31, 00:41")
    
    # Запустить диспетчер
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n✋ Бот остановлен")
