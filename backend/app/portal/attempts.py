"""Counts failed sign-ins and new accounts, to stop someone who tries many passwords.

Kept in memory: there is one process, and a restart only forgets the last few minutes.
"""
import time
from collections import defaultdict

from fastapi import HTTPException, Request


class Attempts:
    def __init__(self, seconds: int, too_many: str):
        self._seconds = seconds
        self._too_many = too_many
        self._seen: dict[str, list[float]] = defaultdict(list)

    def check(self, limits: dict[str, int]) -> None:
        """Refuse when any of the names has reached its limit."""
        since = time.time() - self._seconds
        for name in [n for n, times in self._seen.items() if times[-1] < since]:
            del self._seen[name]
        for name, most in limits.items():
            if sum(at >= since for at in self._seen.get(name, [])) >= most:
                raise HTTPException(429, self._too_many)

    def add(self, names: dict[str, int]) -> None:
        for name in names:
            self._seen[name].append(time.time())

    def take_back(self, names: dict[str, int]) -> None:
        """The newest try was fine after all."""
        for name in names:
            if len(self._seen.get(name, [])) > 1:
                self._seen[name].pop()
            else:
                self.forget(name)

    def forget(self, name: str) -> None:
        self._seen.pop(name, None)


def address_of(request: Request) -> str:
    """Railway puts the visitor's real address in X-Real-IP."""
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "unknown")
