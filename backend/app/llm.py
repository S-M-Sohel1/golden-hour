"""The LLM, reached through an OpenAI-compatible API. Every call is measured."""
import asyncio
import base64
import json
import logging
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import httpx

log = logging.getLogger(__name__)
ATTEMPTS = 2
TIMEOUT_SECONDS = 20
# US dollars for a million tokens (input, output), from the provider's price list. A model that isn't here has an unknown cost, never a guessed one.
PRICES = {"claude-haiku-5.5": (0.10, 0.50)}
REST_SECONDS = 15  # When the provider is down, go on without it for a while instead of waiting each time.


class LlmFailed(Exception):
    """No usable answer came. Callers must have a way to go on without it."""


@dataclass(frozen=True)
class LlmUsage:
    purpose: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float | None
    milliseconds: int
    ok: bool


Recorder = Callable[[LlmUsage], Awaitable[None]]


class Llm:
    def __init__(self, base_url: str, key: str, transport: httpx.AsyncBaseTransport | None = None):
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {key}"},
            timeout=TIMEOUT_SECONDS,
            transport=transport,
        )
        self._resting_until = 0.0

    async def aclose(self) -> None:
        await self._http.aclose()

    async def ask_json(
        self, model: str, purpose: str, system: str, user: str, record: Recorder,
        images: tuple[bytes, ...] = (), max_tokens: int = 700,
    ) -> dict:
        """Ask for one JSON object. Raises LlmFailed when none comes."""
        if time.monotonic() < self._resting_until:
            raise LlmFailed(f"{purpose}: the provider is down")
        user += "\n\nAnswer with one JSON object and nothing else."  # At the end, because after long texts models forget it.
        pictures = [
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(image).decode()}}
            for image in images
        ]
        body = {
            "model": model,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": [{"type": "text", "text": user}, *pictures] if pictures else user},
            ],
        }
        for attempt in range(1, ATTEMPTS + 1):
            started = time.monotonic()
            usage: dict = {}
            answer, text = None, ""
            try:
                # The same question at temperature 0 gives the same unreadable answer, so a retry varies it.
                response = await self._http.post("/chat/completions", json={**body, "temperature": 0 if attempt == 1 else 0.4})
                response.raise_for_status()
                data = response.json()
                usage = data.get("usage") or {}
                text = data["choices"][0]["message"]["content"] or ""
                answer = parse_json(text)
            except (httpx.HTTPError, KeyError, IndexError, ValueError) as error:
                log.warning("LLM %s failed, attempt %s: %s %r", purpose, attempt, type(error).__name__, text[:300])
            await record(measure(purpose, model, usage, started, answer is not None))
            if answer is not None:
                return answer
            if attempt < ATTEMPTS:
                await asyncio.sleep(attempt)
        if not text:
            self._resting_until = time.monotonic() + REST_SECONDS
        raise LlmFailed(purpose)


def parse_json(text: str) -> dict:
    """Read the JSON object in an answer, with or without a code fence around it."""
    found = re.search(r"\{.*\}", text, re.DOTALL)
    if not found:
        raise ValueError("no JSON object in the answer")
    return json.loads(found.group(), strict=False)  # Models put real line breaks inside strings.


def measure(purpose: str, model: str, usage: dict, started: float, ok: bool) -> LlmUsage:
    tokens_in, tokens_out = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
    price = PRICES.get(model)
    cost = (tokens_in * price[0] + tokens_out * price[1]) / 1_000_000 if price else None
    return LlmUsage(purpose, model, tokens_in, tokens_out, cost, round((time.monotonic() - started) * 1000), ok)
