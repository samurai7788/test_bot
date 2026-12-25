from telegram.ext import ContextTypes

async def purge_reports(context: ContextTypes.DEFAULT_TYPE) -> None:
    context.application.bot_data["store"].purge()
