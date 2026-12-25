"""All ephemeral matchmaking state is protected by one lock."""
import asyncio
from collections import deque
from dataclasses import dataclass
from typing import Any

@dataclass(frozen=True)
class Profile:
    gender: str
    age: str

class Matcher:
    def __init__(self) -> None:
        self.lock = asyncio.Lock()
        self.waiting: dict[int, Profile] = {}  # dict preserves FIFO insertion order
        self.pairs: dict[int, int] = {}
        self.messages: dict[int, deque[dict[str, Any]]] = {}

    async def join(self, user: int, profile: Profile) -> tuple[str, int | None]:
        async with self.lock:
            if user in self.pairs:
                return "paired", self.pairs[user]
            if user in self.waiting:
                return "waiting", None
            # No preference UI was requested: all adult profiles are compatible.
            if self.waiting:
                partner = next(iter(self.waiting))
                del self.waiting[partner]  # discard both profiles upon matching
                self.pairs[user] = partner
                self.pairs[partner] = user
                self.messages[user] = deque(maxlen=5)
                self.messages[partner] = deque(maxlen=5)
                return "matched", partner
            self.waiting[user] = profile
            return "waiting", None

    async def leave(self, user: int, expected_partner: int | None = None) -> int | None:
        async with self.lock:
            if expected_partner is not None and self.pairs.get(user) != expected_partner:
                return None
            self.waiting.pop(user, None)
            partner = self.pairs.pop(user, None)
            if partner is not None:
                self.pairs.pop(partner, None)
                self.messages.pop(user, None)
                self.messages.pop(partner, None)
            return partner

    async def partner(self, user: int) -> int | None:
        async with self.lock:
            return self.pairs.get(user)

    async def record(self, sender: int, partner: int, content: dict[str, Any]) -> bool:
        async with self.lock:
            if self.pairs.get(sender) != partner:
                return False
            self.messages[sender].append(content)
            return True

    async def snapshot(self, reporter: int) -> tuple[int, list[dict[str, Any]]] | None:
        async with self.lock:
            partner = self.pairs.get(reporter)
            if partner is None:
                return None
            return partner, list(self.messages[partner])

    async def active(self) -> list[tuple[int, int]]:
        async with self.lock:
            return [(a, b) for a, b in self.pairs.items() if a < b]
