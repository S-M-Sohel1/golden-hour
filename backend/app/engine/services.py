"""Everything that a case handler needs for one run."""
from dataclasses import dataclass, field
from datetime import timedelta

from app.city import CityClient, CityError
from app.domain.assessment import Lesson
from app.domain.rules import FreezeRule
from app.engine.actions import ActionDesk
from app.engine.clock import CityClock
from app.engine.journal import Journal
from app.engine.ledger import Ledger
from app.engine.models import Case, Reading
from app.engine.reader import Reader
from app.engine.writer import Writer
from app.library import Library
from app.pdf import PdfContent, read_pdf
from app.store import Store


@dataclass
class RunServices:
    run: int
    run_id: str
    city: CityClient
    store: Store
    clock: CityClock
    journal: Journal
    ledger: Ledger
    desk: ActionDesk
    reader: Reader
    writer: Writer
    library: Library
    rules: list[FreezeRule]
    connected: set[str]
    lessons: dict[str, tuple[Lesson, ...]] = field(default_factory=dict)
    cases: dict[int, Case] = field(default_factory=dict)

    def rules_for(self, bank: str, refused: list[str]) -> list[FreezeRule]:
        return [r for r in self.rules if r.bank == bank and r.basis not in refused]

    def rule(self, basis: str) -> FreezeRule | None:
        return next((r for r in self.rules if r.basis == basis), None)

    async def files(self, attachments: list[dict]) -> list[PdfContent]:
        return [read_pdf(await self.city.download(a["url"])) for a in attachments]

    async def ask(self, case: Case, info: str) -> None:
        """Ask the first caller for one thing, once."""
        await self.desk.ensure(case, f"ask:{info}", {"type": "ASK_CALLER", "info": info, "message_id": case.state.first.id})

    async def close(self, case: Case, outcome: str, facts: list[str], report: str, evidence: list[str]) -> None:
        """Tell the caller and the bank, and close the case."""
        reading: Reading = case.state.first.reading
        if case.closing_words is None or case.closing_words[0] != facts:  # Written once, even if closing takes several tries.
            case.closing_words = facts, await self.writer.to_caller(reading.language, facts, self.journal.cost_of(case))
        message = case.closing_words[1]
        body = {"outcome": outcome, "message_to_caller": message, "report_to_bank": report, "evidence": evidence}
        try:
            await self.city.post(self.run_id, f"/cases/{case.city_case_id}/close", body)
        except CityError as error:
            if error.code != "CASE_CLOSED":  # An earlier try worked, although we never got its answer.
                raise
        case.status, case.outcome = "CLOSED", outcome
        await self.store.close_case(case, message, report, self.clock.now())
        await self.store.save_case(case)
        await self.journal.step(case, "CLOSE", f"Closed the case: {outcome.replace('_', ' ').lower()}", report, evidence=evidence)


CLOSE_FROM = timedelta(minutes=8)
CLOSE_ANYWAY = timedelta(minutes=4)
