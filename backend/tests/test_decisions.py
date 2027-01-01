from datetime import date, datetime, timedelta

from app.domain.assessment import Context, Lesson, Story, Verdict, assess
from app.domain.records import AccountRecord, Month, Movement
from app.domain.releases import assess_release, find_frozen_payment
from app.domain.tracing import Holding

NOW = datetime(2027, 1, 1, 23, 10)
STOLEN_AT = NOW - timedelta(minutes=10)


def account(kind="PERSONAL", usual=7_000, movements=(), **more):
    months = tuple(Month(f"2026-{m:02}", usual, usual, 8) for m in range(7, 13))
    return AccountRecord("X-1", "BCB", kind, date(2021, 1, 1), False, months, tuple(movements), balance=50_000, **more)


def paid(amount=20_000, when=STOLEN_AT, sender="victim", memo="", ref="T0"):
    return Movement(ref, when, "IN", amount, sender, "BCB", memo)


def monthly(sender, amount):
    return [paid(amount, datetime(2026, m, 5), sender, ref=f"M{m}") for m in range(8, 13)]


def verdict(record, amount=20_000, path=("victim", "X-1"), **context):
    return assess(record, Holding("X-1", amount, "T0", STOLEN_AT, path), Context(NOW, **context)).verdict


def test_sudden_large_payment_from_a_stranger_is_frozen():
    assert verdict(account(movements=[paid()]), story=Story.TRICKED) == Verdict.FREEZE


def test_old_account_with_a_normal_history_can_still_be_sold_to_the_crew():
    strangers = [paid(9_000, NOW - timedelta(hours=h), f"s{h}", ref=f"S{h}") for h in (1, 2, 3)]
    record = account("SALARY", 40_000, [paid(), *strangers], sim_changed=NOW - timedelta(days=3))
    assert verdict(record, story=Story.UNAUTHORISED) == Verdict.FREEZE


def test_honest_shop_is_left_alone_even_when_the_money_was_stolen():
    shop = account("BUSINESS", 50_000, [paid(memo="phone baki")])
    assert verdict(shop, story=Story.UNAUTHORISED) == Verdict.LEAVE
    assert verdict(shop, path=("victim", "mule", "X-1"), story=Story.TRICKED) == Verdict.LEAVE


def test_working_agent_is_left_alone():
    assert verdict(account("AGENT", 60_000, [paid()]), path=("victim", "mule", "X-1")) == Verdict.LEAVE


def test_regular_payment_is_not_a_theft():
    record = account(usual=25_000, movements=[*monthly("victim", 20_000), paid()])
    assert verdict(record, story=Story.UNAUTHORISED) == Verdict.LEAVE


def test_sim_change_alone_is_not_a_reason():
    record = account("SALARY", 40_000, [paid()], sim_changed=NOW - timedelta(days=1))
    assert verdict(record) != Verdict.FREEZE


def test_officer_correction_changes_a_similar_decision():
    record = account(movements=[paid()])
    signals = frozenset({"FIRST_PAYMENT", "UNUSUAL_VOLUME"})
    lesson = Lesson(None, signals, Verdict.LEAVE, "festival gifts")
    assert verdict(record) == Verdict.UNSURE
    assert verdict(record, lessons=(lesson,)) == Verdict.LEAVE


def release(record, amount, **more):
    payment = find_frozen_payment(record, amount)
    return assess_release(record, payment, **{"says_regular": True, "sender_suspect": False, "reported_stolen": False, "now": NOW, **more}).release


def test_tuition_from_a_regular_payer_is_released():
    assert release(account(usual=20_000, movements=[*monthly("parent", 8_000), paid(8_000, sender="parent")]), 8_000)


def test_reported_money_is_never_released():
    record = account(usual=20_000, movements=[*monthly("parent", 8_000), paid(8_000, sender="parent")])
    assert not release(record, 8_000, reported_stolen=True)


def test_salary_from_someone_who_never_paid_before_stays_frozen():
    assert not release(account("SALARY", 17_000, [*monthly("employer", 16_500), paid(28_000, sender="stranger")]), 28_000)
