import asyncio
from datetime import datetime

from app.domain.records import Movement
from app.domain.tracing import Holding, trace_money


def at(clock):
    return datetime.fromisoformat(f"2027-01-01T{clock}")


def run(ledger, amount=100_000, frozen=None):
    async def visit(holding):
        return [Movement(ref, at(clock), *rest) for ref, clock, *rest in ledger.get(holding.account, [])]
    return asyncio.run(trace_money(Holding("a", amount, "T0", at("10:00"), ("victim", "a")), visit, lambda account: (frozen or {}).get(account, 0)))


def held(trace):
    return {h.account: h.amount for h in trace.holdings}


def test_money_that_has_not_moved_stays_put():
    assert held(run({})) == {"a": 100_000}


def test_follows_a_split_and_counts_cash():
    trace = run({
        "a": [("T1", "10:03", "OUT", 60_000, "b"), ("T2", "10:04", "OUT", 40_000, "c")],
        "c": [("T3", "10:09", "OUT", 40_000, "CASH")],
    })
    assert held(trace) == {"b": 60_000}
    assert trace.cashed_out == 40_000


def test_ignores_everyday_and_earlier_payments():
    trace = run({"a": [("T1", "09:00", "OUT", 90_000, "old"), ("T2", "10:05", "OUT", 900, "bill")]})
    assert held(trace) == {"a": 100_000}


def test_frozen_money_has_not_left():
    trace = run({"a": [("T1", "10:30", "OUT", 12_000, "CASH")]}, frozen={"a": 100_000})
    assert (held(trace), trace.cashed_out) == ({"a": 100_000}, 0)


def test_never_traces_more_than_was_stolen():
    assert held(run({"a": [("T1", "10:03", "OUT", 500_000, "b")]})) == {"b": 100_000}


def test_unconnected_bank_hides_the_next_account():
    assert run({"a": [("T1", "10:03", "OUT", 100_000, None, "SKY")]}).untraceable == 100_000


def test_money_going_in_a_circle_ends():
    trace = run({
        "a": [("T1", "10:03", "OUT", 100_000, "b")],
        "b": [("T2", "10:05", "OUT", 100_000, "a")],
    })
    assert sum(held(trace).values()) == 100_000
