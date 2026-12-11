import os
import sqlite3
import logging
import base64
import mimetypes

import telebot
from telebot import types
from openai import OpenAI

# ==============================
# LUMO AI — CONFIGURATION
# ==============================

BOT_TOKEN = os.getenv("BOT_TOKEN")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is missing")

bot = telebot.TeleBot(BOT_TOKEN)
ai = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("LUMO")

DB_NAME = "lumo_database.db"

SYSTEM_PROMPT = """
Ты — LUMO AI, интеллектуальный персональный помощник.

Твоя задача:
- Давать точные и полезные ответы.
- Объяснять сложные вещи простым языком.
- Помогать с учебой, работой и творчеством.
- Генерировать идеи и тексты.
- Отвечать дружелюбно, профессионально и понятно.
- Не выдумывать факты.
- Отвечать на языке пользователя.

Твое название — LUMO AI.
Твой слоган — Intelligence without limits.
"""

WELCOME = """
✦ <b>ДОБРО ПОЖАЛОВАТЬ В LUMO AI</b>

Твой персональный искусственный интеллект. ⚡

<b>Возможности LUMO:</b>

💬 Умное общение
🎨 Генерация изображений
🖼 Анализ фотографий
📄 Работа с документами
🧠 Помощь с задачами и идеями

━━━━━━━━━━━━━━━━━━

Выбери нужную функцию в меню.

<b>LUMO AI</b>
<i>Intelligence without limits.</i>
"""

# ==============================
# DATABASE
# ==============================

def init_database():
    with sqlite3.connect(DB_NAME) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

def register_user(message):
    with sqlite3.connect(DB_NAME) as db:
        db.execute("""
            INSERT OR IGNORE INTO users
            (user_id, username, first_name)
            VALUES (?, ?, ?)
        """, (
            message.from_user.id,
            message.from_user.username,
            message.from_user.first_name
        ))

def save_message(user_id, role, content):
    with sqlite3.connect(DB_NAME) as db:
        db.execute("""
            INSERT INTO messages (user_id, role, content)
            VALUES (?, ?, ?)
        """, (user_id, role, content))

def get_history(user_id):
    with sqlite3.connect(DB_NAME) as db:
        rows = db.execute("""
            SELECT role, content
            FROM messages
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT 12
        """, (user_id,)).fetchall()

    return [
        {"role": role, "content": content}
        for role, content in reversed(rows)
    ]

def clear_history(user_id):
    with sqlite3.connect(DB_NAME) as db:
        db.execute(
            "DELETE FROM messages WHERE user_id = ?",
            (user_id,)
        )

# ==============================
# MAIN MENU
# ==============================

def main_menu():
    keyboard = types.ReplyKeyboardMarkup(
        resize_keyboard=True,
        row_width=2
    )

    keyboard.add(
        types.KeyboardButton("💬 Общаться с LUMO"),
        types.KeyboardButton("🎨 Создать изображение")
    )

    keyboard.add(
        types.KeyboardButton("🖼 Анализ фото"),
        types.KeyboardButton("📄 Документы")
    )

    keyboard.add(
        types.KeyboardButton("🕘 История"),
        types.KeyboardButton("⚙️ Настройки")
    )

    keyboard.add(
        types.KeyboardButton("❔ Помощь")
    )

    return keyboard

# ==============================
# START
# ==============================

@bot.message_handler(commands=["start"])
def start(message):
    register_user(message)

    bot.send_message(
        message.chat.id,
        WELCOME,
        parse_mode="HTML",
        reply_markup=main_menu()
    )

# ==============================
# HELP
# ==============================

@bot.message_handler(commands=["help"])
def help_command(message):
    text = """
✦ <b>ЦЕНТР ПОМОЩИ LUMO AI</b>

💬 /chat — общение с ИИ
🎨 /image — генерация изображений
🖼 /analyze — анализ фотографий
📄 /documents — документы
🕘 /history — история диалогов
⚙️ /settings — настройки
🗑 /clear — очистить историю

<i>Intelligence without limits.</i>
"""

    bot.send_message(
        message.chat.id,
        text,
        parse_mode="HTML"
    )

# ==============================
# AI CHAT
# ==============================

def ask_ai(user_id, question):
    if not ai:
        return "⚠️ ИИ пока не подключён. Необходимо добавить OPENAI_API_KEY."

    history = get_history(user_id)

    history.append({
        "role": "user",
        "content": question
    })

    response = ai.responses.create(
        model=MODEL,
        instructions=SYSTEM_PROMPT,
        input=history
    )

    answer = response.output_text.strip()

    if not answer:
        return "Не удалось получить ответ. Попробуй ещё раз."

    save_message(user_id, "user", question)
    save_message(user_id, "assistant", answer)

    return answer

@bot.message_handler(commands=["chat"])
def chat_command(message):
    bot.send_message(
        message.chat.id,
        "💬 <b>Режим LUMO AI активирован.</b>\n\nПросто напиши свой вопрос.",
        parse_mode="HTML"
    )

# ==============================
# HISTORY
# ==============================

@bot.message_handler(commands=["history"])
def history_command(message):
    history = get_history(message.from_user.id)

    if not history:
        bot.send_message(
            message.chat.id,
            "🕘 История пока пуста."
        )
        return

    text = "🕘 <b>Последние сообщения:</b>\n\n"

    for item in history[-8:]:
        name = "Ты" if item["role"] == "user" else "LUMO"
        text += f"<b>{name}:</b> {item['content'][:300]}\n\n"

    bot.send_message(
        message.chat.id,
        text,
        parse_mode="HTML"
    )

