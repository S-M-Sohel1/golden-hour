"""Looks accounts up, and remembers them for one city minute."""
import asyncio
import time

from app.city import CityClient, CityError
from app.domain.records import AccountRecord
from app.engine.clock import CityClock


class Ledger:
    def __init__(self, city: CityClient, run_id: str, clock: CityClock):
        self._city = city
        self._run_id = run_id
        self._clock = clock
        self._known: dict[str, tuple[float, AccountRecord]] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def account(self, account_id: str) -> AccountRecord:
        async with self._locks.setdefault(account_id, asyncio.Lock()):
            looked_up, record = self._known.get(account_id, (0.0, None))
            if record and time.monotonic() - looked_up < self._clock.seconds_per_minute:
                return record
            account, transfers = await asyncio.gather(
                self._city.get(self._run_id, f"/accounts/{account_id}"),
                self._city.get(self._run_id, f"/accounts/{account_id}/transfers"),
            )
            record = AccountRecord.from_api(account, transfers["transfers"])
            self._known[account_id] = (time.monotonic(), record)
            return record

    async def find_transfer(self, ref: str) -> dict | None:
        try:
            return await self._city.get(self._run_id, f"/transfers/{ref}")
        except CityError as error:
            if error.status == 404:
                return None
            raise

    def forget(self, account_id: str) -> None:
        self._known.pop(account_id, None)
