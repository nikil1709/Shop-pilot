"""Process-local limits for authenticated submissions."""

from math import ceil
from threading import Lock
from time import monotonic
from uuid import UUID

from fastapi import HTTPException


class WriteRateLimit:
    def __init__(self, per_minute: int) -> None:
        self.per_minute = per_minute
        self.lock = Lock()
        self.expires = 0.0
        self.counts: dict[UUID, int] = {}

    def check(self, user_id: UUID) -> None:
        with self.lock:
            now = monotonic()
            if now >= self.expires:
                self.expires = now + 60
                self.counts.clear()
            count = self.counts.get(user_id, 0)
            if count >= self.per_minute or (count == 0 and len(self.counts) >= 10_000):
                raise HTTPException(
                    status_code=429,
                    detail="Request limit reached. Retry after the current window.",
                    headers={"Retry-After": str(ceil(self.expires - now))},
                )
            self.counts[user_id] = count + 1
