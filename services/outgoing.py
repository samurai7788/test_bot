"""Single outbound queue with global pacing and Telegram RetryAfter handling."""
import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
from telegram.error import RetryAfter, TelegramError

class Outgoing:
    def __init__(self) -> None:
        self.queue: asyncio.Queue[tuple[Callable[[], Awaitable[Any]], asyncio.Future[Any]]] = asyncio.Queue()
        self.task: asyncio.Task[None] | None = None

    def start(self) -> None:
        self.task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        await self.queue.join()
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass

    async def call(self, operation: Callable[[], Awaitable[Any]]) -> Any:
        future = asyncio.get_running_loop().create_future()
        await self.queue.put((operation, future))
        return await future

    async def _run(self) -> None:
        while True:
            operation, future = await self.queue.get()
            try:
                while True:
                    try:
                        result = await operation()
                        if not future.done(): future.set_result(result)
                        break
                    except RetryAfter as exc:
                        delay = exc.retry_after
                        await asyncio.sleep(delay.total_seconds() if hasattr(delay, "total_seconds") else float(delay) + 0.1)
                    except Exception as exc:
                        if not future.done(): future.set_exception(exc)
                        break
                await asyncio.sleep(0.05)
            finally:
                self.queue.task_done()
