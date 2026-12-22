# Day 11b: Telegram alerts

## 1. Summary

Alerts can now also arrive as Telegram messages.
- A user links their Telegram from the Account page with a one-time `t.me` link, and pressing **Start** in
  Telegram finishes it.
- From then on, every notification from a watchlist that has "Also send to Telegram" ticked gets a `Delivery` row.
  After the database commit, it's sent as **one grouped message per user**, at most every 2 minutes. Each line
  names the watchlist that matched.
- Failed sends are retried, blocking the bot unlinks the user, and nothing is ever sent twice.
- Telegram never decides *what* to send. It only delivers notifications that Day 11's matching already created.

## 2. Request walkthrough: pressing Start in Telegram

1. **Account page.** `TelegramCard.jsx` calls `POST /api/telegram/connect/`.
   - `TelegramConnectView` → `delivery.start_linking(user)`.
   - `get_or_create` of the user's `TelegramLink`, then a new `connect_code = secrets.token_urlsafe(24)` valid for
     15 minutes, saved with `UPDATE alerts_telegramlink …`.
   - Response: `{"url": "https://t.me/<bot>?start=<code>", "expires_at": …}`.
2. **The browser opens the link.** Telegram shows the bot, and the user presses **Start**. Telegram's servers
   (not the browser) then call `POST /api/telegram/webhook/` with
   `{"message": {"text": "/start <code>", "chat": {"id": 777, "type": "private"}}}` and the header
   `X-Telegram-Bot-Api-Secret-Token`.
3. **`TelegramWebhookView.post()`.**
   - No authentication classes, no CSRF, no throttle: the caller is Telegram.
   - `hmac.compare_digest` checks the header against `TELEGRAM_WEBHOOK_SECRET`. Wrong or missing gives 403.
4. **`delivery.handle_update()`** sees a private chat and the `/start` command, and calls `_link_chat()`:
   - `SELECT … FOR UPDATE` on the link `WHERE connect_code = <code> AND code_expires_at > now`;
   - it sets `chat_id = 777`, `is_active = true` and `linked_at`, and clears the code (one-time), then saves;
   - the reply ("Connected to TicketMonitor as asha…") is registered with `transaction.on_commit`.
5. **Response** `200 {"ok": true}`. Telegram stops retrying, and the reply goes out via `sendMessage`.
6. **Meanwhile the Account page** has been calling `GET /api/telegram/` every 3 seconds. It sees
   `"linked": true` and shows **Connected**.

And when an alert happens (`simulate_change --type sell_out …`):
- `record_change()` creates the notifications (Day 11);
- `queue_deliveries(event)` runs one `SELECT` of the event's notifications whose watchlist has `telegram` on and
  whose user has an active link, then `INSERT … ON CONFLICT DO NOTHING` into `alerts_delivery`;
- after commit, `send_pending()` for those users:
  - locks each user's link row;
  - loads their pending deliveries;
  - checks the 2-minute interval;
  - builds one message with `build_message()`;
  - calls `sendMessage`;
  - marks the rows `sent` with `bulk_update`.

## 3. Key concepts

- **Webhook vs polling.** These are two ways to receive updates from Telegram:
  - **Webhook:** Telegram POSTs each update to our public https URL (production; `telegram_webhook --url`).
  - **Polling:** we keep asking `getUpdates` (`telegram_poll`), which works on a laptop with no public URL.

  Telegram allows only one of the two at a time.
- **Authenticating a machine, not a person.** The webhook has no session. A shared secret in a header proves
  the call came from Telegram. `hmac.compare_digest` compares in constant time, so the time taken to say no
  reveals nothing about the secret.
- **One-time codes for account linking.**
  - The code is random and unguessable, so the code alone proves which account is linking.
  - It expires in 15 minutes, and it's cleared after use.
  - No phone number or password is involved.
- **The outbox pattern (light).** We don't send inside `record_change()`. We write a `Delivery` row in the same
  transaction as the notification, and send after commit.
  - If the transaction fails, there's nothing to send.
  - If the send fails, the row stays `pending` for a retry.
  - The table *is* the to-do list.
- **`transaction.on_commit`.** It runs code only after a successful commit, never on rollback. That makes it the
  right moment for anything outside the database (HTTP calls, emails, Celery tasks).
- **Idempotent delivery.**
  - `UNIQUE(notification, channel)` means one Telegram copy per notification at most.
  - The row lock on `TelegramLink` stops two senders sending the same pending rows.
  - Statuses (`pending`, `sent`, `failed`, `skipped`) make every outcome visible in the admin.
