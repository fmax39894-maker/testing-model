import json
import os
import random
import re
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler
from pathlib import Path

BOT_TOKEN = os.environ["BOT_TOKEN"]
UPSTASH_URL = os.environ["UPSTASH_REDIS_REST_URL"].rstrip("/")
UPSTASH_TOKEN = os.environ["UPSTASH_REDIS_REST_TOKEN"]
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "")

ROOT = Path(__file__).resolve().parent.parent
IMAGE_FILE = ROOT / "images.txt"
API = f"https://api.telegram.org/bot{BOT_TOKEN}/"


def telegram(method, payload):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        API + method, data=data,
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=25) as response:
        return json.loads(response.read().decode())


def redis(command):
    url = UPSTASH_URL + "/" + "/".join(
        urllib.parse.quote(str(part), safe="") for part in command
    )
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {UPSTASH_TOKEN}"})
    with urllib.request.urlopen(req, timeout=15) as response:
        result = json.loads(response.read().decode())
    if result.get("error"):
        raise RuntimeError(result["error"])
    return result.get("result")


def image_links():
    """Read URLs from plain lines or quoted/comma-separated list-style data."""
    if not IMAGE_FILE.exists():
        return []

    links = []
    seen = set()
    for line in IMAGE_FILE.read_text(encoding="utf-8").splitlines():
        # Ignore full-line comments and remove trailing inline comments.
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        line = line.split(" #", 1)[0]

        # Accept: https://..., "https://...", 'https://...',
        # and list-style entries such as ["https://...", ...].
        for match in re.findall(r"https?://[^\s\"'<>]+", line, flags=re.IGNORECASE):
            url = match.rstrip(",;)]}>")
            if url and url not in seen:
                seen.add(url)
                links.append(url)
    return links


def send_message(chat_id, text, reply_markup=None):
    payload = {"chat_id": chat_id, "text": text}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return telegram("sendMessage", payload)


def remember(chat_id, message_id):
    key = f"imagebot:sent:{chat_id}"
    redis(["LPUSH", key, message_id])
    redis(["LTRIM", key, 0, 999])


def send_image(chat_id):
    links = image_links()
    if not links:
        send_message(chat_id, "No image links found. Add direct image URLs to images.txt.")
        return
    for url in random.sample(links, min(6, len(links))):
        try:
            result = telegram("sendPhoto", {"chat_id": chat_id, "photo": url})
            message_id = result["result"]["message_id"]
            remember(chat_id, message_id)
            return
        except Exception:
            continue
    send_message(chat_id, "I couldn't send an image. Please check that your links are public direct image URLs.")


def ask_delete(chat_id, user_id):
    ids = redis(["LRANGE", f"imagebot:sent:{chat_id}", 0, 999]) or []
    if not ids:
        send_message(chat_id, "There are no tracked images from this bot in this chat.")
        return
    markup = {
        "inline_keyboard": [[
            {"text": "Yes, delete images", "callback_data": f"yes|{user_id}|{chat_id}"},
            {"text": "Cancel", "callback_data": f"no|{user_id}|{chat_id}"}
        ]]
    }
    send_message(chat_id, f"Delete the {len(ids)} image(s) sent by this bot in this chat?", markup)


def handle_callback(query):
    data = query.get("data", "")
    try:
        action, owner, chat_id = data.split("|")
        owner, chat_id = int(owner), int(chat_id)
    except Exception:
        telegram("answerCallbackQuery", {"callback_query_id": query["id"], "text": "Invalid confirmation."})
        return

    if query["from"]["id"] != owner:
        telegram("answerCallbackQuery", {
            "callback_query_id": query["id"],
            "text": "Only the person who requested deletion can confirm.",
            "show_alert": True
        })
        return

    telegram("answerCallbackQuery", {"callback_query_id": query["id"]})
    if action == "no":
        telegram("editMessageText", {
            "chat_id": query["message"]["chat"]["id"],
            "message_id": query["message"]["message_id"],
            "text": "Deletion cancelled. Your images were not deleted."
        })
        return

    key = f"imagebot:sent:{chat_id}"
    ids = redis(["LRANGE", key, 0, 999]) or []
    deleted = 0
    failed = 0
    for message_id in ids:
        try:
            telegram("deleteMessage", {"chat_id": chat_id, "message_id": int(message_id)})
            deleted += 1
        except Exception:
            failed += 1
    redis(["DEL", key])
    text = f"Done. Deleted {deleted} image(s)."
    if failed:
        text += f"\n{failed} could not be deleted (possibly too old or already removed)."
    telegram("editMessageText", {
        "chat_id": query["message"]["chat"]["id"],
        "message_id": query["message"]["message_id"],
        "text": text
    })


def process_update(update):
    if "callback_query" in update:
        handle_callback(update["callback_query"])
        return

    message = update.get("message") or update.get("edited_message")
    if not message or not message.get("text"):
        return
    chat_id = message["chat"]["id"]
    user_id = message["from"]["id"]
    command = message["text"].strip().split()[0].lower().split("@", 1)[0]

    keyboard = {
        "keyboard": [[{"text": "/Image"}, {"text": "/Delete"}]],
        "resize_keyboard": True,
        "is_persistent": True
    }

    if command == "/start":
        send_message(
            chat_id,
            "Welcome to Image Bot! 👋\n\nTap /Image to receive a random image.\nTap /Delete to delete the images this bot has sent in this chat.",
            keyboard
        )
    elif command.startswith("/image"):
        send_image(chat_id)
    elif command.startswith("/delete"):
        ask_delete(chat_id, user_id)


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if WEBHOOK_SECRET:
            supplied = self.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
            if supplied != WEBHOOK_SECRET:
                self.send_response(403)
                self.end_headers()
                return

        length = int(self.headers.get("Content-Length", "0"))
        try:
            update = json.loads(self.rfile.read(length) or b"{}")
            process_update(update)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
        except Exception as exc:
            print("Webhook error:", repr(exc))
            self.send_response(500)
            self.end_headers()
            self.wfile.write(b"error")

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"Telegram Image Bot webhook is running.")
