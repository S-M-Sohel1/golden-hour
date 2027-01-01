"""The city's clock, which runs faster than ours and never waits."""
import time
from datetime import datetime, timedelta


class CityClock:
    def __init__(self, city_now: datetime, ends_at: datetime, seconds_per_minute: float):
        self._city = city_now
        self._real = time.monotonic()
        self.ends_at = ends_at
        self.seconds_per_minute = seconds_per_minute

    def sync(self, city_now: datetime) -> None:
        self._city, self._real = city_now, time.monotonic()

    def now(self) -> datetime:
        minutes = (time.monotonic() - self._real) / self.seconds_per_minute
        return min(self._city + timedelta(minutes=minutes), self.ends_at)

    @property
    def time_left(self) -> timedelta:
        return self.ends_at - self.now()
