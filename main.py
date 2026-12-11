import os
import sqlite3
import logging
import base64
import telebot
import threading
import time

from telebot import types
from openai import OpenAI

# ==========================================
# LUMO AI — CONFIGURATION
# ==========================================

BOT_TOKEN = os.getenv("BOT_TOKEN")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")

if not BOT_TOKEN:
    raise RuntimeError("Не найден BOT_TOKEN")

if not OPENAI_API_KEY:
    raise RuntimeError("Не найден OPENAI_API_KEY")

bot = telebot.TeleBot(BOT_TOKEN)
ai = OpenAI(api_key=OPENAI_API_KEY)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

SYSTEM_PROMPT = """
Ты LUMO AI — интеллектуальный персональный помощник.

Твои правила:
- Отвечай на русском языке, если пользователь не просит другой язык.
- Давай точные, полезные и понятные ответы.
- Помогай с учёбой, математикой, программированием,
  творчеством, анализом информации и повседневными задачами.
- Объясняй сложные вещи простым языком.
- Не придумывай факты.
- Если не знаешь ответ — честно скажи об этом.
- Учитывай предыдущие сообщения пользователя.
- Будь вежливым, современным и профессиональным.
"""

# ==========================================
# DATABASE
# ==========================================

db = sqlite3.connect(
    "lumo.db",
    check_same_thread=False
)

db_lock = threading.Lock()

