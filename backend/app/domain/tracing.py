"""Follows stolen money from account to account. No LLM: same records, same answer."""
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime

from app.domain.records import CASH, Movement

EVERYDAY_AMOUNT = 1000
MAX_HOPS = 6


@dataclass(frozen=True)
class Holding:
    """Stolen money that is still in an account, and the transfer that brought it."""
    account: str
    amount: int
    ref: str
    at: datetime
    path: tuple[str, ...]

    @property
    def sender(self) -> str:
        return self.path[-2]


@dataclass(frozen=True)
class Hop:
    ref: str
    at: datetime
    source: str
    target: str
    amount: int


@dataclass
class Trace:
    holdings: list[Holding] = field(default_factory=list)
    hops: list[Hop] = field(default_factory=list)
    cashed_out: int = 0
    untraceable: int = 0  # Left an unconnected bank, which doesn't say where to.


# Returns the account's transfers, or nothing when the trail should stop there.
Visit = Callable[[Holding], Awaitable[Iterable[Movement]]]


def smallest_to_follow(amount: int) -> int:
    """Accounts make small everyday payments on the same night.

    Following those would lead to people who have nothing to do with the theft.
    """
    return int(min(max(EVERYDAY_AMOUNT, amount * 0.03), amount * 0.5))


async def trace_money(start: Holding, visit: Visit, frozen: Callable[[str], int] = lambda account: 0) -> Trace:
    """`frozen`: how much of the stolen money is already held in an account, and so can't have left."""
    trace = Trace(hops=[Hop(start.ref, start.at, start.sender, start.account, start.amount)])
    smallest = smallest_to_follow(start.amount)
    pending = [start]
    while pending:
        here = pending.pop(0)
        left = here.amount
        can_leave = max(0, here.amount - frozen(here.account))
        for move in sorted(await visit(here), key=lambda m: m.at):
            if move.direction != "OUT" or move.at < here.at or move.amount < smallest or not can_leave:
                continue
            taken = min(can_leave, move.amount)
            left -= taken
            can_leave -= taken
            target = move.other or f"{move.other_bank} (hidden)"
            trace.hops.append(Hop(move.ref, move.at, here.account, target, taken))
            if move.other == CASH:
                trace.cashed_out += taken
            elif move.other is None:
                trace.untraceable += taken
            else:
                arrived = Holding(move.other, taken, move.ref, move.at, (*here.path, move.other))
                in_a_circle = move.other in here.path or len(here.path) > MAX_HOPS
                (trace.holdings if in_a_circle else pending).append(arrived)
        if left:
            trace.holdings.append(Holding(here.account, left, here.ref, here.at, here.path))
    return trace
