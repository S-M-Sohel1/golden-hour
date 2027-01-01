"""Writes down what the system did and why."""
import logging

from app.engine.clock import CityClock
from app.engine.models import Case
from app.llm import LlmUsage, Recorder
from app.store import Store

log = logging.getLogger(__name__)


class Journal:
    def __init__(self, store: Store, run: int, clock: CityClock):
        self._store = store
        self._run = run
        self._clock = clock

    async def step(
        self, case: Case | None, kind: str, title: str, detail: str = "", *, message_id: str | None = None,
        documents: list[str] | None = None, evidence: list[str] | None = None, failed: bool = False,
    ) -> None:
        log.info("run %s case %s: %s", self._run, case.id if case else "-", title)
        await self._store.add_step(
            self._run, case.id if case else None, message_id, self._clock.now(), kind, title, detail,
            documents or [], evidence or [], failed,
        )

    def cost_of(self, case: Case | None = None, message_id: str | None = None) -> Recorder:
        """A recorder that books LLM calls on this case or message."""
        async def record(usage: LlmUsage) -> None:
            await self._store.add_llm_call(self._run, case.id if case else None, message_id, usage)
        return record
