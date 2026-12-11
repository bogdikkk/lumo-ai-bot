import os
import sqlite3
import logging
import base64
from io import BytesIO
import telebot
import threading
import time

from telebot import types, util
from openai import APIError, OpenAI

# ==========================================
# LUMO AI — CONFIGURATION
# ==========================================

BOT_TOKEN = os.getenv("BOT_TOKEN")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
CHAT_MODEL = os.getenv("OPENAI_MODEL", "gpt-6.1-terra")
IMAGE_MODEL = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-2.6-flare")
IMAGE_PROMPT_TTL = 10 * 60
image_requests = {}
image_requests_lock = threading.Lock()
# Не занимать обе очереди обработчиков Telegram долгой генерацией.
image_worker = threading.Lock()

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

    cancel_image_request(message.chat.id, message.from_user.id)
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
        "Нажми «🎨 Создать изображение» и опиши, что нарисовать.\n\n"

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
        model=CHAT_MODEL,
        timeout=45,
        **({"reasoning": {"effort": "low"}} if CHAT_MODEL == "gpt-6.1-terra" else {}),

        instructions=SYSTEM_PROMPT,

        input=history + [
            {
                "role": "user",
                "content": question
            }
        ]
    )

    answer = (response.output_text or "").strip()

    if not answer:
        answer = "Не удалось сформировать ответ."

    save_message(user_id, "user", question)
    save_message(user_id, "assistant", answer)

    return answer


# ==========================================
# IMAGE GENERATION
# ==========================================


def request_image_prompt(chat_id, user_id):
    with image_requests_lock:
        now = time.monotonic()
        for key, deadline in list(image_requests.items()):
            if deadline <= now:
                del image_requests[key]
        image_requests[chat_id, user_id] = now + IMAGE_PROMPT_TTL


def cancel_image_request(chat_id, user_id):
    with image_requests_lock:
        return image_requests.pop((chat_id, user_id), None) is not None


@bot.message_handler(commands=["cancel"])
def cancel_image_command(message):
    if cancel_image_request(message.chat.id, message.from_user.id):
        bot.send_message(message.chat.id, "✦ Создание изображения отменено.")


def log_api_error(action, exc):
    logging.warning(
        "%s: %s (status=%s, code=%s, request_id=%s)",
        action,
        type(exc).__name__,
        getattr(exc, "status_code", None),
        getattr(exc, "code", None),
        getattr(exc, "request_id", None),
    )


def generate_image(chat_id, prompt):
    try:
        status = bot.send_message(chat_id, "✦ LUMO AI создаёт изображение...")
        try:
            response = ai.with_options(max_retries=0).images.generate(
                model=IMAGE_MODEL,
                prompt=prompt,
                n=1,
                size="1024x1024",
                quality="low",
                output_format="png",
                timeout=150,
            )
            if not response.data or not response.data[0].b64_json:
                raise ValueError("Image API returned no image")
            with BytesIO(base64.b64decode(response.data[0].b64_json, validate=True)) as image:
                image.name = "lumo.png"
                bot.send_photo(chat_id, image)
        except APIError as exc:
            log_api_error("Image generation", exc)
            if exc.code in {"content_policy_violation", "moderation_blocked"}:
                result = "Не удалось создать изображение по этому описанию. Попробуй другое."
            else:
                result = "Не удалось создать изображение. Нажми кнопку ещё раз и повтори запрос позже."
            bot.edit_message_text(result, chat_id, status.message_id)
        except Exception:
            logging.exception("Image generation error")
            bot.edit_message_text(
                "Не удалось создать изображение. Попробуй ещё раз немного позже.",
                chat_id,
                status.message_id,
            )
        else:
            try:
                bot.delete_message(chat_id, status.message_id)
            except Exception:
                logging.warning("Could not remove image progress message")
    finally:
        image_worker.release()


