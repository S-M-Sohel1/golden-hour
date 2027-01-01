"""Receives the city's events and hands them to the right run. Picks up again after a restart."""
import asyncio
import logging
from datetime import datetime

from app.city import CityClient, CityError, OutcomeUnknown
from app.config import Settings
from app.domain.rules import FreezeRule, load_rules
from app.engine.actions import ActionDesk
from app.engine.clock import CityClock
from app.engine.journal import Journal
from app.engine.ledger import Ledger
from app.engine.reader import Reader
from app.engine.services import RunServices
from app.engine.session import Session
from app.engine.writer import Writer
from app.library import Library
from app.llm import Llm
from app.store import Store

log = logging.getLogger(__name__)


class Engine:
    def __init__(self, settings: Settings, store: Store, library: Library):
        self._city_url = settings.city_url
        self._store = store
        self._library = library
        self._city = CityClient(settings.city_url, settings.city_key)
        self._llm = Llm(settings.llm_base_url, settings.llm_api_key)
        self._reader = Reader(self._llm, settings.llm_model_fast, settings.llm_model_strong)
        self._writer = Writer(self._llm, settings.llm_model_fast)
        self._sessions: dict[int, Session] = {}
        self._opening = asyncio.Lock()
        self._tasks: set[asyncio.Task] = set()

    def start(self) -> None:
        self._spawn(self._resume())

    async def stop(self) -> None:
        for session in self._sessions.values():
            await session.stop()
        for task in list(self._tasks):
            task.cancel()
        await self._city.aclose()
        await self._llm.aclose()

    async def receive(self, event: dict) -> None:
        """Save the event, and do the work afterwards."""
        run, is_new = await self._store.save_event(self._city_url, event)
        if is_new:
            self._spawn(self._handle(run, event))

    async def _handle(self, run: int, event: dict) -> None:
        if event["kind"] == "BANK_JOINED":
            await self._city.post(event["run_id"], f"/banks/{event['bank']}/connect", {"token": event["token"]})
            return await self._store.mark_processed(run, event["n"])
        session = await self._session(run, event["run_id"])
        if session is None:
            return  # The run hasn't started. RUN_STARTED picks this event up.
        if event["kind"] == "RUN_STARTED":
            await self._store.mark_processed(run, event["n"])
            await asyncio.gather(*(session.handle(waiting) for waiting in await self._store.waiting_events(run)))
        else:
            await session.handle(event)

    async def _session(self, run: int, run_id: str) -> Session | None:
        async with self._opening:
            if run not in self._sessions:
                started = await self._store.start_event(run)
                if started is None:
                    return None
                self._sessions[run] = await self._open_session(run, run_id, started)
            return self._sessions[run]

    async def _open_session(self, run: int, run_id: str, started: dict) -> Session:
        ends_at = datetime.fromisoformat(started["ends_at"])
        await self._store.start_run(run, datetime.fromisoformat(started["starts_at"]), ends_at, started["seconds_per_minute"])
        now = (await self._city.get(run_id, ""))["at"]
        clock = CityClock(datetime.fromisoformat(now), ends_at, started["seconds_per_minute"])
        journal = Journal(self._store, run, clock)
        rules, library = load_rules(), self._library
        for change in await self._store.run_rules(run):
            rules = [r for r in rules if r.basis != change["withdrawn"]] + ([FreezeRule.from_dict(change["rule"])] if change["rule"] else [])
            library = library.with_change(change["document"], change["withdrawn"])
        services = RunServices(
            run=run, run_id=run_id, city=self._city, store=self._store, clock=clock, journal=journal,
            ledger=Ledger(self._city, run_id, clock), desk=ActionDesk(self._city, run_id, self._store, journal, clock),
            reader=self._reader, writer=self._writer, library=library, rules=rules,
            connected=set(await self._store.connected_banks(run)), cases={c.id: c for c in await self._store.cases(run)},
        )
        session = Session(services)
        session.start()
        return session

    async def _resume(self) -> None:
        """After a restart: read what we missed from the city's inbox, then finish what was waiting."""
        for run in await self._store.unfinished_runs(self._city_url):
            try:
                for event in (await self._city.get(run["run_id"], "/inbox", after=0))["events"]:
                    await self.receive(event)
                session = await self._session(run["id"], run["run_id"])
                if session:
                    log.info("resumed run %s (%s)", run["id"], run["run_id"])
                    await session.services.journal.step(None, "RESTART", "The service restarted and caught up", "It read the missed events from the city and went on.")
                    await asyncio.gather(*(session.handle(event) for event in await self._store.waiting_events(run["id"])))
            except CityError as error:
                if error.status == 404:
                    await self._store.end_run(run["id"])
                log.warning("run %s can't be resumed: %s", run["id"], error)
            except OutcomeUnknown as error:
                log.warning("the city doesn't answer: %s", error)

    def _spawn(self, work) -> None:
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._finished)

    def _finished(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception():
            log.error("background work failed", exc_info=task.exception())
