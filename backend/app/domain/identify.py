"""Finds which transfers a caller is talking about."""
from datetime import datetime, timedelta
from itertools import combinations

from app.domain.records import AccountRecord, Movement
from app.domain.tracing import EVERYDAY_AMOUNT

AROUND = timedelta(hours=1)
SAME_BURST = timedelta(minutes=10)
MAX_CANDIDATES = 10


def unusual_payments(account: AccountRecord, around: datetime) -> list[Movement]:
    """Payments near this time to people the account had never paid before."""
    return [
        m for m in account.movements
        if m.direction == "OUT" and m.amount >= EVERYDAY_AMOUNT and abs(m.at - around) <= AROUND and not account.knew(m)
    ][:MAX_CANDIDATES]


def choose_stolen(named: list[Movement], candidates: list[Movement], claimed: int | None, payments: int | None) -> list[Movement]:
    """Start from the transfers the caller named, and add others the claim points to.

    A caller often names one transfer although several were made, so the claimed total,
    the number of payments and the timing all help to find the rest. A claim below the
    named amount is a mistake and is ignored.
    """
    others = [m for m in candidates if m not in named]
    missing = (claimed or 0) - sum(m.amount for m in named)
    if claimed and missing > claimed * 0.02:
        return named + _adding_up_to(missing, others, tolerance=claimed * 0.02)
    if claimed and named and missing >= -claimed * 0.02:
        return named
    if named and payments and payments > len(named):
        nearest = sorted(others, key=lambda m: abs(m.at - named[0].at))
        return named + nearest[: payments - len(named)]
    if named:
        return named + [m for m in others if abs(m.at - named[0].at) <= SAME_BURST and m.amount >= named[0].amount * 0.25]
    return others if len(others) == 1 else []


def _adding_up_to(total: int, movements: list[Movement], tolerance: float) -> list[Movement]:
    for size in range(1, len(movements) + 1):
        for chosen in combinations(movements, size):
            if abs(sum(m.amount for m in chosen) - total) <= tolerance:
                return list(chosen)
    return []
