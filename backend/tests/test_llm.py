import asyncio

import httpx
import pytest

from app import llm as llm_module
from app.llm import Llm, LlmFailed, parse_json


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    real_sleep = asyncio.sleep
    monkeypatch.setattr(llm_module.asyncio, "sleep", lambda _: real_sleep(0))


def ask(*contents):
    used, replies = [], iter(contents)

    async def record(usage):
        used.append(usage)

    def handler(_):
        content = next(replies)
        if content is None:
            return httpx.Response(500)
        usage = {"prompt_tokens": 1_000_000, "completion_tokens": 0}
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}], "usage": usage})

    async def go():
        client = Llm("http://llm", "k", httpx.MockTransport(handler))
        try:
            return await client.ask_json("claude-haiku-5.5", "test", "s", "u", record)
        finally:
            await client.aclose()

    return lambda: asyncio.run(go()), used


def test_reads_json_inside_a_code_fence():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}


def test_retries_once_and_records_the_cost_of_both():
    go, used = ask("sorry, no", '{"a": 1}')
    assert go() == {"a": 1}
    assert [(u.ok, round(u.cost_usd, 2)) for u in used] == [(False, 0.1), (True, 0.1)]


def test_gives_up_after_two_failures():
    go, used = ask(None, None)
    with pytest.raises(LlmFailed):
        go()
    assert len(used) == 2


def test_reads_json_with_a_line_break_inside_a_string():
    assert parse_json('{"message": "one\ntwo"}') == {"message": "one\ntwo"}


def test_an_unknown_price_is_not_guessed():
    usage = llm_module.measure("test", "a-new-model", {"prompt_tokens": 10}, 0.0, True)
    assert (usage.input_tokens, usage.cost_usd) == (10, None)
