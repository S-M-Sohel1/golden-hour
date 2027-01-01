"""Measures how well messages are understood and questions are answered.

The messages are our own: short, vague, misspelled, mixed and hostile ones in Bangla, Banglish and English.
Run from backend/:  python -m evals.run messages|answers|questions [most tokens] [words in the one to repeat]
Answers are saved, so only what has changed is asked again.
"""
import asyncio
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from app.config import get_settings
from app.engine.answers import answer_question
from app.engine.models import Reading
from app.engine.reader import Reader
from app.engine.writer import Writer
from app.library import Library
from app.llm import LlmUsage
from evals.saved import SavingLlm

HERE = Path(__file__).parent
NOW = datetime(2027, 1, 1, 20, 30)
AT_ONCE = 4
MOST_BANGLA_LETTERS = 15  # In an answer in Latin letters, "9টা" is fine.
PHONE = re.compile(r"01\d{9}")
spent: list[LlmUsage] = []


async def note(usage: LlmUsage) -> None:
    spent.append(usage)


def differences(reading: Reading, expected: dict) -> list[str]:
    wrong = []
    for field, want in expected.items():
        got = getattr(reading, field)
        if field == "owner_name":
            right = want in (got or "").lower()
        elif field in ("transfer_ids", "account_ids"):
            right = sorted(got) == sorted(want)
        else:
            right = got in want if isinstance(want, list) else got == want
        if not right:
            wrong.append(f"{field} {got!r}, not {want!r}")
    return wrong


async def check_message(reader: Reader, case: dict) -> list[str]:
    reading = await reader.read_message(case["text"], None, [], note)
    wrong = differences(reading, case["expect"])
    if case.get("no_phone") and PHONE.search(reading.summary):
        wrong.append("the summary has a phone number")
    return wrong


async def check_answer(reader: Reader, case: dict) -> list[str]:
    return differences(await reader.read_answer(case["asked"], case["before"], case["text"], [], note), case["expect"])


async def check_question(reader: Reader, writer: Writer, library: Library, case: dict) -> list[str]:
    reading = await reader.read_message(case["text"], None, [], note)
    question = f"{case['text']}\nIn English: {reading.summary}"
    reply, used = await answer_question(writer, library, case["bank"], question, reading.language, NOW, case.get("notices", []), note)
    wrong = []
    if case.get("intent", "QUESTION") != reading.intent and case["documents"]:
        wrong.append(f"read as {reading.intent}")
    if reading.language != "bn" and len(re.findall("[\u0980-\u09ff]", reply)) > MOST_BANGLA_LETTERS:
        wrong.append("the answer is in Bangla letters, the question is not")
    if case.get("show"):
        print(f"{case['text']}\n  -> {reply} {used}")
    if not re.search(case["answer"], reply, re.IGNORECASE) or re.search(case.get("never", "$^"), reply, re.IGNORECASE):
        wrong.append(f"answered from {used}: {reply}")
    return wrong


async def main(kind: str, most_tokens: str = "50000", *only: str) -> None:
    settings = get_settings()
    llm = SavingLlm(settings.llm_base_url, settings.llm_api_key, int(most_tokens))
    reader, writer, library = Reader(llm, settings.llm_model_fast, settings.llm_model_strong), Writer(llm, settings.llm_model_fast), Library.load()
    cases = [c for c in json.loads((HERE / f"{kind}.json").read_text(encoding="utf-8")) if any(words in c.get("id", c["text"]) for words in only or [""])]
    for case in cases:
        case["show"] = bool(only)
    gate = asyncio.Semaphore(AT_ONCE)

    async def check(case: dict) -> tuple[dict, list[str]]:
        async with gate:
            if kind == "questions":
                return case, await check_question(reader, writer, library, case)
            return case, await (check_message if kind == "messages" else check_answer)(reader, case)

    results = await asyncio.gather(*map(check, cases))
    for case, wrong in results:
        if wrong:
            print(f"- {case.get('id', case.get('bank'))}: {case['text'][:90]}\n    " + "\n    ".join(wrong))
    failed = sum(not u.ok for u in spent)
    print(f"{sum(not wrong for _, wrong in results)} of {len(results)} right, {llm.tokens:,} tokens in {llm.calls} LLM calls ({failed} failed), {llm.saved} answers were saved before")
    await llm.aclose()


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:]))
