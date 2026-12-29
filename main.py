import logging
import os
import random
import sqlite3
from pathlib import Path

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.constants import ChatType
from telegram.error import TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

BOT_TOKEN = os.environ["BOT_TOKEN"]
DB_PATH = os.getenv("DB_PATH", "bot_data.sqlite3")
IMAGE_FILE = Path(os.getenv("IMAGE_FILE", "images.txt"))

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

MAIN_KEYBOARD = ReplyKeyboardMarkup(
    [["/Image", "/Delete"]],
    resize_keyboard=True,
    is_persistent=True,
)


def db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS sent_images (
            chat_id INTEGER NOT NULL,
            message_id INTEGER NOT NULL,
            PRIMARY KEY (chat_id, message_id)
        )
    """)
    conn.commit()
    return conn


def load_image_links():
    if not IMAGE_FILE.exists():
        return []
    links = []
    for line in IMAGE_FILE.read_text(encoding="utf-8").splitlines():
        link = line.strip()
        if link and not link.startswith("#") and link.startswith(("https://", "http://")):
            links.append(link)
    return links


def remember_image(chat_id: int, message_id: int):
    with db_connection() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO sent_images (chat_id, message_id) VALUES (?, ?)",
            (chat_id, message_id),
        )


def get_image_messages(chat_id: int):
    with db_connection() as conn:
        return conn.execute(
            "SELECT message_id FROM sent_images WHERE chat_id = ? ORDER BY message_id",
            (chat_id,),
        ).fetchall()


def forget_image(chat_id: int, message_id: int):
    with db_connection() as conn:
        conn.execute(
            "DELETE FROM sent_images WHERE chat_id = ? AND message_id = ?",
            (chat_id, message_id),
        )


def forget_chat_images(chat_id: int):
    with db_connection() as conn:
        conn.execute("DELETE FROM sent_images WHERE chat_id = ?", (chat_id,))


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "Welcome to Image Bot! 👋\n\n"
        "Tap /Image to receive a random image.\n"
        "Tap /Delete to delete the images this bot has sent in this chat.",
        reply_markup=MAIN_KEYBOARD,
    )


async def send_image(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    links = load_image_links()
    if not links:
        await message.reply_text(
            "No image links found. Add direct image URLs to images.txt, one per line.",
            reply_markup=MAIN_KEYBOARD,
        )
        return

    # Try several links in case a link is unavailable or not a direct image URL.
    candidates = random.sample(links, min(5, len(links)))
    for url in candidates:
        try:
            sent = await message.reply_photo(photo=url, reply_markup=None)
            remember_image(update.effective_chat.id, sent.message_id)
            return
        except TelegramError as exc:
            logger.warning("Could not send image URL %s: %s", url, exc)

    await message.reply_text(
        "I couldn't send an image from the available links. Please check that the links are public, direct image URLs.",
        reply_markup=MAIN_KEYBOARD,
    )


async def ask_delete_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    rows = get_image_messages(chat_id)
    if not rows:
        await update.effective_message.reply_text(
            "There are no images sent by this bot in this chat to delete.",
            reply_markup=MAIN_KEYBOARD,
        )
        return

    requester_id = update.effective_user.id
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("Yes, delete images", callback_data=f"del_yes:{requester_id}:{chat_id}"),
        InlineKeyboardButton("Cancel", callback_data=f"del_no:{requester_id}:{chat_id}"),
    ]])
    await update.effective_message.reply_text(
        f"Delete the {len(rows)} image(s) sent by this bot in this chat?\n"
        "This cannot be undone.",
        reply_markup=keyboard,
    )


async def delete_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    try:
        action, requester_id, chat_id = query.data.split(":")
        requester_id = int(requester_id)
        chat_id = int(chat_id)
    except (ValueError, AttributeError):
        await query.edit_message_text("This confirmation is invalid or has expired.")
        return

    if query.from_user.id != requester_id:
        await query.answer("Only the person who started this deletion can confirm it.", show_alert=True)
        return

    if query.message.chat_id != chat_id:
        await query.edit_message_text("This confirmation is no longer valid.")
        return

    if action == "del_no":
        await query.edit_message_text("Deletion cancelled. Your images were not deleted.")
        return

    rows = get_image_messages(chat_id)
    deleted = 0
    failed = 0
    for (message_id,) in rows:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=message_id)
            deleted += 1
        except TelegramError as exc:
            failed += 1
            logger.info("Could not delete message %s in chat %s: %s", message_id, chat_id, exc)
        finally:
            # Do not keep stale IDs; Telegram may reject old messages or messages already removed.
            forget_image(chat_id, message_id)

    result = f"Done. Deleted {deleted} image(s)."
    if failed:
        result += f"\n{failed} image(s) could not be deleted (they may be too old or already removed)."
    await query.edit_message_text(result)


async def text_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.effective_message.text or "").strip().lower()
    if text == "/image":
        await send_image(update, context)
    elif text == "/delete":
        await ask_delete_confirmation(update, context)


def main():
    # Initialize the database before polling starts.
    db_connection().close()

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("image", send_image))
    app.add_handler(CommandHandler("delete", ask_delete_confirmation))
    app.add_handler(CallbackQueryHandler(delete_confirmation, pattern=r"^del_(yes|no):"))
    app.add_handler(MessageHandler(filters.Regex(r"(?i)^/image$"), send_image))
    app.add_handler(MessageHandler(filters.Regex(r"(?i)^/delete$"), ask_delete_confirmation))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_buttons))

    logger.info("Image Bot is running.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
