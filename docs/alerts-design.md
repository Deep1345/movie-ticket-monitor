# Alerts design: from a change to the user's phone

**Status:** agreed design (2026-12-21).
- **Built:** all of it.
  - The tables: Day 8 (watchlists), Day 10 (events and notifications), Day 11b (Telegram).
  - Steps ①–③ in `backend/alerts/services.py` (Day 11), and steps ④–⑤ in `backend/alerts/delivery.py`
    (Day 11b).

## The rule

> **A user only ever hears about changes that match one of their own active watchlists.**
> The in-app alert list and Telegram show the *same* alerts. Telegram is just a second way to deliver them, never
> a separate feed.

Nobody gets "everything that changed in Chennai" unless they made a watchlist saying exactly that (city only, any
movie). Telegram has no matching of its own: it can only send notifications that already exist, and a
notification is only ever created for a matching watchlist.

## The flow

```text
 a showtime changes (Day 11: simulate_change; Days 16–19: the provider)
        │
        ▼
 ① ChangeEvent  ✅        "seats available again: King, PVR Sathyam, Thu 7:05 pm"
        │                  one row per change (unique event_key: never recorded twice)
        ▼
 ② match_subscriptions(event)   (Day 11, one SQL query)
        │   which ACTIVE watchlists does this change fit?
        ▼
 ③ Notification  ✅       one row per matching watchlist (unique watchlist + event)
        │                  this is what the in-app alert list shows (Day 13)
        ▼
 ④ Delivery  ✅           one row per notification per extra channel: here "telegram"
        │                  only if the user linked Telegram AND that watchlist has Telegram on
        ▼
 ⑤ Telegram Bot API       the message arrives on the user's phone
```

## Step ②: when does a watchlist match an event?

All of these must be true. An empty field on the watchlist means "any".

| Watchlist field | Matches when |
|---|---|
| `is_active` | `True`: paused watchlists get nothing |
| `city` (required) | the event's city |
| `movie` | empty, or the event's movie |
| `theatre` | empty, or the event's theatre |
| `format` | empty, or the event's showtime format |
| `date_from` / `date_to` | empty, or the showtime's date falls inside the range |
| `event_types` | empty (= all types), or contains the event's type |
| `created_at` | **before** the event: a new watchlist doesn't get alerts about older changes |

Example: Asha has a watchlist "King, Chennai, IMAX 2D, seats available". A "seats available again" event for King
at PVR Sathyam in IMAX 2D creates **one** notification for her. The same event for King in 2D, or for Dune, or in
Mumbai, creates nothing for her.

If two of Asha's watchlists both match one event, she gets two notifications (one per watchlist, as the database
rule says). On Telegram, grouping (below) sends them in one message.

## The tables

```text
 accounts.User ───────────┬───────────────────────────┬──────────────────────┐
     │ 1..n               │ 1..n                      │ 0..1                 │
     ▼                    ▼                           ▼                      │
 watchlists.Subscription  alerts.Notification ✅      alerts.TelegramLink (11b)
   ✅ city, movie,         user, subscription,          user (unique), chat_id,
   theatre, format,        event, is_read,              connect_code, linked_at
   dates, event_types,     created_at                   is_active
   is_active, created_at   UNIQUE(subscription, event)
   + telegram (11b) ──┐        │ n..1         │ 1..n
                      │        ▼              ▼
                      │   alerts.ChangeEvent ✅    alerts.Delivery (11b)
                      │    type, city, movie,       notification, channel ("telegram"),
                      │    theatre, showtime,       status (pending / sent / failed / skipped),
                      │    old/new status,          attempts, sent_at, last_error
                      │    event_key UNIQUE         UNIQUE(notification, channel)
                      └── decides whether a Delivery row is created for that watchlist's notifications
```

**Changes Day 11b makes to the database:**

1. **`Subscription.telegram`**: a new boolean, default `True`. "Send this watchlist's alerts to Telegram too."
   - It only has an effect once the user has linked Telegram.
   - It can be turned off per watchlist, e.g. Telegram for "King IMAX" but in-app only for "any movie in Pune".
2. **`TelegramLink`**: one per user. The chat id Telegram gives us when the user presses Start, plus the one-time
   code that proves which account is linking. No phone number is ever stored.
3. **`Delivery`**: one row per notification sent to an extra channel.
   - `UNIQUE(notification, channel)`: a notification is sent to Telegram at most once, even with retries or two
     workers.
   - The `channel` field means email or WhatsApp could be added later without new tables.

**No changes** to `ChangeEvent`, `Notification`, or the matching rules: Telegram sits *after* them.

## Telegram delivery rules (Day 11b)

- **Who gets a Delivery:**
  - the notification's user has an **active** `TelegramLink`;
  - the notification's watchlist has `telegram = True`;
  - the watchlist still exists. If it was deleted, its old notifications stay in-app only.
- **When:** after the notification is committed (`transaction.on_commit`). Never inside the transaction, so a slow
  or failed Telegram call can't block or undo an alert.
- **Grouping:** at most one Telegram message per user every few minutes. Pending deliveries are combined into one
  message listing each alert.
- **The message names the watchlist that matched**, so the user knows why they got it, e.g.
  `🎟️ Seats available again — King · PVR Sathyam, Chennai · Thu 24 Dec, 7:05 pm` and
  `Your watchlist: King in Chennai (IMAX 2D)`, plus a "See shows" button.
- **Retries:** a failed send stays `pending` with `attempts + 1`, and is retried. After a few attempts it's marked
  `failed` (kept for debugging).
- **User blocked the bot:** Telegram answers 403. The link is set `is_active = False` and that user's remaining
  deliveries are `skipped`. Pressing Start again re-links.
- **In-app is unaffected:** the in-app notification exists and shows whatever happens on Telegram.

## Why this shape

- **One source of truth:** matching happens once (②). In-app and Telegram can never disagree about *which* alerts
  a user has.
- **Exactly once, enforced by the database:** unique `event_key`, unique (watchlist, event) and unique
  (notification, channel). Each step can be retried safely.
- **Channels are add-ons:** removing Telegram means deleting `Delivery` and `TelegramLink`; nothing else changes.
