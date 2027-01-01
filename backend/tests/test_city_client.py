import asyncio

import httpx
import pytest

from app import city_client
from app.city_client import CityClient, CityError, OutcomeUnknown


@pytest.fixture(autouse=True)
def no_backoff(monkeypatch):
    real_sleep = asyncio.sleep
    monkeypatch.setattr(city_client.asyncio, "sleep", lambda _: real_sleep(0))


def call(responses, action):
    """Run `action` against scripted responses. Returns (result or error, calls made)."""
    calls = []

    def handler(request):
        calls.append(request)
        return responses[min(len(calls), len(responses)) - 1]

    async def go():
        client = CityClient("http://city", "k", httpx.MockTransport(handler))
        try:
            return await action(client)
        except (CityError, OutcomeUnknown) as error:
            return error
        finally:
            await client.aclose()

    return asyncio.run(go()), calls


def freeze(client):
    return client.start_action("R-1", "K-1", {"type": "REQUEST_FREEZE"}, "key-1")


def test_timeout_on_action_is_unknown_and_not_repeated():
    result, calls = call([httpx.Response(504, json={"error": "BANK_TIMEOUT"})], freeze)
    assert isinstance(result, OutcomeUnknown)
    assert len(calls) == 1


def test_unavailable_bank_is_retried_with_the_same_key():
    down = httpx.Response(503, json={"error": "BANK_UNAVAILABLE"})
    result, calls = call([down, httpx.Response(202, json={"action_id": "A-1"})], freeze)
    assert result == {"action_id": "A-1"}
    assert [c.headers["Idempotency-Key"] for c in calls] == ["key-1", "key-1"]


def test_lookup_survives_a_timeout():
    responses = [httpx.Response(504, json={}), httpx.Response(200, json={"ref": "TX-1"})]
    result, _ = call(responses, lambda c: c.get("R-1", "/transfers/TX-1"))
    assert result == {"ref": "TX-1"}


def test_permanent_error_is_not_retried():
    result, calls = call([httpx.Response(409, json={"error": "CASE_CLOSED"})], freeze)
    assert result.code == "CASE_CLOSED"
    assert len(calls) == 1
