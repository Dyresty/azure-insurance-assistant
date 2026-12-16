import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request


class RateLimiter:
    """Sliding window per client IP. Held in memory, so the limit applies per replica."""

    def __init__(self, limit: int, window_seconds: float = 60.0):
        self.limit = limit
        self.window = window_seconds
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> bool:
        now = time.monotonic()
        queue = self.hits[key]
        while queue and now - queue[0] > self.window:
            queue.popleft()
        if len(queue) >= self.limit:
            return False
        queue.append(now)
        return True


def client_ip(request: Request) -> str:
    # Container Apps puts the caller in X-Forwarded-For; the last entry is the one its proxy added.
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def rate_limit_dependency(limiter: RateLimiter, daily: RateLimiter | None = None):
    def dependency(request: Request) -> None:
        if not limiter.check(client_ip(request)):
            raise HTTPException(status_code=429, detail="Too many requests, please wait a minute.")
        # one shared key: caps total chats per 24 hours across all callers
        if daily and not daily.check("all"):
            raise HTTPException(status_code=429, detail="The demo has reached its daily limit, please try again tomorrow.")

    return dependency
