"""Decides whether frozen money can go back to its account owner.

Owning the account is not a reason to release it (BC-M04 2.2): the story about
where the money came from has to agree with the bank's records.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.domain.assessment import Assessment, Signal, is_settled_business
from app.domain.records import AccountRecord, Movement

RELEASE_FROM = 3


@dataclass(frozen=True)
class ReleaseDecision:
    release: bool
    assessment: Assessment


def find_frozen_payment(account: AccountRecord, amount: int) -> Movement | None:
    """The newest payment of exactly this amount, or else the newest that could cover it."""
    received = [m for m in reversed(account.movements) if m.direction == "IN"]
    exact = next((m for m in received if m.amount == amount), None)
    return exact or next((m for m in received if m.amount > amount), None)


def assess_release(account: AccountRecord, payment: Movement, says_regular: bool, sender_suspect: bool, reported_stolen: bool, now: datetime) -> ReleaseDecision:
    """`says_regular`: the owner describes income that repeats, such as a salary or tuition."""
    found = []
    earlier = account.payments_from(payment.other, payment.at) if payment.other else []
    similar = [
        m for m in account.movements
        if m.direction == "IN" and m.at < payment.at - timedelta(days=7) and 0.6 <= m.amount / payment.amount <= 1.5
    ]
    if len(earlier) >= 2:
        found.append(Signal("REGULAR_SENDER", 4, f"the same sender had already paid this account {len(earlier)} times"))
    elif says_regular:
        found.append(Signal("STORY_NOT_SUPPORTED", -3, "the owner describes regular income, but this sender hadn't paid before"))
    if len({m.at.strftime("%Y-%m") for m in similar}) >= 3:
        found.append(Signal("SIMILAR_INCOME", 2, "payments of about this size arrived in at least three earlier months"))
    if is_settled_business(account, payment.amount, now):
        found.append(Signal("SETTLED_BUSINESS", 3, "a business with steady months, and this payment fits them"))
    usual = account.usual_monthly_income(now)
    if payment.amount > usual * 1.5:
        found.append(Signal("UNUSUAL_VOLUME", -2, f"{payment.amount:,} Tk in one payment, against {usual:,} Tk in a usual month"))
    if reported_stolen:
        found.append(Signal("REPORTED_STOLEN", -5, "someone reported this money as stolen, and our own trace led here"))
    if sender_suspect:
        found.append(Signal("SUSPECT_SENDER", -4, "the sender's own account looks like part of a theft"))
    assessment = Assessment(tuple(found))
    return ReleaseDecision(assessment.score >= RELEASE_FROM, assessment)
