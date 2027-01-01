"""What we remember about a case. Everything here is saved, so a restart loses nothing."""
import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.domain.assessment import Story, Verdict


class Intent(StrEnum):
    THEFT = "THEFT"
    RELEASE = "RELEASE"
    ACCOUNT_INFO = "ACCOUNT_INFO"
    COURT_ORDER = "COURT_ORDER"
    QUESTION = "QUESTION"
    OTHER = "OTHER"


class Reading(BaseModel):
    """What the LLM understood from a caller's words or files. Only a claim."""
    intent: Intent = Intent.OTHER
    language: str = "banglish"
    about_self: bool = True
    owner_name: str | None = None
    account_ids: list[str] = Field(default_factory=list)
    transfer_ids: list[str] = Field(default_factory=list)
    amount: int | None = None
    payments: int | None = None
    story: Story = Story.UNKNOWN
    regular_income: bool = False
    gives_orders: bool = False
    police_report: bool = False
    summary: str = ""
    search_words: list[str] = Field(default_factory=list)


class CallerMessage(BaseModel):
    id: str
    bank: str
    customer_id: str
    customer_name: str
    accounts: list[str]
    text: str
    at: datetime
    files: list[str] = Field(default_factory=list)
    reading: Reading


class Statement(BaseModel):
    evidence_id: str
    info: str
    text: str
    files: list[str] = Field(default_factory=list)
    reading: Reading


class Stolen(BaseModel):
    ref: str
    at: datetime
    amount: int
    sender: str
    receiver: str


class Suspect(BaseModel):
    account: str
    bank: str
    amount: int = 0
    refs: list[str] = Field(default_factory=list)
    verdict: Verdict
    score: int
    reason: str
    signals: list[str] = Field(default_factory=list)
    judged: bool = False


class FreezeRecord(BaseModel):
    freeze_id: str
    account: str
    bank: str
    amount: int
    kind: str
    basis: str
    status: str = "ACTIVE"
    refs: list[str] = Field(default_factory=list)
    renew_at: datetime | None = None
    renewals: int = 0

    @property
    def holds_money(self) -> bool:
        return self.status in ("ACTIVE", "UNDER_REVIEW")


class HopRecord(BaseModel):
    ref: str
    at: datetime
    source: str
    target: str
    amount: int


class CaseState(BaseModel):
    messages: list[CallerMessage]
    statements: list[Statement] = Field(default_factory=list)
    unanswered: list[str] = Field(default_factory=list)  # What callers said they don't have.
    stolen: list[Stolen] = Field(default_factory=list)
    suspects: dict[str, Suspect] = Field(default_factory=dict)
    hops: list[HopRecord] = Field(default_factory=list)
    cashed_out: int = 0
    untraceable: int = 0
    freezes: dict[str, FreezeRecord] = Field(default_factory=dict)
    approvals: dict[str, str] = Field(default_factory=dict)
    refused_rules: list[str] = Field(default_factory=list)
    swapped_channel: list[str] = Field(default_factory=list)
    false_owner: bool = False
    police_checked: dict[str, bool] = Field(default_factory=dict)
    code_sent: str | None = None
    release_freeze: str | None = None

    @property
    def first(self) -> CallerMessage:
        return self.messages[0]

    @property
    def readings(self) -> list[Reading]:
        return [m.reading for m in self.messages] + [s.reading for s in self.statements]

    @property
    def story(self) -> Story:
        """The latest thing a caller said about what happened."""
        told = [r.story for r in self.readings if r.story != Story.UNKNOWN]
        return told[-1] if told else Story.UNKNOWN

    @property
    def total_stolen(self) -> int:
        return sum(s.amount for s in self.stolen)

    def secured(self, *kinds: str) -> int:
        return sum(f.amount for f in self.freezes.values() if f.holds_money and f.kind in (kinds or ("TEMPORARY", "PERMANENT")))


class ActionStatus(StrEnum):
    PLANNED = "PLANNED"    # Saved, not sent yet.
    UNKNOWN = "UNKNOWN"    # Sent, but no answer: it may have worked.
    STARTED = "STARTED"
    DONE = "DONE"
    FAILED = "FAILED"


@dataclass
class Action:
    id: int
    purpose: str  # Unique in its case, so the same step is never taken twice.
    type: str
    request: dict
    status: ActionStatus = ActionStatus.PLANNED
    city_action_id: str | None = None
    ready_at: datetime | None = None
    result: dict | None = None

    @property
    def open(self) -> bool:
        return self.status not in (ActionStatus.DONE, ActionStatus.FAILED)


@dataclass
class Case:
    id: int
    kind: Intent
    state: CaseState
    city_case_id: str | None = None
    status: str = "OPEN"
    outcome: str | None = None
    unsure: list[str] = field(default_factory=list)
    actions: dict[str, Action] = field(default_factory=dict)
    closing_words: tuple[list[str], str] | None = None  # The facts, and the message made from them.
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    @property
    def closed(self) -> bool:
        return self.status != "OPEN"

    def with_purpose(self, prefix: str) -> list[Action]:
        return [a for p, a in self.actions.items() if p.startswith(prefix)]

    def being_frozen(self, account: str) -> int:
        """Taka in freeze requests that have no answer yet.

        A renewal counts only after the freeze it renews has ended. Until then it would count the same money twice.
        """
        total = 0
        for action in self.with_purpose("freeze:"):
            if not action.open or action.request["account_id"] != account:
                continue
            renewed = self.state.freezes.get(action.purpose.split(":")[2]) if action.purpose.startswith("freeze:renew:") else None
            if renewed is None or not renewed.holds_money:
                total += action.request["amount"]
        return total

    def doubt(self, text: str) -> None:
        if text not in self.unsure:
            self.unsure.append(text)
