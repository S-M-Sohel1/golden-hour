"""The only module that talks to the Byte City API."""
import asyncio
import time
from typing import Any

import httpx

MAX_ATTEMPTS = 4
REQUESTS_PER_SECOND = 8  # The city allows 10 for each run; stay below it.


class CityError(Exception):
    """The city refused a request. `code` is its fixed error code."""

    def __init__(self, status: int, code: str, message: str = "", case_id: str | None = None):
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code
        self.case_id = case_id  # The case that already has the message, for MESSAGE_IN_CASE.


class OutcomeUnknown(Exception):
    """No answer came, so the action may or may not have happened.

    The caller must check with the bank before it asks again.
    """


class RateLimiter:
    """Spaces requests evenly, separately for each run."""

    def __init__(self, per_second: float):
        self._gap = 1 / per_second
        self._next_slot: dict[str, float] = {}

    async def wait(self, scope: str) -> None:
        now = time.monotonic()
        slot = max(now, self._next_slot.get(scope, 0.0))
        self._next_slot[scope] = slot + self._gap
        await asyncio.sleep(slot - now)


class CityClient:
    def __init__(self, base_url: str, key: str, transport: httpx.AsyncBaseTransport | None = None):
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {key}"},
            timeout=10,
            transport=transport,
        )
        self._limiter = RateLimiter(REQUESTS_PER_SECOND)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def get(self, run: str, path: str, **params: Any) -> dict:
        """Look something up. Safe to repeat, so every temporary failure is retried."""
        return await self._send("GET", run, path, params=params, repeatable=True)

    async def post(self, run: str, path: str, body: dict) -> dict:
        return await self._send("POST", run, path, json=body)

    async def start_action(self, run: str, case: str, body: dict, idempotency_key: str) -> dict:
        """Start an action. Raises OutcomeUnknown instead of blindly asking twice."""
        headers = {"Idempotency-Key": idempotency_key}
        return await self._send("POST", run, f"/cases/{case}/actions", json=body, headers=headers)

    async def download(self, url: str) -> bytes:
        response = await self._http.get(url)
        response.raise_for_status()
        return response.content

    async def _send(self, method: str, run: str, path: str, repeatable: bool = False, **kwargs: Any) -> dict:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            await self._limiter.wait(run)
            last = attempt == MAX_ATTEMPTS
            try:
                response = await self._http.request(method, f"/v1/runs/{run}{path}", **kwargs)
            except httpx.TransportError as error:
                if not repeatable or last:
                    raise OutcomeUnknown(str(error)) from error
            else:
                if response.is_success:
                    return response.json()
                failure = self._failure(response)
                if response.status_code == 504 and not repeatable:
                    raise OutcomeUnknown(failure.code)
                # 429 and 503 mean the request was not taken, so repeating is safe.
                temporary = response.status_code in (429, 503, 504)
                if not temporary or last:
                    raise failure
            await asyncio.sleep(0.5 * 2 ** (attempt - 1))
        raise AssertionError("unreachable")

    @staticmethod
    def _failure(response: httpx.Response) -> CityError:
        try:
            body = response.json()
        except ValueError:
            body = {}
        return CityError(response.status_code, body.get("error", "UNKNOWN"), body.get("message", ""), body.get("case_id"))
