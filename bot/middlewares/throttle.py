import time

from aiogram import BaseMiddleware


class ThrottleMiddleware(BaseMiddleware):
    """Drops updates from a user arriving faster than `interval` seconds apart."""

    def __init__(self, interval: float = 0.4):
        self.interval = interval
        self._last: dict[int, float] = {}

    async def __call__(self, handler, event, data):
        user = data.get("event_from_user")
        if user:
            now = time.monotonic()
            if now - self._last.get(user.id, 0) < self.interval:
                return None
            self._last[user.id] = now
            if len(self._last) > 50_000:
                self._last.clear()
        return await handler(event, data)
