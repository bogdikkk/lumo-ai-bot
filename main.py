import os
import sqlite3
import logging
import base64
import telebot

from telebot import types
from openai import OpenAI

# =========================
# LUMO AI
# =========================

BOT_TOKEN = os.getenv("BOT_TOKEN")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")

if not BOT_TOKEN:
    raise RuntimeError("Не найден BOT_TOKEN")

if not OPENAI_API_KEY:
    raise RuntimeError("Не найден OPENAI_API_KEY")

bot = telebot.TeleBot(BOT_TOKEN)
ai = OpenAI(api_key=OPENAI_API_KEY)

logging.basicConfig(level=logging.INFO)

SYSTEM_PROMPT = """
Ты LUMO AI — умный, вежливый и современный ИИ-помощник.
Отвечай на русском языке, если пользователь не просит другой язык.
Давай точные, полезные и понятные ответы.
Помогай с учёбой, математикой, программированием,
творчеством, анализом информации и повседневными задачами.
Если не знаешь ответ — честно скажи об этом.
"""

# =========================
# DATABASE
# =========================

db = sqlite3.connect("lumo.db", check_same_thread=False)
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
    cursor.execute(
        "INSERT INTO messages (user_id, role, content) VALUES (?, ?, ?)",
        (user_id, role, content)
    )
    db.commit()


def get_history(user_id):
    cursor.execute(
        "SELECT role, content FROM messages WHERE user_id = ? ORDER BY id DESC LIMIT 12",
        (user_id,)
    )

    rows = cursor.fetchall()
    rows.reverse()

    return [
        {"role": role, "content": content}
        for role, content in rows
    ]


def clear_history(user_id):
    cursor.execute(
        "DELETE FROM messages WHERE user_id = ?",
        (user_id,)
    )
    db.commit()


# =========================
# MENU
# =========================

def main_menu():
    keyboard = types.ReplyKeyboardMarkup(resize_keyboard=True)

    keyboard.row("💬 Общаться с LUMO")
    keyboard.row("🎨 Создать изображение", "🖼 Анализ фото")
    keyboard.row("📄 Документы", "🕘 История")
    keyboard.row("👑 Моя подписка", "⚙️ Настройки")
    keyboard.row("❔ Помощь")

    return keyboard


# =========================
# START
# =========================

@bot.message_handler(commands=["start"])
def start(message):
    bot.send_message(
        message.chat.id,
        "✦ Добро пожаловать в LUMO AI!\n\n"
        "Intelligence without limits.\n\n"
        "Я твой персональный ИИ-помощник. "
        "Задавай вопросы, отправляй фотографии и получай ответы.",
        reply_markup=main_menu()
    )


@bot.message_handler(commands=["help"])
def help_command(message):
    bot.send_message(
        message.chat.id,
        "❔ Помощь LUMO AI\n\n"
        "💬 Общение с ИИ\n"
        "🖼 Анализ фотографий\n"
        "🕘 История сообщений\n"
        "⚙️ Настройки\n\n"
        "Поддержка: @lumoaisupport"
    )


# =========================
# AI CHAT
# =========================

def ask_ai(user_id, question):
    history = get_history(user_id)

    response = ai.responses.create(
        model=MODEL,
        instructions=SYSTEM_PROMPT,
        input=history + [
            {"role": "user", "content": question}
        ]
    )

    answer = response.output_text

    if not answer:
        answer = "Не удалось сформировать ответ."

    save_message(user_id, "user", question)
    save_message(user_id, "assistant", answer)

    return answer


# =========================
# TEXT HANDLER
# =========================

@bot.message_handler(content_types=["text"])
def text_handler(message):
    user_id = message.from_user.id
    text = message.text.strip()

    if text == "💬 Общаться с LUMO":
        bot.send_message(
            message.chat.id,
            "✦ Напиши свой вопрос. Я готов помочь!"
        )
        return

    if text == "🖼 Анализ фото":
        bot.send_message(
            message.chat.id,
            "Отправь фотографию, и я её проанализирую."
        )
        return

    if text == "🎨 Создать изображение":
        bot.send_message(
            message.chat.id,
            "🎨 Генерация изображений пока находится в разработке."
        )
        return

    if text == "📄 Документы":
        bot.send_message(
            message.chat.id,
            "📄 Обработка документов пока находится в разработке."
        )
        return

    if text == "🕘 История":
        history = get_history(user_id)

        if not history:
            bot.send_message(message.chat.id, "История пока пуста.")
            return

        result = "🕘 Последние сообщения:\n\n"

        for item in history[-8:]:
            role = "Ты" if item["role"] == "user" else "LUMO"
            result += f"{role}: {item['content'][:500]}\n\n"

        bot.send_message(message.chat.id, result[:4000])
        return

    if text == "⚙️ Настройки":
        keyboard = types.InlineKeyboardMarkup()
        keyboard.add(
            types.InlineKeyboardButton(
                "🗑 Очистить историю",
                callback_data="clear_history"
            )
        )

        bot.send_message(
            message.chat.id,
            "⚙️ Настройки LUMO AI",
            reply_markup=keyboard
        )
        return

    if text == "👑 Моя подписка":
        bot.send_message(
            message.chat.id,
            "👑 Твой тариф: FREE\n\n"
            "Платные подписки появятся позже."
        )
        return

    if text == "❔ Помощь":
        help_command(message)
        return

    if text.startswith("/"):
        return

    thinking = bot.send_message(
        message.chat.id,
        "✦ LUMO AI думает..."
    )

    try:
        answer = ask_ai(user_id, text)

        bot.edit_message_text(
            answer[:4000],
            message.chat.id,
            thinking.message_id
        )

    except Exception:
        logging.exception("AI error")

        bot.edit_message_text(
            "Не удалось получить ответ. Попробуй ещё раз немного позже.",
            message.chat.id,
            thinking.message_id
        )


# =========================
# PHOTO ANALYSIS
# =========================

@bot.message_handler(content_types=["photo"])
def photo_handler(message):
    thinking = bot.send_message(
        message.chat.id,
        "✦ LUMO AI анализирует фотографию..."
    )

    try:
        file_info = bot.get_file(message.photo[-1].file_id)
        downloaded = bot.download_file(file_info.file_path)

        encoded = base64.b64encode(downloaded).decode("utf-8")

        response = ai.responses.create(
            model=MODEL,
            instructions=SYSTEM_PROMPT,
            input=[{
                "role": "user",
                "content": [
                    {
                        "type": "input_text",
                        "text": message.caption or "Проанализируй эту фотографию."
                    },
                    {
                        "type": "input_image",
                        "image_url": f"data:image/jpeg;base64,{encoded}"
                    }
                ]
            }]
        )

        answer = response.output_text or "Не удалось проанализировать фотографию."

        bot.edit_message_text(
            answer[:4000],
            message.chat.id,
            thinking.message_id
        )

    except Exception:
        logging.exception("Photo error")

        bot.edit_message_text(
            "Не удалось обработать фотографию. Попробуй ещё раз.",
            message.chat.id,
            thinking.message_id
        )


# =========================
# BUTTON CALLBACKS
# =========================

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
            "🗑 История сообщений успешно очищена."
        )


# =========================
# RUN
# =========================

print("LUMO AI запущен!")

bot.infinity_polling(
    skip_pending=True,
    timeout=30,
    long_polling_timeout=30
)
