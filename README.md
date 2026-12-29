# Telegram Image Bot — Vercel Webhook Edition

This version uses a Telegram webhook and Vercel serverless functions. No always-on server or background worker is needed.

## Features
- `/start` displays a persistent bottom keyboard: `/Image` and `/Delete`.
- `/Image` sends a random image from `images.txt`.
- `/Delete` asks once for confirmation, then deletes the bot's tracked images in the current chat.
- Works in groups and private chats.
- The person who requested deletion is the only person who can confirm.
- No settings and no automatic timer.

## 1. Add image links
Put public direct image URLs in `images.txt`, one per line. Do not put quotes or commas around them.

## 2. Deploy to Vercel
1. Upload all project files and the `api` folder to the root of a GitHub repository.
2. Import that repository into Vercel.
3. Add these Environment Variables in Vercel Project Settings → Environment Variables:
   - `BOT_TOKEN` — token from @BotFather
   - `UPSTASH_REDIS_REST_URL` — Upstash Redis REST URL
   - `UPSTASH_REDIS_REST_TOKEN` — Upstash Redis REST token
   - `WEBHOOK_SECRET` — optional random secret containing letters/numbers/underscore (if set, use the same value in the webhook setup request)
4. Redeploy after adding environment variables.

## 3. Create free/available Upstash Redis database
Vercel functions are stateless, so the bot needs external persistent storage to remember which image message IDs it sent.
1. Create an Upstash Redis database in the Upstash console.
2. Copy its REST URL and REST token into the Vercel environment variables above.
3. Redeploy.

## 4. Set Telegram webhook
After deployment, copy your Vercel domain, e.g. `https://YOUR-PROJECT.vercel.app`.

Open this URL in a browser, replacing values:
`https://api.telegram.org/botYOUR_BOT_TOKEN/setWebhook?url=https://YOUR-PROJECT.vercel.app/api/webhook`

If you set `WEBHOOK_SECRET`, use this URL instead (URL-encode the secret if it contains special characters):
`https://api.telegram.org/botYOUR_BOT_TOKEN/setWebhook?url=https://YOUR-PROJECT.vercel.app/api/webhook&secret_token=YOUR_WEBHOOK_SECRET`

Telegram should return `{"ok":true,"result":true,...}`.

## 5. Test
Open your bot and send `/start`, then `/Image`, then `/Delete`.
In groups, make the bot an administrator with permission to delete its own messages if required by the group configuration.

## Notes
- No server worker is needed; Vercel invokes the webhook function when Telegram sends updates.
- Redis is required for reliable tracking across serverless invocations. Without it, the bot cannot reliably remember images sent in earlier requests.
- Telegram may refuse to delete messages older than its deletion time limit or messages already removed.
- This tracks images sent after this webhook version is connected, not images sent by an older bot.
- Never publish your bot token or Upstash token in GitHub.
