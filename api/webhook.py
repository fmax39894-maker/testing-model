import json
import os
import random
import re
import urllib.request
from http.server import BaseHTTPRequestHandler
from pathlib import Path

BOT_TOKEN = os.environ["BOT_TOKEN"]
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


def send_image(chat_id):
    links = image_links()
    if not links:
        send_message(chat_id, "No image links found. Add direct image URLs to images.txt.")
        return
    for url in random.sample(links, min(6, len(links))):
        try:
            result = telegram("sendPhoto", {"chat_id": chat_id, "photo": url})
            return
        except Exception:
            continue
    send_message(chat_id, "I couldn't send an image. Please check that your links are public direct image URLs.")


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
        "keyboard": [[{"text": "/Image"}]],
        "resize_keyboard": True,
        "is_persistent": True
    }

    if command == "/start":
        send_message(
            chat_id,
            "Welcome to Image Bot! 👋\n\nTap /Image to receive a random image.",
            keyboard
        )
    elif command.startswith("/image"):
        send_image(chat_id)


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
