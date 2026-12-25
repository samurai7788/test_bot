"""Allowlisted moderation commands, usable only in private chats."""
import json
import re
from telegram import Update
from telegram.error import TelegramError
from telegram.ext import ContextTypes
from handlers.user import private, safe_send

async def moderator(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not private(update): return
    actor = update.effective_user.id
    data = context.application.bot_data
    if actor not in data["config"].moderator_ids:
        return
    command = (update.effective_message.text or "").split()[0].split("@")[0].lower()
    args = context.args
    store = data["store"]
    if command == "/reports":
        rows = store.open_reports()
        lines = [f"#{r['id']} | {r['reason']} | {r['created_at']} | escalated={bool(r['escalated'])}" for r in rows]
        await safe_send(context, actor, "Open reports (first 100):\n" + "\n".join(lines) if lines else "No open reports.")
    elif command == "/chats":
        pairs = await data["matcher"].active()
        # Browsing active chats exposes IDs only: unreported content stays private.
        text = "Active chats (participant IDs):\n" + "\n".join(f"{a} ↔ {b}" for a, b in pairs[:100]) if pairs else "No active chats."
        await safe_send(context, actor, text)
    elif command in ("/view", "/escalate", "/close"):
        if len(args) != 1 or not args[0].isdigit():
            await safe_send(context, actor, f"Usage: {command} REPORT_ID")
            return
        rid = int(args[0])
        if command != "/view":
            ok = store.set_report(rid, command[1:])
            await safe_send(context, actor, "Updated." if ok else "Report not found.")
            return
        row = store.view(rid, actor)  # Audit is committed before any content is sent.
        if not row:
            await safe_send(context, actor, "Report not found.")
            return
        await safe_send(context, actor, f"Report #{rid}\nReporter: {row['reporter_id']}\nReported: {row['reported_id']}\nReason: {row['reason']}\nCreated: {row['created_at']}\nEscalated: {bool(row['escalated'])}\nStatus: {row['status']}")
        for item in json.loads(row["messages_json"]):
            if item["type"] == "text":
                await safe_send(context, actor, item["text"])
            else:
                kind = item["type"]
                # Explicit allowlist prevents stored content selecting arbitrary bot methods.
                if kind not in {"photo", "video", "voice", "sticker", "document", "animation"}: continue
                method = getattr(context.bot, "send_" + kind)
                kwargs = {"chat_id": actor, kind: item["file_id"]}
                if kind != "sticker" and item.get("caption"): kwargs["caption"] = item["caption"]
                try:
                    await data["outgoing"].call(lambda: method(**kwargs))
                except TelegramError:
                    await safe_send(context, actor, "A reported media item could not be displayed.")
    elif command == "/ban":
        if len(args) != 2 or not args[0].isdigit() or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", args[1]):
            await safe_send(context, actor, "Usage: /ban USER_ID REASON_CODE (letters, digits, _ or -)")
            return
        target = int(args[0])
        store.ban(target, args[1])
        partner = await data["matcher"].leave(target)
        await safe_send(context, target, "You cannot use the matching service.")
        if partner is not None: await safe_send(context, partner, "Your partner disconnected. Use /join to try again.")
        await safe_send(context, actor, "Ban recorded.")
