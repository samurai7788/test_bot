"""Private chat onboarding and relay."""
from typing import Any
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import TelegramError
from telegram.ext import ContextTypes
from services.matching import Profile

GENDERS = ("Male", "Female", "Other")
AGES = ("18-24", "25-34", "35-44", "45+", "Under 18")
REASONS = ("Harassment", "Spam", "Illegal content", "Minor", "Other")

def keyboard(prefix: str, options: tuple[str, ...]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(x, callback_data=f"{prefix}:{x}")] for x in options])

def private(update: Update) -> bool:
    return bool(update.effective_chat and update.effective_chat.type == "private" and update.effective_user)

async def send(context: ContextTypes.DEFAULT_TYPE, user: int, text: str, **kwargs: Any) -> Any:
    return await context.application.bot_data["outgoing"].call(lambda: context.bot.send_message(chat_id=user, text=text, **kwargs))

async def safe_send(context: ContextTypes.DEFAULT_TYPE, user: int, text: str, **kwargs: Any) -> bool:
    try:
        await send(context, user, text, **kwargs)
        return True
    except TelegramError:
        return False

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not private(update): return
    user = update.effective_user.id
    data = context.application.bot_data
    await safe_send(context, user, f"Adults only (18+). By continuing you confirm you are at least 18 and accept the privacy policy: {data['config'].privacy_url}\nPolicy version: {data['config'].policy_version}\nReports may contain the last five messages from the reported person.", reply_markup=keyboard("consent", ("Accept",)))

async def join(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not private(update): return
    user = update.effective_user.id
    data = context.application.bot_data
    if data["store"].banned(user):
        await safe_send(context, user, "You cannot join the queue.")
    elif not data["store"].consent(user, data["config"].policy_version):
        await start(update, context)
    elif await data["matcher"].partner(user) is not None:
        await safe_send(context, user, "You are already in a chat. Use /next or /stop to leave.")
    elif user in data["matcher"].waiting:
        await safe_send(context, user, "You are already waiting. Use /stop to leave the queue.")
    else:
        context.user_data.pop("gender", None)
        context.user_data["stage"] = "gender"
        await safe_send(context, user, "Choose your gender:", reply_markup=keyboard("gender", GENDERS))

async def choice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not private(update) or not update.callback_query: return
    q = update.callback_query
    await q.answer()
    user = update.effective_user.id
    data = context.application.bot_data
    prefix, _, value = (q.data or "").partition(":")
    if prefix == "consent" and value == "Accept":
        data["store"].accept(user, data["config"].policy_version)
        await join(update, context)
    elif prefix == "gender" and value in GENDERS and context.user_data.get("stage") == "gender":
        context.user_data["gender"] = value
        context.user_data["stage"] = "age"
        await safe_send(context, user, "Choose your age range:", reply_markup=keyboard("age", AGES))
    elif prefix == "age" and value in AGES and context.user_data.get("stage") == "age":
        gender = context.user_data.pop("gender", None)
        context.user_data.pop("stage", None)
        if value == "Under 18":
            # Never persist an under-18 selection or put it in the queue.
            await data["matcher"].leave(user)
            await safe_send(context, user, "This service is for adults only. You cannot join.")
            return
        if not gender or data["store"].banned(user) or not data["store"].consent(user, data["config"].policy_version):
            await safe_send(context, user, "Please use /start to begin.")
            return
        status, partner = await data["matcher"].join(user, Profile(gender, value))
        if status == "matched" and partner is not None:
            ok1 = await safe_send(context, partner, "You are connected. Use /report, /next or /stop.")
            ok2 = await safe_send(context, user, "You are connected. Use /report, /next or /stop.")
            if not (ok1 and ok2):
                await data["matcher"].leave(user, partner)
                if ok1: await safe_send(context, partner, "Your partner disconnected. Use /join to try again.")
                if ok2: await safe_send(context, user, "Your partner disconnected. Use /join to try again.")
        else:
            delivered = await safe_send(context, user, "Waiting for a match. Use /stop to leave the queue." if status == "waiting" else "You are already connected.")
            if not delivered and status == "waiting":
                await data["matcher"].leave(user)
    elif prefix == "report" and value in REASONS:
        # Bind the button to the original partner; stale buttons cannot report a new chat.
        expected = context.user_data.pop("report_partner", None)
        snapshot = await data["matcher"].snapshot(user)
        if snapshot is None or expected != snapshot[0]:
            await safe_send(context, user, "That chat has ended. No report was saved.")
        else:
            report_id = data["store"].report(user, snapshot[0], value, snapshot[1])
            await safe_send(context, user, f"Report {report_id} submitted. Thank you.")

async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not private(update): return
    user = update.effective_user.id
    context.user_data.clear()
    partner = await context.application.bot_data["matcher"].leave(user)
    await safe_send(context, user, "Chat or queue ended. Use /join to find a new chat.")
    if partner is not None:
        await safe_send(context, partner, "Your partner ended the chat. Use /join to find another.")

async def report(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not private(update): return
    user = update.effective_user.id
    partner = await context.application.bot_data["matcher"].partner(user)
    if partner is None:
        await safe_send(context, user, "You can report only during an active chat.")
        return
    context.user_data["report_partner"] = partner
    await safe_send(context, user, "Select a report reason:", reply_markup=keyboard("report", REASONS))

def content(message: Any) -> dict[str, Any] | None:
    # Store only content needed to view a report; never store sender names or metadata.
    if message.text is not None:
        return {"type": "text", "text": message.text}
    for kind in ("photo", "video", "voice", "sticker", "document", "animation"):
        media = getattr(message, kind, None)
        if media:
            if kind == "photo": media = media[-1]
            return {"type": kind, "file_id": media.file_id, "caption": message.caption or ""}
    return None

async def relay(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not private(update) or not update.effective_message: return
    user = update.effective_user.id
    data = context.application.bot_data
    partner = await data["matcher"].partner(user)
    if partner is None:
        await safe_send(context, user, "Use /join to find a chat.")
        return
    item = content(update.effective_message)
    if item is None:
        await safe_send(context, user, "This message type is not supported.")
        return
    try:
        await data["outgoing"].call(lambda: context.bot.copy_message(chat_id=partner, from_chat_id=user, message_id=update.effective_message.message_id))
        await data["matcher"].record(user, partner, item)
    except TelegramError:
        if await data["matcher"].leave(user, partner) is not None:
            await safe_send(context, user, "Message delivery failed; your chat has ended. Use /join to try again.")
            await safe_send(context, partner, "Your chat has ended because delivery failed.")

async def membership(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Telegram emits my_chat_member when a private user blocks the bot."""
    event = update.my_chat_member
    if not event or event.chat.type != "private" or event.new_chat_member.status not in ("kicked", "left"):
        return
    user = event.chat.id
    partner = await context.application.bot_data["matcher"].leave(user)
    # Clear ephemeral onboarding data too; blocked users cannot finish selection.
    context.application.drop_user_data(user)
    if partner is not None:
        await safe_send(context, partner, "Your partner disconnected. Use /join to try again.")