@bot.message_handler(commands=["clear"])
def clear_command(message):
    clear_history(message.from_user.id)

    bot.send_message(
        message.chat.id,
        "🗑 История диалога очищена."
    )

# ==============================
# SETTINGS
# ==============================

@bot.message_handler(commands=["settings"])
def settings_command(message):
    bot.send_message(
        message.chat.id,
        """
⚙️ <b>НАСТРОЙКИ LUMO AI</b>

🧠 История диалогов сохраняется автоматически.
💬 Контекст последних сообщений используется для ответов.
🗑 /clear — удалить историю переписки.

Другие настройки появятся в следующих версиях.
""",
        parse_mode="HTML"
    )

# ==============================
# IMAGE GENERATION
# ==============================

@bot.message_handler(commands=["image"])
def image_command(message):
    bot.send_message(
        message.chat.id,
        "🎨 <b>Генерация изображений</b>\n\n"
        "Раздел подготовлен. Следующим этапом подключим "
        "генерацию изображений.",
        parse_mode="HTML"
    )

# ==============================
# PHOTO ANALYSIS
# ==============================

@bot.message_handler(commands=["analyze"])
def analyze_command(message):
    bot.send_message(
        message.chat.id,
        "🖼 Отправь фотографию с подписью или без неё — я попробую её проанализировать."
    )

@bot.message_handler(content_types=["photo"])
def analyze_photo(message):
    if not ai:
        bot.reply_to(
            message,
            "⚠️ Для анализа фотографий сначала нужно подключить OPENAI_API_KEY."
        )
        return

    status = bot.reply_to(message, "🖼 Анализирую изображение...")

    try:
        photo = message.photo[-1]
        file_info = bot.get_file(photo.file_id)
        image_bytes = bot.download_file(file_info.file_path)

        encoded = base64.b64encode(image_bytes).decode("utf-8")

        mime = mimetypes.guess_type(file_info.file_path)[0]
        if not mime:
            mime = "image/jpeg"

        prompt = message.caption or "Подробно опиши, что изображено на фотографии."

        response = ai.responses.create(
            model=MODEL,
            instructions=SYSTEM_PROMPT,
            input=[{
                "role": "user",
                "content": [
                    {"type": "input_text", "text": prompt},
                    {
                        "type": "input_image",
                        "image_url": f"data:{mime};base64,{encoded}"
                    }
                ]
            }]
        )

        answer = response.output_text.strip()

        bot.edit_message_text(
            answer[:4000] or "Не удалось проанализировать фото.",
            message.chat.id,
            status.message_id
        )

    except Exception:
        logger.exception("Photo analysis error")
        bot.edit_message_text(
            "Не удалось обработать фотографию. Попробуй ещё раз.",
            message.chat.id,
            status.message_id
        )

# ==============================
# DOCUMENTS
# ==============================

@bot.message_handler(commands=["documents"])
def documents_command(message):
    bot.send_message(
        message.chat.id,
        "📄 Раздел документов подготовлен. Поддержку PDF и DOCX добавим следующим этапом."
    )

# ==============================
# BUTTONS
# ==============================

@bot.message_handler(func=lambda m: m.text == "💬 Общаться с LUMO")
def chat_button(message):
    bot.send_message(
        message.chat.id,
        "💬 Напиши свой вопрос — я отвечу."
    )

@bot.message_handler(func=lambda m: m.text == "🎨 Создать изображение")
def image_button(message):
    image_command(message)

@bot.message_handler(func=lambda m: m.text == "🖼 Анализ фото")
def analyze_button(message):
    analyze_command(message)

@bot.message_handler(func=lambda m: m.text == "📄 Документы")
def documents_button(message):
    documents_command(message)

@bot.message_handler(func=lambda m: m.text == "🕘 История")
def history_button(message):
    history_command(message)

@bot.message_handler(func=lambda m: m.text == "⚙️ Настройки")
def settings_button(message):
    settings_command(message)

@bot.message_handler(func=lambda m: m.text == "❔ Помощь")
def help_button(message):
    help_command(message)

# ==============================
# TEXT MESSAGES
# ==============================

@bot.message_handler(content_types=["text"])
def text_handler(message):
    if message.text.startswith("/"):
        return

    if message.text in [
        "💬 Общаться с LUMO",
        "🎨 Создать изображение",
        "🖼 Анализ фото",
        "📄 Документы",
        "🕘 История",
        "⚙️ Настройки",
        "❔ Помощь"
    ]:
        return

    status = bot.reply_to(message, "✦ LUMO AI думает...")

    try:
        answer = ask_ai(
            message.from_user.id,
            message.text
        )

        bot.edit_message_text(
            answer[:4000],
            message.chat.id,
            status.message_id
        )

    except Exception:
        logger.exception("AI response error")

        bot.edit_message_text(
            "⚠️ Не удалось получить ответ. Попробуй ещё раз позже.",
            message.chat.id,
            status.message_id
        )

# ==============================
# START APPLICATION
# ==============================

init_database()

logger.info("LUMO AI is starting...")

bot.infinity_polling(
    skip_pending=True,
    timeout=30,
    long_polling_timeout=30
)
