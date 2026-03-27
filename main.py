import os
import json
import asyncio
import dotenv
from openai import OpenAI
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters
)

# --- CONFIG ---
dotenv.load_dotenv()
client = OpenAI(api_key=os.getenv("API_KEY"))
BOT_APIKEY = os.getenv("BOT_APIKEY")
FAV_FILE = "favorites.json"


# --- STORAGE ---
def load_favorites():
    if not os.path.exists(FAV_FILE):
        return {}
    try:
        with open(FAV_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return {}


def save_favorites(data):
    with open(FAV_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def add_favorite(user_id, book):
    data = load_favorites()
    data.setdefault(str(user_id), [])

    if book not in data[str(user_id)]:
        data[str(user_id)].append(book)

    save_favorites(data)


def remove_favorite(user_id, index):
    data = load_favorites()
    if str(user_id) in data and len(data[str(user_id)]) > index:
        data[str(user_id)].pop(index)
        save_favorites(data)


# --- CLEAN JSON ---
def clean_json(text: str):
    text = text.strip()

    if text.startswith("```"):
        text = text.split("```")[1]

    text = text.replace("json", "", 1)

    return text.strip()


def parse_books(content: str):
    try:
        data = json.loads(content)

        # 🔥 ключевая фиксация
        if isinstance(data, dict) and "books" in data:
            return data["books"]

        return data

    except:
        try:
            cleaned = clean_json(content)
            data = json.loads(cleaned)

            if isinstance(data, dict) and "books" in data:
                return data["books"]

            return data
        except:
            return []


# --- GPT ---
def get_books(description: str):
    prompt = f"""
Дай 5 книг по описанию: {description}

Ответ JSON:
или массив []
или объект {{ "books": [] }}
"""

    try:
        print("Запрос:", description)

        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            timeout=15
        )

        content = response.choices[0].message.content
        print("RAW:", content)

        books = parse_books(content)
        print("PARSED:", books)

        return books

    except Exception as e:
        print("GPT ERROR:", e)
        return []


# --- SEND BOOK ---
async def send_book(update, context, book, index=None):
    message = update.message or update.callback_query.message

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("💖 Нравится", callback_data=f"like_{index}")]
    ])

    text = f"""
📖 {book.get('title', 'Нет названия')}
👤 {book.get('author', 'Неизвестно')}

{book.get('description', '')}
"""

    context.user_data[f"book_{index}"] = book

    try:
        if book.get("image"):
            await message.reply_photo(
                photo=book["image"],
                caption=text,
                reply_markup=keyboard
            )
        else:
            await message.reply_text(text, reply_markup=keyboard)
    except:
        await message.reply_text(text, reply_markup=keyboard)


# --- COMMANDS ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("""
📚 Я твой помощник по книгам!

/search — поиск  
/popular — популярные  
/favorites — избранное  
/recommendation — рекомендации  
""")


async def search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("✍️ Напиши описание книги")


async def popular(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔥 Загружаю популярные...")

    books = await asyncio.to_thread(get_books, "популярные книги 2025")

    if not books:
        await update.message.reply_text("❌ Ошибка загрузки")
        return

    for i, book in enumerate(books):
        await send_book(update, context, book, i)


async def favorites(update: Update, context: ContextTypes.DEFAULT_TYPE):
    data = load_favorites()
    user_books = data.get(str(update.message.from_user.id), [])

    if not user_books:
        await update.message.reply_text("❌ Нет избранного")
        return

    for i, book in enumerate(user_books):
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("❌ Убрать", callback_data=f"remove_{i}")]
        ])

        await update.message.reply_text(
            f"{book.get('title')} — {book.get('author')}",
            reply_markup=keyboard
        )


async def recommendation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    data = load_favorites()
    user_books = data.get(str(update.message.from_user.id), [])

    if not user_books:
        await popular(update, context)
        return

    titles = ", ".join([b.get("title", "") for b in user_books])

    await update.message.reply_text("🧠 Думаю...")

    books = await asyncio.to_thread(get_books, f"похожие на {titles}")

    for i, book in enumerate(books):
        await send_book(update, context, book, i)


# --- MESSAGE ---
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔎 Ищу...")

    books = await asyncio.to_thread(get_books, update.message.text)

    if not books:
        await update.message.reply_text("❌ Ничего не найдено")
        return

    for i, book in enumerate(books):
        await send_book(update, context, book, i)


# --- CALLBACKS ---
async def handle_like(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    index = int(query.data.split("_")[1])
    book = context.user_data.get(f"book_{index}")

    if not book:
        await query.message.reply_text("Ошибка")
        return

    add_favorite(query.from_user.id, book)
    await query.message.reply_text("💖 Сохранено!")


async def handle_remove(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    index = int(query.data.split("_")[1])
    remove_favorite(query.from_user.id, index)

    await query.edit_message_text("❌ Удалено")


# --- MAIN ---
app = ApplicationBuilder().token(BOT_APIKEY).build()

app.add_handler(CommandHandler("start", start))
app.add_handler(CommandHandler("search", search))
app.add_handler(CommandHandler("popular", popular))
app.add_handler(CommandHandler("favorites", favorites))
app.add_handler(CommandHandler("recommendation", recommendation))

app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

app.add_handler(CallbackQueryHandler(handle_like, pattern="like_"))
app.add_handler(CallbackQueryHandler(handle_remove, pattern="remove_"))

print("Бот запущен...")
app.run_polling()