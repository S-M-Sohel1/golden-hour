import asyncio

from app.domain.tracing import Movement, trace_money


def run(ledger, amount=1000):
    async def movements(account):
        return [Movement(*row) for row in ledger.get(account, [])]
    return asyncio.run(trace_money("T0", "victim", "a", amount, "10:00", movements))


def held(trace):
    return {h.account: h.amount for h in trace.holdings}


def test_money_that_has_not_moved_stays_put():
    assert held(run({})) == {"a": 1000}


def test_follows_a_split_and_counts_cash():
    trace = run({
        "a": [("T1", "10:03", "OUT", 600, "b"), ("T2", "10:04", "OUT", 400, "c")],
        "c": [("T3", "10:09", "OUT", 400, "CASH")],
    })
    assert held(trace) == {"b": 600}
    assert trace.cashed_out == 400


def test_ignores_everyday_and_earlier_payments():
    trace = run({"a": [("T1", "09:00", "OUT", 900, "old"), ("T2", "10:05", "OUT", 20, "bill")]})
    assert held(trace) == {"a": 1000}


def test_never_traces_more_than_was_stolen():
    assert held(run({"a": [("T1", "10:03", "OUT", 5000, "b")]})) == {"b": 1000}


def test_unconnected_bank_hides_the_next_account():
    assert run({"a": [("T1", "10:03", "OUT", 1000, None)]}).untraceable == 1000


def test_money_going_in_a_circle_ends():
    trace = run({
        "a": [("T1", "10:03", "OUT", 1000, "b")],
        "b": [("T2", "10:05", "OUT", 1000, "a")],
    })
    assert sum(held(trace).values()) == 1000
