"""Decides whether an account is part of a theft.

Every signal adds or removes points and keeps its reason in words. No single signal
is enough to freeze (CN-03), and signs of an honest account count as much as bad ones.
"""
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path

from app.domain.records import AccountRecord, Movement
from app.domain.tracing import EVERYDAY_AMOUNT, Holding

ORDINARY = json.loads((Path(__file__).parents[1] / "data" / "ordinary_activity.json").read_text(encoding="utf-8"))

FREEZE_FROM = 4
LEAVE_UP_TO = 0
TONIGHT = timedelta(hours=12)
DEAL_MEMO = re.compile(r"baki|dhar|bill|rent|bhara|invoice|order|kena|salary|beton|tuition|fee|বাকি|ভাড়া|বেতন", re.I)


class Verdict(StrEnum):
    FREEZE = "FREEZE"
    UNSURE = "UNSURE"
    LEAVE = "LEAVE"


class Story(StrEnum):
    """What the caller says happened. Only a claim."""
    TRICKED = "TRICKED"
    UNAUTHORISED = "UNAUTHORISED"
    DEAL = "DEAL"
    WRONG_NUMBER = "WRONG_NUMBER"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class Signal:
    code: str
    points: int
    reason: str


@dataclass(frozen=True)
class Lesson:
    """An officer's correction of an earlier decision."""
    account: str | None
    signals: frozenset[str]
    should_be: Verdict
    reason: str


@dataclass(frozen=True)
class Context:
    now: datetime
    story: Story = Story.UNKNOWN
    chain_phones: frozenset[str] = frozenset()
    other_victims: int = 0
    false_owner: bool = False
    lessons: tuple[Lesson, ...] = ()


@dataclass(frozen=True)
class Assessment:
    signals: tuple[Signal, ...]

    @property
    def score(self) -> int:
        return sum(signal.points for signal in self.signals)

    @property
    def verdict(self) -> Verdict:
        if self.score >= FREEZE_FROM:
            return Verdict.FREEZE
        return Verdict.LEAVE if self.score <= LEAVE_UP_TO else Verdict.UNSURE

    def explain(self) -> str:
        return "; ".join(f"{s.reason} ({s.points:+d})" for s in self.signals) or "nothing stands out"


def assess(account: AccountRecord, holding: Holding, context: Context) -> Assessment:
    arrival = next((m for m in account.movements if m.ref == holding.ref), None)
    found = [
        *_about_the_payment(account, holding, arrival, context),
        *_about_the_account(account, holding, context),
        *_signs_of_honesty(account, holding, arrival, context),
    ]
    return Assessment(tuple(found + _learned(account, found, context.lessons)))


def _about_the_payment(account: AccountRecord, holding: Holding, arrival: Movement | None, context: Context) -> list[Signal]:
    found = []
    if arrival and not account.knew(arrival):
        found.append(Signal("FIRST_PAYMENT", 1, "the sender had never paid this account before"))
    if len(holding.path) > 2:
        found.append(Signal("FROM_SUSPECT", 2, f"the money came on from {holding.sender}, another account in this trail"))
    usual = account.usual_monthly_income(context.now)
    if holding.amount > usual * 1.5:
        found.append(Signal("UNUSUAL_VOLUME", 2, f"{holding.amount:,} Tk in one payment, against {usual:,} Tk in a usual month"))
    largest = ORDINARY[account.bank].get(account.type, (None, None))[1]
    if largest and holding.amount > largest:
        found.append(Signal("ABOVE_RANGE", 1, f"above the usual largest payment of {largest:,} Tk for this kind of account"))
    if context.story in (Story.TRICKED, Story.UNAUTHORISED):
        found.append(Signal("THEFT_STORY", 1, "the caller describes a theft"))
    return found


def _about_the_account(account: AccountRecord, holding: Holding, context: Context) -> list[Signal]:
    found = []
    later = [m for m in account.movements if m.direction == "OUT" and holding.at <= m.at <= holding.at + timedelta(hours=1)]
    if sum(m.amount for m in later if m.amount >= EVERYDAY_AMOUNT) >= holding.amount * 0.7:
        found.append(Signal("FAST_EXIT", 2, "most of the money left again within an hour"))
    strangers = {
        m.other or m.ref for m in account.movements
        if m.direction == "IN" and m.amount >= EVERYDAY_AMOUNT and context.now - TONIGHT <= m.at and not account.knew(m)
    }
    if len(strangers) >= 3 and account.type not in ("AGENT", "BUSINESS"):
        found.append(Signal("MANY_NEW_SENDERS", 2, f"{len(strangers)} people paid it for the first time tonight"))
    if account.sim_changed and context.now - account.sim_changed < timedelta(days=7):
        found.append(Signal("SIM_CHANGED", 1, "its SIM was changed in the last 7 days"))
    if (context.now.date() - account.opened).days < 90:
        found.append(Signal("NEW_ACCOUNT", 1, "opened less than 90 days ago"))
    if account.phone and account.phone in context.chain_phones:
        found.append(Signal("SHARED_PHONE", 1, "shares its phone number with another account in this trail"))
    if context.other_victims:
        found.append(Signal("OTHER_VICTIMS", 3, f"money from {context.other_victims} other reported theft(s) also came here"))
    return found


def _signs_of_honesty(account: AccountRecord, holding: Holding, arrival: Movement | None, context: Context) -> list[Signal]:
    found = []
    earlier = len(account.payments_from(holding.sender, holding.at))
    if earlier >= 2:
        found.append(Signal("REGULAR_SENDER", -4, f"the same sender had already paid it {earlier} times"))
    if is_settled_business(account, holding.amount, context.now):
        found.append(Signal("SETTLED_BUSINESS", -4, f"a business since {account.opened.year} with steady months, and this payment fits them"))
    if is_working_agent(account, context.now):
        found.append(Signal("WORKING_AGENT", -5, "a real agent: money flows both ways every month"))
    if arrival and DEAL_MEMO.search(arrival.memo):
        found.append(Signal("DEAL_MEMO", -1, f'the payment note says "{arrival.memo}"'))
    if context.story in (Story.DEAL, Story.WRONG_NUMBER):
        found.append(Signal("NOT_A_THEFT_STORY", -4, "the caller describes a deal or a mistake, not a theft"))
    if context.false_owner:
        found.append(Signal("FALSE_OWNER", -3, "the caller says the money was theirs, but it left someone else's account"))
    return found


def is_settled_business(account: AccountRecord, amount: int, now: datetime) -> bool:
    a_year_old = (now.date() - account.opened).days > 365
    steady = len(account.past_months(now)) >= 4
    return account.type == "BUSINESS" and a_year_old and steady and amount <= account.usual_monthly_income(now)


def is_working_agent(account: AccountRecord, now: datetime) -> bool:
    past = account.past_months(now)
    both_ways = [m for m in past if min(m.received, m.sent) >= 0.5 * max(m.received, m.sent)]
    return account.type == "AGENT" and len(past) >= 4 and len(both_ways) == len(past)


def _learned(account: AccountRecord, found: list[Signal], lessons: tuple[Lesson, ...]) -> list[Signal]:
    """Apply the closest officer correction: the same account, or nearly the same signals."""
    codes = {signal.code for signal in found}
    for lesson in lessons:
        alike = lesson.signals and len(codes & lesson.signals) / len(codes | lesson.signals) >= 0.75
        if lesson.account == account.id or alike:
            points = 3 if lesson.should_be == Verdict.FREEZE else -3
            return [Signal("OFFICER_CORRECTION", points, f'an officer corrected a similar decision: "{lesson.reason}"')]
    return []
