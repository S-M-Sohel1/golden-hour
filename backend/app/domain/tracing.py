"""Follows stolen money from account to account. No LLM: same records, same answer."""
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

# Accounts keep receiving and paying small everyday sums on the same night.
# Following those would lead to people who have nothing to do with the theft.
MIN_SHARE_TO_FOLLOW = 0.10
MAX_HOPS = 6
CASH = "CASH"


@dataclass(frozen=True)
class Movement:
    """A transfer as seen from one account. `other` is None at an unconnected bank."""
    ref: str
    at: str
    direction: str
    amount: int
    other: str | None


@dataclass(frozen=True)
class Holding:
    """Stolen money that is still in an account, and the transfer that brought it."""
    account: str
    amount: int
    arrived_by: str
    path: tuple[str, ...]


@dataclass
class Trace:
    holdings: list[Holding] = field(default_factory=list)
    cashed_out: int = 0
    untraceable: int = 0  # Left an unconnected bank, which doesn't say where to.
    hops: list[tuple[str, str, str, int]] = field(default_factory=list)


Movements = Callable[[str], Awaitable[list[Movement]]]


async def trace_money(first_ref: str, source: str, account: str, amount: int, at: str, movements: Movements) -> Trace:
    """Follow `amount`, which reached `account` by transfer `first_ref` at time `at`."""
    trace = Trace(hops=[(first_ref, source, account, amount)])
    threshold = amount * MIN_SHARE_TO_FOLLOW
    pending = [Holding(account, amount, first_ref, (source, account))]
    arrival = {first_ref: at}

    while pending:
        here = pending.pop(0)
        left = here.amount
        for move in sorted(await movements(here.account), key=lambda m: m.at):
            is_later_payment = move.direction == "OUT" and move.at >= arrival[here.arrived_by]
            if not is_later_payment or move.amount < threshold or left == 0:
                continue
            taken = min(left, move.amount)
            left -= taken
            trace.hops.append((move.ref, here.account, move.other or "UNKNOWN", taken))
            if move.other == CASH:
                trace.cashed_out += taken
            elif move.other is None:
                trace.untraceable += taken
            elif move.other in here.path or len(here.path) > MAX_HOPS:
                trace.holdings.append(Holding(move.other, taken, move.ref, here.path))
            else:
                arrival[move.ref] = move.at
                pending.append(Holding(move.other, taken, move.ref, (*here.path, move.other)))
        if left:
            trace.holdings.append(Holding(here.account, left, here.arrived_by, here.path))
    return trace