- **Secrets in the environment.** The token and webhook secret exist only in `.env` (git-ignored) and Render's
  dashboard. The code reads them through `env()`.
  - Error messages are built so they never include the request URL, which contains the token.
  - Tests force the token to be empty, and block the network.

## 4. Common mistakes

1. **Sending inside the transaction.** If the database work then rolls back, the message was already sent about
   something that never happened. And while waiting for Telegram, the transaction holds its locks. Use
   `on_commit`, or an outbox table.
2. **Trusting any POST to the webhook.** Without the secret check, anyone could post `/start <code>` or
   `my_chat_member` updates. Always verify the secret (or a signature) before acting.
3. **Leaking the token.** `str(HTTPError)` and many logging setups print the full URL, and Telegram puts the
   token in the URL. Build error messages from the response body, and never log request URLs for this API.

## 5. Quiz

1. Why does `queue_deliveries` only create rows, and leave the sending to `send_pending_after_commit`?
2. What stops someone who finds our webhook URL from linking their Telegram chat to your account?
3. Asha has two watchlists that both match one event: one with Telegram on, one with Telegram off. What does she
   get in the app, and what on Telegram?
4. Two `send_telegram` processes run at the same moment, and Asha has 3 pending deliveries. Why does she get one
   message, not two?
5. Asha blocks the bot. What happens to her link, her pending deliveries, and her in-app notifications?

## 6. Own-it review

There was no Own-it task for Day 11b. The Day 11 Own-it (the "filling fast" rule) is still open.

---

## How to create the bot (@BotFather) and try it locally

1. In Telegram, open **@BotFather** (the official bot with a blue tick) and send `/newbot`.
2. Give it a display name (e.g. *TicketMonitor Alerts*) and a username ending in `bot` (e.g.
   `TicketMonitorAlertsBot`). BotFather replies with a **token** like `123456789:AA…`. Treat it as a password.
3. Optional: send `/setdescription` and `/setuserpic` for a polished bot. `/setcommands` with
   `stop - Stop alerts` adds a menu entry.
4. Put it in your **local `.env`** (git-ignored, never committed):

   ```env
   TELEGRAM_BOT_TOKEN=123456789:AA...
   TELEGRAM_BOT_USERNAME=TicketMonitorAlertsBot
   TELEGRAM_WEBHOOK_SECRET=<python -c "import secrets; print(secrets.token_urlsafe(32))">
   ```

5. **Try it.** Run these in three terminals:

   ```bash
   cd backend && ../.venv/bin/python manage.py runserver
   cd frontend && npm run dev
   cd backend && ../.venv/bin/python manage.py telegram_poll      # stands in for the webhook
   ```

   - Log in at http://localhost:5173 → **Account** → **Connect Telegram** → **Open Telegram** → **Start**. The
     card says *Connected*.
   - Make sure you have a watchlist in Chennai, then trigger an alert:
     `cd backend && ../.venv/bin/python manage.py simulate_change --type sell_out --city chennai`.
   - The message arrives in Telegram. Locally it has no "See shows" button, because Telegram only accepts public
     https links.
6. **Live site:** see `docs/deploy.md` → "Telegram on Render" (the same three settings, plus
   `telegram_webhook --url`). If you used `telegram_poll` with the same bot, it removed the webhook, so run
   `telegram_webhook --url …` again.

---

## Answers

1. Rows are database work, so they belong in the transaction: they're saved, or rolled back, together with the
   notification. Sending is outside work. Done inside the transaction, it would hold locks while waiting on the
   network, and could announce a change that then rolls back. `on_commit` sends only once the alert really
   exists.
2. Two things. The webhook refuses any call without the secret header (403), and only Telegram knows that secret.
   Even with it, linking needs *your* current one-time code, which only appears on your logged-in Account page,
   expires in 15 minutes, and works once.
3. **In the app: two notifications**, one per matching watchlist (unique per watchlist + event). **On Telegram:
   one line**, only for the watchlist with Telegram on, because `queue_deliveries` filters on
   `subscription__telegram=True`.
4. Each sender starts with `SELECT … FOR UPDATE` on Asha's `TelegramLink` row. The first sends the message and
   marks the 3 rows `sent`, and only then commits. The second was waiting on the lock, then finds no pending rows,
   so it sends nothing. (`UNIQUE(notification, channel)` separately guarantees there's only one row per alert to
   begin with.)
5. Telegram answers the next send with **403**. `_handle_failure` sets her link `is_active = False` and marks
   those deliveries **skipped** (with the error text). `queue_deliveries` creates no new ones while she's
   unlinked. Her **in-app notifications are untouched**, because Telegram only ever delivers copies. The webhook
   also gets a `my_chat_member` "kicked" update, which unlinks her straight away. Pressing Start again (with a new
   code) re-links her.
