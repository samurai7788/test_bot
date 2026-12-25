# Anonymous adult chat bot

A single-process Python 3.10+ Telegram bot. Users confirm an 18+ notice and privacy policy, select gender and age, and enter a FIFO queue. All adult profiles match; no preference feature was specified. /start presents the notice, /join enters the queue, /stop and /next end the chat or waiting state. /next does not automatically rejoin: selection is required again. /report offers reasons during an active chat. Only private chats are supported.

## Setup

1. Create a bot with BotFather and obtain its token. Publish a privacy policy explaining these data practices, your operator/contact details and any applicable legal obligations.
2. Create and activate a virtual environment; `pip install -r requirements.txt`.
3. Copy `.env.example` to `.env`, edit it, and export the variables into the process environment (for example `set -a; . ./.env; set +a`). The application reads environment variables; it does not load `.env` automatically.
4. Run `python bot.py`. Polling is the default. Run exactly one instance: queue and pairs are in process memory and are lost on restart. Protect the SQLite file and backups with OS permissions; exclude `.env` and the database from version control.

For webhooks, set `WEBHOOK_URL` to the HTTPS public base URL and `WEBHOOK_SECRET` to a random 1–256 character token of letters, digits, `_` or `-`. Configure an HTTPS reverse proxy to send `/telegram` to the configured LISTEN and PORT. python-telegram-bot validates Telegram's secret-token header. Protect the reverse proxy and do not log request bodies or secret headers.

## Moderator workflow

Add numeric Telegram IDs to `MODERATOR_IDS`. In a private chat, `/reports` lists up to 100 open reports; `/view ID` audits the access and displays a single report's last up to five reported messages. `/chats` lists up to 100 active participant ID pairs; it does not expose unreported message content. `/escalate ID` explicitly exempts a report from automatic expiry; `/close ID` marks it closed but does not itself exempt it. `/ban USER_ID REASON_CODE` records a ban and disconnects the user. Codes are 1–32 ASCII letters, digits, underscores or hyphens. Closed or escalated reports may still be viewed by ID. Removing an escalation or deleting an escalated report requires an operator database procedure; define and follow a retention policy for escalations.

## Data and retention

Only the current consent policy version and acceptance time per user, reports, audit rows and bans are persistent. Changing POLICY_VERSION requires consent again. Gender and age exist in memory during selection and while queued; profiles are deleted on match or leaving the queue. Pair IDs and a rolling buffer of the last five supported messages per sender exist only while paired. A report copies only the partner's buffer at the time the reason is selected, the chosen reason, IDs and timestamp into SQLite. Media is represented by Telegram file IDs and captions; actual media remains on Telegram's infrastructure, subject to Telegram's own retention and availability. Relay uses copy_message and preserves neither forward attribution nor stored usernames; users can still disclose identifying information themselves.

On startup and every 24 hours, reports at least seven days old are deleted unless explicitly escalated. The daily schedule means deletion may occur up to roughly one day after the seven-day threshold, longer during downtime. Audit rows, bans and consent records have no automatic expiry. SQLite deletion does not guarantee erasure from filesystem pages, WAL, snapshots or backups; apply an appropriate backup retention and deletion policy. This is self-attestation, not age verification. Restarting loses queued users and active chats without notification.

The outbound queue paces bot sends globally and retries Telegram RetryAfter responses. Delivery errors end the affected chat. Incoming updates are processed serially, and the matcher also uses an asyncio lock. Commands are handled by the bot rather than relayed. Unsupported message types are rejected.

## Tests

Run `python -m unittest discover -s tests -v`. No network or bot token is needed.
