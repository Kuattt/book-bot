import os, dotenv, openai, sqlite3
from openai import OpenAI
from telegram import Update, Bot
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes

dotenv.load_dotenv()
openai.api_key = os.getenv("API_KEY")
BOT_APIKEY = os.getenv("BOT_APIKEY")
client = OpenAI(api_key=openai.api_key)

def get_books(description: str) -> str:
    prompt = f"Подбери 5 книг по описанию: '{description}', с автором, жанром и кратким описанием."

    response = client.chat.completions.create(
        model="gpt-4",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.7
    )

    return response.choices[0].message.content

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Привет! Напиши жанр или описание книги.")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Ищу книги...")
    import asyncio
    books_info = await asyncio.to_thread(get_books, update.message.text)
    await update.message.reply_text(books_info)

app = ApplicationBuilder().token(BOT_APIKEY).build()
app.add_handler(CommandHandler("start", start))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

print("Бот запущен...")
app.run_polling()