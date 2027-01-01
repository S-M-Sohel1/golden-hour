"""Bank records, as plain data that the decision code can read."""
from dataclasses import dataclass
from datetime import date, datetime

CASH = "CASH"


@dataclass(frozen=True)
class Movement:
    """A transfer as seen from one account. `other` is None at an unconnected bank."""
    ref: str
    at: datetime
    direction: str
    amount: int
    other: str | None
    other_bank: str | None = None
    memo: str = ""
    dealt_before: bool | None = None


@dataclass(frozen=True)
class Month:
    month: str
    received: int
    sent: int
    count: int


@dataclass(frozen=True)
class AccountRecord:
    id: str
    bank: str
    type: str
    opened: date
    limited: bool
    months: tuple[Month, ...]
    movements: tuple[Movement, ...]
    balance: int | None = None
    frozen: int = 0
    sim_changed: datetime | None = None
    phone: str | None = None
    customer_id: str | None = None
    freezes: tuple[dict, ...] = ()

    @classmethod
    def from_api(cls, account: dict, transfers: list[dict]) -> "AccountRecord":
        freezes = tuple(account.get("freezes") or account.get("own_freezes") or ())
        sim_changed = account.get("sim_changed")
        return cls(
            id=account["account_id"],
            bank=account["bank"],
            type=account["type"],
            opened=date.fromisoformat(account["opened"]),
            limited=account["view"] == "LIMITED",
            months=tuple(Month(m["month"], m["in"], m["out"], m["count"]) for m in account["monthly"]),
            movements=tuple(sorted((_movement(t) for t in transfers), key=lambda m: m.at)),
            balance=account.get("balance"),
            frozen=sum(f["amount"] for f in freezes if f["status"] in ("ACTIVE", "UNDER_REVIEW", "STARTING")),
            sim_changed=datetime.fromisoformat(sim_changed) if sim_changed else None,
            phone=account.get("phone"),
            customer_id=account.get("customer_id"),
            freezes=freezes,
        )

    def past_months(self, now: datetime) -> list[Month]:
        """Months before this one, without empty ones."""
        return [m for m in self.months if m.month < now.strftime("%Y-%m") and m.count]

    def usual_monthly_income(self, now: datetime) -> int:
        past = self.past_months(now)
        return sum(m.received for m in past) // len(past) if past else 0

    def payments_from(self, sender: str, before: datetime) -> list[Movement]:
        return [m for m in self.movements if m.direction == "IN" and m.other == sender and m.at < before]

    def knew(self, movement: Movement) -> bool:
        """Whether the two accounts had dealt with each other before this transfer."""
        if movement.dealt_before is not None:
            return movement.dealt_before
        return any(m.other == movement.other and m.at < movement.at for m in self.movements)

    @property
    def available(self) -> int | None:
        return None if self.balance is None else max(0, self.balance - self.frozen)


def _movement(transfer: dict) -> Movement:
    hidden = CASH if transfer.get("other_bank") == CASH else None
    return Movement(
        ref=transfer["ref"],
        at=datetime.fromisoformat(transfer["at"]),
        direction=transfer["dir"],
        amount=transfer["amount"],
        other=transfer.get("other", hidden),
        other_bank=transfer.get("other_bank"),
        memo=transfer.get("memo") or "",
        dealt_before=transfer.get("dealt_before"),
    )
