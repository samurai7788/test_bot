"""Run with python bot.py. Only one process should own a database and matcher."""
import asyncio
import logging
from telegram.ext import Application, CallbackQueryHandler, ChatMemberHandler, CommandHandler, MessageHandler, filters
from config import Config
from db.store import Store
from handlers.user import choice, join, membership, relay, report, start, stop
from handlers.moderator import moderator
from jobs.retention import purge_reports
from services.matching import Matcher
from services.outgoing import Outgoing

async def post_init(app: Application) -> None:
    app.bot_data["outgoing"].start()
    app.bot_data["store"].purge()  # cover downtime before the daily schedule resumes
    app.job_queue.run_repeating(purge_reports, interval=86400, first=86400, name="report-retention")

async def post_shutdown(app: Application) -> None:
    await app.bot_data["outgoing"].stop()
    app.bot_data["store"].conn.close()

def main() -> None:
    config = Config.load()
    # Python 3.14 no longer creates a current event loop automatically.
    asyncio.set_event_loop(asyncio.new_event_loop())
    # Do not log updates, message bodies, URLs containing tokens, or report contents.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    app = Application.builder().token(config.token).post_init(post_init).post_shutdown(post_shutdown).concurrent_updates(False).build()
    app.bot_data.update(config=config, store=Store(config.db_path), matcher=Matcher(), outgoing=Outgoing())
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("join", join))
    app.add_handler(CommandHandler(["stop", "next"], stop))
    app.add_handler(CommandHandler("report", report))
    app.add_handler(CommandHandler(["reports", "view", "chats", "ban", "escalate", "close"], moderator))
    app.add_handler(ChatMemberHandler(membership, ChatMemberHandler.MY_CHAT_MEMBER))
    app.add_handler(CallbackQueryHandler(choice))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, relay))
    if config.webhook_url:
        app.run_webhook(listen=config.listen, port=config.port, url_path="telegram", webhook_url=config.webhook_url.rstrip("/") + "/telegram", secret_token=config.webhook_secret, allowed_updates=["message", "callback_query", "my_chat_member"])
    else:
        app.run_polling(allowed_updates=["message", "callback_query", "my_chat_member"])

if __name__ == "__main__":
    main()