def handle_image_prompt(chat_id, user_id, text):
    key = (chat_id, user_id)
    with image_requests_lock:
        deadline = image_requests.get(key)
        if deadline is None:
            return False
        if deadline <= time.monotonic():
            del image_requests[key]
            return False
        if not text:
            return True
        available = image_worker.acquire(blocking=False)
        if available:
            del image_requests[key]
    if available:
        generate_image(chat_id, text)
    else:
        bot.send_message(chat_id, "✦ LUMO AI уже рисует. Попробуй отправить описание ещё раз чуть позже.")
    return True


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

        cancel_image_request(chat_id, user_id)
        bot.send_message(
            chat_id,
            "✦ LUMO AI готов к работе.\n\n"
            "Напиши свой вопрос."
        )

        return

    # PHOTO

    if text == "🖼 Анализ фото":

        cancel_image_request(chat_id, user_id)
        bot.send_message(
            chat_id,
            "✦ Отправь фотографию.\n\n"
            "Я изучу изображение и отвечу на твои вопросы."
        )

        return

    # IMAGE GENERATION

    if text == "🎨 Создать изображение":

        request_image_prompt(chat_id, user_id)
        bot.send_message(
            chat_id,

            "🎨 СОЗДАНИЕ ИЗОБРАЖЕНИЙ\n"
            "━━━━━━━━━━━━━━━━━━\n\n"

            "Опиши, что нарисовать. Отмена: /cancel."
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

    if text.startswith("/") or not text:

        return

    if handle_image_prompt(chat_id, user_id, text):
        return

    # AI RESPONSE

    thinking, stop_event, thread = create_thinking_message(
        chat_id,
        "chat"
    )

    try:
        answer = ask_ai(user_id, text)
    except APIError as exc:
        log_api_error("AI chat", exc)
        answer = "Не удалось получить ответ.\n\nПопробуй ещё раз немного позже."
    except Exception:
        logging.exception("AI chat error")
        answer = "Не удалось получить ответ.\n\nПопробуй ещё раз немного позже."

    # 2 000 символов умещаются даже при подсчёте Telegram в UTF-16.
    parts = [part for part in util.smart_split(answer, 2000) if part.strip()]
    finish_animation(chat_id, thinking, stop_event, thread, parts[0])
    for part in parts[1:]:
        bot.send_message(chat_id, part)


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
    # Проверка запускается вручную только на ветке lumo-deployment-smoke.
    # Не запускает polling и не посылает сообщений пользователям.
    import struct
    from types import SimpleNamespace
    from unittest.mock import patch

    stage = "telegram_identity"
    try:
        profile = bot.get_me()
        if profile.username.lower() != "lumoai_assistant_bot":
            raise RuntimeError("Wrong bot username")
        if bot.get_webhook_info().url:
            raise RuntimeError("Telegram webhook conflicts with polling")
        print("OK: Telegram token belongs to @LumoAI_assistant_bot, no webhook", flush=True)

        stage = "openai_text"
        answer = ask_ai(-1, "Сколько будет два плюс два? Ответь только цифрой.")
        if "4" not in answer:
            raise RuntimeError("No valid text answer")
        print("OK: actual text response returned by OpenAI", flush=True)

        stage = "openai_image"
        def inspect_photo(chat_id, data):
            prefix = data.read(24)
            if prefix[:8] != bytes.fromhex("89504e470d0a1a0a") or len(prefix) != 24:
                raise ValueError("Invalid PNG header")
            if struct.unpack(">II", prefix[16:24]) != (1024, 1024):
                raise ValueError("Unexpected PNG size")

        with patch.object(bot, "send_message", return_value=SimpleNamespace(message_id=7)), \
             patch.object(bot, "edit_message_text") as report_error, \
             patch.object(bot, "send_photo", side_effect=inspect_photo) as photo, \
             patch.object(bot, "delete_message") as cleared:
            request_image_prompt(-1, -1)
            if not handle_image_prompt(-1, -1, "One red ball on white paper, simple drawing."):
                raise RuntimeError("Image request was not handled")
            photo.assert_called_once()
            report_error.assert_not_called()
            cleared.assert_called_once()
        print("OK: actual OpenAI PNG accepted by the image handler", flush=True)
    except Exception as exc:
        print(f"FAIL: {stage}; {type(exc).__name__}; HTTP {getattr(exc, 'status_code', None)}; "
              f"code={getattr(exc, 'code', None)}", flush=True)
        raise SystemExit(1) from None
