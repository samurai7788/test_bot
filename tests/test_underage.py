import sys
import types
import unittest
from unittest.mock import AsyncMock, patch

# Provide minimal import stubs when python-telegram-bot isn't installed.
try:
    import telegram  # noqa: F401
except ImportError:
    telegram = types.ModuleType("telegram")
    telegram.InlineKeyboardButton = telegram.InlineKeyboardMarkup = telegram.Update = object
    errors = types.ModuleType("telegram.error"); errors.TelegramError = Exception
    ext = types.ModuleType("telegram.ext"); ext.ContextTypes = types.SimpleNamespace(DEFAULT_TYPE=object)
    sys.modules.update({"telegram": telegram, "telegram.error": errors, "telegram.ext": ext})
from handlers.user import choice
from services.matching import Matcher

class UnderageTests(unittest.IsolatedAsyncioTestCase):
    async def test_underage_never_enters_queue(self):
        matcher = Matcher()
        data = {"matcher": matcher}
        context = types.SimpleNamespace(application=types.SimpleNamespace(bot_data=data), user_data={"stage": "age", "gender": "Other"})
        update = types.SimpleNamespace(effective_chat=types.SimpleNamespace(type="private"), effective_user=types.SimpleNamespace(id=42), callback_query=types.SimpleNamespace(data="age:Under 18", answer=AsyncMock()))
        with patch("handlers.user.safe_send", new=AsyncMock()) as send:
            await choice(update, context)
        self.assertEqual(matcher.waiting, {})
        self.assertEqual(matcher.pairs, {})
        self.assertEqual(context.user_data, {})
        self.assertIn("adults only", send.await_args.args[2])
