from datetime import datetime, timedelta

from app.domain.identify import choose_stolen
from app.domain.records import Movement

START = datetime(2027, 1, 1, 23, 3)


def out(ref, amount, minutes=0):
    return Movement(ref, START + timedelta(minutes=minutes), "OUT", amount, f"to-{ref}")


A, B, C, LATER = out("A", 20_000), out("B", 22_000, 1), out("C", 18_000, 2), out("D", 5_000, 40)


def refs(*args):
    return [m.ref for m in choose_stolen(*args)]


def test_finds_the_rest_of_a_claimed_total():
    assert refs([A], [A, B, C, LATER], 60_000, None) == ["A", "B", "C"]


def test_keeps_only_the_named_transfer_when_the_amount_matches():
    assert refs([A], [A, B, C], 20_000, None) == ["A"]


def test_uses_the_number_of_payments():
    assert refs([A], [A, B, C, LATER], None, 2) == ["A", "B"]


def test_ignores_a_claim_below_the_named_amount():
    assert refs([A], [A, B, C, LATER], 10_000, 2) == ["A", "B"]


def test_finds_a_transfer_by_amount_when_none_was_named():
    assert refs([], [A, B, C], 22_000, None) == ["B"]


def test_does_not_guess_between_several():
    assert refs([], [A, B], None, None) == []
