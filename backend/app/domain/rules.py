"""Turns a bank's freeze rule into requests the bank will accept."""
import json
from dataclasses import asdict, dataclass
from datetime import datetime, time
from pathlib import Path

RULES_FILE = Path(__file__).parents[1] / "data" / "freeze_rules.json"


@dataclass(frozen=True)
class FreezeRule:
    """One document that allows a freeze. New documents in a run become one of these too."""
    bank: str
    basis: str
    needs: tuple[str, ...]
    max_per_request: int | None = None
    max_total: int | None = None
    approval_above: int | None = None
    one_request_per_account: bool = False
    temporary_minutes: int | None = None
    police_report_to_confirm_above: int | None = None
    night_from: str | None = None
    night_until: str | None = None

    @classmethod
    def from_dict(cls, fields: dict) -> "FreezeRule":
        return cls(**{**fields, "needs": tuple(fields["needs"])})

    def to_dict(self) -> dict:
        return asdict(self)

    def is_night(self, now: datetime) -> bool:
        if not (self.night_from and self.night_until):
            return False
        start, end = time.fromisoformat(self.night_from), time.fromisoformat(self.night_until)
        clock = now.time()
        return start <= clock < end if start < end else clock >= start or clock < end


@dataclass(frozen=True)
class FreezePlan:
    rule: FreezeRule
    amounts: tuple[int, ...]
    missing: tuple[str, ...]
    channel: str | None

    @property
    def ready(self) -> bool:
        return not self.missing


def load_rules() -> list[FreezeRule]:
    return [FreezeRule.from_dict(entry) for entry in json.loads(RULES_FILE.read_text(encoding="utf-8"))]


def plan_freeze(rules: list[FreezeRule], bank: str, amount: int, sent_at: datetime, have: set[str]) -> FreezePlan | None:
    """Pick the rule that can be used soonest. None means no document allows this freeze."""
    usable = [r for r in rules if r.bank == bank and (r.max_total is None or amount <= r.max_total)]
    plans = [_plan(rule, amount, sent_at, have) for rule in usable]
    return min(plans, key=lambda p: (len(p.missing), p.rule.temporary_minutes is not None), default=None)


def _plan(rule: FreezeRule, amount: int, sent_at: datetime, have: set[str]) -> FreezePlan:
    needs = set(rule.needs)
    if rule.approval_above is not None and amount > rule.approval_above:
        needs.add("APPROVAL")
    return FreezePlan(
        rule=rule,
        amounts=_split(amount, rule.max_per_request),
        missing=tuple(sorted(needs - have)),
        channel="NIGHT" if rule.is_night(sent_at) else None,
    )


def _split(amount: int, limit: int | None) -> tuple[int, ...]:
    if limit is None or amount <= limit:
        return (amount,)
    full, rest = divmod(amount, limit)
    return (limit,) * full + ((rest,) if rest else ())