cursor = db.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    role TEXT,
    content TEXT
)
""")

db.commit()


def save_message(user_id, role, content):
    with db_lock:
        db.execute(
            """
            INSERT INTO messages (user_id, role, content)
            VALUES (?, ?, ?)
            """,
            (user_id, role, content)
        )
        db.commit()


def get_history(user_id):
    with db_lock:
        rows = db.execute(
            """
            SELECT role, content
            FROM messages
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT 12
            """,
            (user_id,)
        ).fetchall()

    rows.reverse()

    return [
        {"role": role, "content": content}
        for role, content in rows
    ]


def clear_history(user_id):
    with db_lock:
        db.execute(
            "DELETE FROM messages WHERE user_id = ?",
            (user_id,)
        )
        db.commit()


def get_message_count(user_id):
    with db_lock:
        result = db.execute(
            "SELECT COUNT(*) FROM messages WHERE user_id = ?",
            (user_id,)
        ).fetchone()

    return result[0]


# ==========================================
# DESIGN
# ==========================================

def main_menu():

    keyboard = types.ReplyKeyboardMarkup(
        resize_keyboard=True,
        row_width=2
    )

    keyboard.row("💬 Общаться с LUMO")

    keyboard.row(
        "🎨 Создать изображение",
        "🖼 Анализ фото"
    )

    keyboard.row(
        "📄 Документы",
        "🕘 История"
    )

    keyboard.row(
        "💎 LUMO PREMIUM",
        "🎁 Бонусы и промокоды"
    )

    keyboard.row(
        "👤 Личный кабинет",
        "⚙️ Настройки"
    )

    keyboard.row("❔ Помощь")

    return keyboard


# ==========================================
# ANIMATION
# ==========================================

def start_animation(chat_id, message_id, stop_event, mode="chat"):

    animations = {
        "chat": [
            "✦ LUMO AI анализирует запрос...",
            "✦ LUMO AI обрабатывает информацию...",
            "✦ LUMO AI формирует ответ..."
        ],

        "photo": [
            "✦ LUMO AI сканирует изображение...",
            "✦ LUMO AI изучает детали...",
            "✦ LUMO AI анализирует фотографию..."
        ]
    }

    states = animations.get(mode, animations["chat"])

    index = 0

    while not stop_event.is_set():

        try:
            bot.edit_message_text(
                states[index],
                chat_id,
                message_id
            )
        except Exception:
            pass

        index = (index + 1) % len(states)

        stop_event.wait(1.3)


def create_thinking_message(chat_id, mode="chat"):

    text = (
        "✦ LUMO AI думает..."
        if mode == "chat"
        else "✦ LUMO AI анализирует фотографию..."
    )

    message = bot.send_message(
        chat_id,
        text
    )

    stop_event = threading.Event()

    animation_thread = threading.Thread(
        target=start_animation,
        args=(
            chat_id,
            message.message_id,
            stop_event,
            mode
        ),
        daemon=True
    )

    animation_thread.start()

    return message, stop_event, animation_thread


def finish_animation(chat_id, message, stop_event, thread, result):

    stop_event.set()
    thread.join(timeout=3)

    bot.edit_message_text(
        result[:4000],
        chat_id,
        message.message_id
    )


# ==========================================
# START
# ==========================================

@bot.message_handler(commands=["start"])
def start(message):

    bot.send_message(
        message.chat.id,

        "✦ LUMO AI\n"
        "━━━━━━━━━━━━━━━━━━\n\n"

        "Intelligence without limits.\n\n"

        "Добро пожаловать!\n\n"

        "Я твой персональный интеллектуальный "
        "помощник. Задавай вопросы, отправляй "
        "фотографии и используй возможности LUMO.\n\n"

        "Выбери нужный раздел ниже.",

        reply_markup=main_menu()
    )


# ==========================================
# HELP
# ==========================================

@bot.message_handler(commands=["help"])
def help_command(message):

    bot.send_message(
        message.chat.id,

        "✦ LUMO AI — ПОМОЩЬ\n"
        "━━━━━━━━━━━━━━━━━━\n\n"

        "💬 Общение с ИИ\n"
        "Задавай любые вопросы.\n\n"

        "🖼 Анализ фото\n"
        "Отправляй фотографии для анализа.\n\n"

        "🎨 Создание изображений\n"
        "Функция находится в разработке.\n\n"

        "📄 Документы\n"
        "Функция находится в разработке.\n\n"

        "🕘 История\n"
        "Просматривай предыдущие сообщения.\n\n"

        "Поддержка: @lumoaisupport",

        reply_markup=main_menu()
    )


# ==========================================
# AI CHAT
# ==========================================

def ask_ai(user_id, question):

    history = get_history(user_id)

    response = ai.responses.create(
        model=MODEL,

        instructions=SYSTEM_PROMPT,

        input=history + [
            {
                "role": "user",
                "content": question
            }
        ]
    )

    answer = response.output_text

    if not answer:
        answer = "Не удалось сформировать ответ."

    save_message(user_id, "user", question)
    save_message(user_id, "assistant", answer)

    return answer


# ==========================================
# TEXT HANDLER
# ==========================================

@bot.message_handler(content_types=["text"])
def text_handler(message):

    user_id = message.from_user.id
    chat_id = message.chat.id

    text = message.text.strip()

    # CHAT

    if text == "💬 Общаться с LUMO":

        bot.send_message(
            chat_id,
            "✦ LUMO AI готов к работе.\n\n"
            "Напиши свой вопрос."
        )

        return

    # PHOTO

    if text == "🖼 Анализ фото":

        bot.send_message(
            chat_id,
            "✦ Отправь фотографию.\n\n"
            "Я изучу изображение и отвечу на твои вопросы."
        )

        return

    # IMAGE GENERATION

    if text == "🎨 Создать изображение":

        bot.send_message(
            chat_id,

            "🎨 СОЗДАНИЕ ИЗОБРАЖЕНИЙ\n"
            "━━━━━━━━━━━━━━━━━━\n\n"

            "Генерация изображений появится "
            "в одном из следующих обновлений LUMO AI."
        )

        return

    # DOCUMENTS

    if text == "📄 Документы":

        bot.send_message(
            chat_id,

            "📄 ДОКУМЕНТЫ\n"
            "━━━━━━━━━━━━━━━━━━\n\n"

            "Обработка PDF, DOCX и TXT "
            "готовится к запуску."
        )

        return

    # HISTORY

    if text == "🕘 История":

        history = get_history(user_id)

        if not history:

            bot.send_message(
                chat_id,
                "🕘 История пока пуста."
            )

            return

        result = (
            "🕘 ИСТОРИЯ СООБЩЕНИЙ\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
        )

        for item in history[-8:]:

            role = (
                "👤 Ты"
                if item["role"] == "user"
                else "✦ LUMO"
            )

            result += (
                f"{role}:\n"
                f"{item['content'][:450]}\n\n"
            )

        bot.send_message(
            chat_id,
            result[:4000]
        )

        return

    # SETTINGS

    if text == "⚙️ Настройки":

        keyboard = types.InlineKeyboardMarkup()

        keyboard.add(
            types.InlineKeyboardButton(
                "🗑 Очистить историю",
                callback_data="clear_history"
            )
        )

        bot.send_message(
            chat_id,

            "⚙️ НАСТРОЙКИ LUMO AI\n"
            "━━━━━━━━━━━━━━━━━━\n\n"

            "Здесь ты можешь управлять "
            "историей своих сообщений.",

            reply_markup=keyboard
        )

        return

    # PREMIUM

    if text in ["💎 LUMO PREMIUM", "👑 Моя подписка"]:

        bot.send_message(
            chat_id,

            "💎 LUMO PREMIUM\n"
            "━━━━━━━━━━━━━━━━━━\n\n"

            "Открой больше возможностей LUMO AI.\n\n"

            "✦ PLUS — расширенные возможности\n"
            "✦ PRO — максимальные возможности\n\n"

            "Система подписок и оплаты "
            "находится в разработке."
        )

        return

    # BONUSES

    if text == "🎁 Бонусы и промокоды":

        bot.send_message(
            chat_id,

            "🎁 БОНУСЫ И ПРОМОКОДЫ\n"
            "━━━━━━━━━━━━━━━━━━\n\n"

            "Следи за обновлениями LUMO AI.\n\n"

            "Система бонусов и промокодов "
            "появится совсем скоро."
        )

        return

    # PROFILE

    if text == "👤 Личный кабинет":

        count = get_message_count(user_id)

        username = (
            "@" + message.from_user.username
            if message.from_user.username
            else "Не указан"
        )

        bot.send_message(
            chat_id,

            "👤 ЛИЧНЫЙ КАБИНЕТ\n"
            "━━━━━━━━━━━━━━━━━━\n\n"

            f"ID: {user_id}\n"
            f"Username: {username}\n\n"

            "💎 Тариф: FREE\n"
            f"💬 Сообщений: {count}\n\n"

            "✦ Добро пожаловать в LUMO AI."
        )

        return

    # HELP

    if text == "❔ Помощь":

        help_command(message)

        return

    # COMMANDS

    if text.startswith("/"):

        return

    # AI RESPONSE

    thinking, stop_event, thread = create_thinking_message(
        chat_id,
        "chat"
    )

    try:

        answer = ask_ai(user_id, text)

        finish_animation(
            chat_id,
            thinking,
            stop_event,
            thread,
            answer
        )

    except Exception:

        logging.exception("AI chat error")

        finish_animation(
            chat_id,
            thinking,
            stop_event,
            thread,

            "Не удалось получить ответ.\n\n"
            "Попробуй ещё раз немного позже."
        )


# ==========================================
# PHOTO ANALYSIS
# ==========================================

@bot.message_handler(content_types=["photo"])
def photo_handler(message):

    chat_id = message.chat.id
    user_id = message.from_user.id

    thinking, stop_event, thread = create_thinking_message(
        chat_id,
        "photo"
    )

    try:

        file_info = bot.get_file(
            message.photo[-1].file_id
        )

        downloaded = bot.download_file(
            file_info.file_path
        )

        encoded = base64.b64encode(
            downloaded
        ).decode("utf-8")

        response = ai.responses.create(

            model=MODEL,

            instructions=SYSTEM_PROMPT,

            input=[{
                "role": "user",

                "content": [

                    {
                        "type": "input_text",
                        "text": (
                            message.caption
                            or "Проанализируй эту фотографию."
                        )
                    },

                    {
                        "type": "input_image",

                        "image_url": (
                            f"data:image/jpeg;base64,{encoded}"
                        )
                    }

                ]
            }]
        )

        answer = (
            response.output_text
            or "Не удалось проанализировать фотографию."
        )

        save_message(
            user_id,
            "user",
            message.caption or "[Фотография]"
        )

        save_message(
            user_id,
            "assistant",
            answer
        )

        finish_animation(
            chat_id,
            thinking,
            stop_event,
            thread,
            answer
        )

    except Exception:

        logging.exception("Photo analysis error")

        finish_animation(
            chat_id,
            thinking,
            stop_event,
            thread,

            "Не удалось обработать фотографию.\n\n"
            "Попробуй отправить её ещё раз."
        )


# ==========================================
# DOCUMENT HANDLER
# ==========================================

@bot.message_handler(content_types=["document"])
def document_handler(message):

    bot.send_message(
        message.chat.id,

        "📄 LUMO AI получил твой документ.\n\n"

        "Полноценная обработка документов "
        "будет подключена в следующем обновлении."
    )


# ==========================================
# CALLBACKS
# ==========================================

@bot.callback_query_handler(func=lambda call: True)
def callbacks(call):

    if call.data == "clear_history":

        clear_history(call.from_user.id)

        bot.answer_callback_query(
            call.id,
            "История очищена!"
        )

        bot.send_message(
            call.message.chat.id,

            "🗑 ИСТОРИЯ ОЧИЩЕНА\n\n"
            "Все сохранённые сообщения удалены."
        )


# ==========================================
# RUN
# ==========================================

if __name__ == "__main__":

    print("━━━━━━━━━━━━━━━━━━━━━━━━")
    print("✦ LUMO AI")
    print("Intelligence without limits.")
    print("Bot is running...")
    print("━━━━━━━━━━━━━━━━━━━━━━━━")

    bot.infinity_polling(
        skip_pending=True,
        timeout=30,
        long_polling_timeout=30
    )
