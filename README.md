# Telegram Image Bot

A simple Telegram bot with a persistent bottom keyboard containing **/Image** and **/Delete**.

## Features

- `/start` shows the welcome message and bottom reply keyboard.
- `/image` sends a random public image URL from `images.txt`.
- `/delete` asks for one confirmation, then deletes images the bot has sent in the current chat.
- Works in private chats and groups.
- The person who started a deletion is the only person who can confirm it.
- No timer and no settings menu.

## Setup

1. Create a bot with Telegram's official **@BotFather** and copy its token.
2. Add public, direct image URLs to `images.txt`, one URL per line.
3. Install Python 3.10 or newer.
4. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

5. Set the environment variable `BOT_TOKEN` to your bot token.
6. Start the bot:

   ```bash
   python main.py
   ```

## Deploy on Render

1. Upload this project to a GitHub repository.
2. In Render, create a **Background Worker** from that repository.
3. Build command: `pip install -r requirements.txt`
4. Start command: `python main.py`
5. Add environment variable `BOT_TOKEN` with your bot token.
6. Add a persistent disk mounted at `/opt/render/project/src/data`.
7. Set `DB_PATH` to `/opt/render/project/src/data/bot_data.sqlite3`.

The included `render.yaml` describes this worker and disk. Review the disk/plan options available in your Render account before deploying.

## Important notes

- The bot needs to be running continuously for polling. A Render Background Worker is suitable; a Vercel serverless function by itself is not.
- Image URLs must be publicly reachable direct image URLs (for example, ending in `.jpg`, `.png`, or `.webp`). Some image-hosting pages are not direct image URLs.
- The bot can normally delete its own messages in chats. Telegram may reject deletion of very old messages or messages already deleted.
- The bot tracks only images it sends after this version is running. It cannot delete older images sent before deployment.
- Keep `BOT_TOKEN` secret. Never commit it to GitHub.
