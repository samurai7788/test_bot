"""Environment-only configuration; no secrets are committed."""
from dataclasses import dataclass
import os
import re

@dataclass(frozen=True)
class Config:
    token: str
    privacy_url: str
    moderator_ids: frozenset[int]
    policy_version: str
    db_path: str
    webhook_url: str | None
    webhook_secret: str | None
    listen: str
    port: int

    @classmethod
    def load(cls) -> "Config":
        def required(name: str) -> str:
            value = os.getenv(name, "").strip()
            if not value:
                raise ValueError(f"{name} is required")
            return value
        ids = frozenset(int(x.strip()) for x in os.getenv("MODERATOR_IDS", "").split(",") if x.strip())
        url = os.getenv("WEBHOOK_URL", "").strip() or None
        secret = os.getenv("WEBHOOK_SECRET", "").strip() or None
        if url and (not url.startswith("https://") or not secret or not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", secret)):
            raise ValueError("Webhook requires HTTPS WEBHOOK_URL and WEBHOOK_SECRET (1-256 letters, digits, _ or -)")
        return cls(required("BOT_TOKEN"), required("PRIVACY_URL"), ids, required("POLICY_VERSION"),
                   os.getenv("DB_PATH", "bot.sqlite3"), url, secret, os.getenv("LISTEN", "127.0.0.1"), int(os.getenv("PORT", "8443")))
