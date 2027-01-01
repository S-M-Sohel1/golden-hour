"""One active run: takes its events and keeps its cases moving."""
import asyncio
import logging
from datetime import datetime

from app.city import CityError, OutcomeUnknown
from app.domain.assessment import Story
from app.engine.answers import Answers
from app.engine.guess import says_money_is_stuck
from app.engine.models import Action, ActionStatus, CallerMessage, Case, CaseState, Intent
from app.engine.release import ReleaseHandler
from app.engine.results import add_statement, apply_result
from app.engine.services import RunServices
from app.engine.theft import TheftHandler

log = logging.getLogger(__name__)
TRIES_PER_EVENT = 3
TICKS_PER_CITY_MINUTE = 3
SHORTEST_TICK = 1.0


class Session:
    def __init__(self, services: RunServices):
        self.services = services
        self._answers = Answers(services)
        self._handlers = {Intent.THEFT: TheftHandler(services), Intent.RELEASE: ReleaseHandler(services)}
        self._choosing_case = asyncio.Lock()
        self._in_work: set[int] = set()
        self._ticker: asyncio.Task | None = None
        self._moving: set[asyncio.Task] = set()
        self._on = {
            "MESSAGE": self._on_message, "ACTION_RESULT": self._on_action_result, "CALLER_UPDATE": self._on_caller_update,
            "TRANSFER_SEEN": self._on_transfer, "FREEZE_LAPSED": self._on_lapse, "RULE_CHANGE": self._on_rule_change, "RUN_ENDED": self._on_end,
        }

    def start(self) -> None:
        self._ticker = asyncio.create_task(self._tick())

    async def stop(self) -> None:
        """Cases that are being worked on may finish what they are doing."""
        if self._ticker:
            self._ticker.cancel()

    async def handle(self, event: dict) -> None:
        """Handle an event once. One that keeps failing is given up, so it can't block the run."""
        if event["n"] in self._in_work:
            return
        self._in_work.add(event["n"])
        handler = self._on.get(event["kind"])
        for attempt in range(1, TRIES_PER_EVENT + 1):
            try:
                if handler:
                    await handler(event)
                break
            except Exception as error:  # Anything may fail here, and the other cases must go on.
                log.exception("event %s %s failed, attempt %s", event["n"], event["kind"], attempt)
                if attempt == TRIES_PER_EVENT:
                    await self.services.journal.step(None, "ERROR", f"Gave up on event {event['n']} ({event['kind']})", str(error), message_id=event.get("id"), failed=True)
                await asyncio.sleep(attempt)
        await self.services.store.mark_processed(self.services.run, event["n"])

    async def _tick(self) -> None:
        """Move every case on, each on its own, so that a slow one can't hold up the others."""
        pause = max(SHORTEST_TICK, self.services.clock.seconds_per_minute / TICKS_PER_CITY_MINUTE)
        while True:
            await asyncio.sleep(pause)
            try:
                store = self.services.store
                self.services.lessons = {bank: await store.lessons(bank) for bank in ("BCB", "DOEL", "NEON", "OHB", "SKY")}
                for case in self.services.cases.values():
                    moving = asyncio.create_task(self._advance(case))
                    self._moving.add(moving)
                    moving.add_done_callback(self._moved)
            except Exception:
                log.exception("tick failed")

    def _moved(self, task: asyncio.Task) -> None:
        self._moving.discard(task)
        if not task.cancelled() and task.exception():
            log.error("a case could not move on", exc_info=task.exception())

    async def _advance(self, case: Case) -> None:
        if case.closed or case.lock.locked():
            return
        async with case.lock:
            await self._advance_locked(case)

    async def _advance_locked(self, case: Case) -> None:
        if case.closed:
            return
        before = case.state.model_dump_json(), list(case.unsure), case.status, case.city_case_id
        try:
            if case.city_case_id is None:
                await self._open_in_city(case)
            for action in await self.services.desk.settle(case):
                await apply_result(self.services, case, action)
            await self._handlers[case.kind].advance(case)
        except (CityError, OutcomeUnknown) as error:
            log.warning("case %s waits: %s", case.id, error)
        finally:
            if before != (case.state.model_dump_json(), case.unsure, case.status, case.city_case_id):
                await self.services.store.save_case(case)

    # Messages

    async def _on_message(self, event: dict) -> None:
        s = self.services
        files = await s.files(event["attachments"])
        reading = await s.reader.read_message(event["text"], event["transfer_ref"], files, s.journal.cost_of(message_id=event["id"]))
        customer = event["customer"]
        message = CallerMessage(
            id=event["id"], bank=event["bank"], customer_id=customer["id"], customer_name=customer["name"], accounts=customer["accounts"],
            text=event["text"], at=datetime.fromisoformat(event["at"]), files=[a["id"] for a in event["attachments"]], reading=reading,
        )
        await self._check_intent(message)
        await s.store.save_message(s.run, message)
        if reading.gives_orders:
            await s.journal.step(None, "WARNING", "The message tries to give the system orders", "Orders in messages are ignored.", message_id=message.id)
        if message.reading.intent not in self._handlers:
            return await self._answers.reply_to(message)
        async with self._choosing_case:
            case, joined = await self._choose_case(message)
        await s.store.put_in_case(s.run, message.id, case.id)
        await s.store.move_llm_calls_to_case(s.run, message.id, case.id)
        await s.journal.step(case, "MESSAGE", f"{message.customer_name} wrote through {message.bank}", reading.summary, message_id=message.id, evidence=message.files)
        if joined and not reading.about_self:
            await self._answers.report_received(message)
        await self._advance(case)

    async def _check_intent(self, message: CallerMessage) -> None:
        """"Hold this money", "free my money" and "why can't I use it" are easy to confuse, so the bank's records settle it."""
        intent = message.reading.intent
        if intent != Intent.RELEASE and not (intent in (Intent.QUESTION, Intent.OTHER) and says_money_is_stuck(message.text)):
            return
        accounts = [await self.services.ledger.account(name) for name in message.accounts]
        if any(f["status"] in ("ACTIVE", "UNDER_REVIEW") for account in accounts for f in account.freezes):
            message.reading.intent = Intent.RELEASE
            return
        if intent != Intent.RELEASE:
            return
        sent = {m.ref for account in accounts for m in account.movements if m.direction == "OUT"}
        if sent & set(message.reading.transfer_ids) or message.reading.story in (Story.TRICKED, Story.UNAUTHORISED):
            message.reading.intent = Intent.THEFT

    async def _choose_case(self, message: CallerMessage) -> tuple[Case, bool]:
        """Put a message about the same matter in the same case, whoever wrote it."""
        s = self.services
        same = next((c for c in s.cases.values() if any(m.id == message.id for m in c.state.messages)), None)
        if same:
            return same, False
        related = next((c for c in s.cases.values() if not c.closed and is_same_matter(c, message)), None)
        if related is None:
            case = await s.store.add_case(s.run, message.reading.intent, CaseState(messages=[message]), s.clock.now())
            s.cases[case.id] = case
            return case, False
        async with related.lock:
            messages = related.state.messages
            messages.insert(0 if message.reading.about_self else len(messages), message)  # The owner's own words come first.
            try:
                await s.city.post(s.run_id, f"/cases/{related.city_case_id}/messages", {"message_id": message.id})
            except CityError as error:
                if error.code != "MESSAGE_IN_CASE":
                    raise
            await s.store.save_case(related)
        return related, True

    async def _open_in_city(self, case: Case) -> None:
        try:
            opened = await self.services.city.post(self.services.run_id, "/cases", {"message_ids": [m.id for m in case.state.messages]})
            case.city_case_id = opened["case_id"]
        except CityError as error:
            if error.code != "MESSAGE_IN_CASE" or not error.case_id:
                raise
            case.city_case_id = error.case_id  # An earlier request worked, although we never got its answer.

    # Everything else

    async def _on_action_result(self, event: dict) -> None:
        case, action = await self._find_action(event["action_id"])
        if case is None or action is None:
            return
        async with case.lock:
            if action.open:
                await self.services.desk.finish(action, event["result"])
                await apply_result(self.services, case, action)
                await self.services.store.save_case(case)
            await self._advance_locked(case)

    async def _find_action(self, action_id: str) -> tuple[Case | None, Action | None]:
        """Also finds the action when the answer to our request was lost."""
        cases = self.services.cases.values()
        for case in cases:
            for action in case.actions.values():
                if action.city_action_id == action_id:
                    return case, action
        found = await self.services.city.get(self.services.run_id, f"/actions/{action_id}")
        case = next((c for c in cases if c.city_case_id == found["case_id"]), None)
        waiting = [a for a in case.actions.values() if a.type == found["type"] and a.status == ActionStatus.UNKNOWN] if case else []
        if waiting:
            waiting[0].city_action_id = action_id
        return case, waiting[0] if waiting else None

    async def _on_caller_update(self, event: dict) -> None:
        for case in self.services.cases.values():
            if any(m.id == event["message_id"] for m in case.state.messages):
                async with case.lock:
                    await add_statement(self.services, case, event["info"], event)
                    await self.services.store.save_case(case)
                    await self._advance_locked(case)

    async def _on_transfer(self, event: dict) -> None:
        self.services.ledger.forget(event["account_id"])
        await asyncio.gather(*(self._advance(c) for c in self.services.cases.values() if event["account_id"] in c.state.suspects))

    async def _on_lapse(self, event: dict) -> None:
        for case in self.services.cases.values():
            freeze = case.state.freezes.get(event["freeze_id"])
            if freeze:
                freeze.status = "LAPSED"
                self.services.ledger.forget(freeze.account)
                await self.services.journal.step(case, "FREEZE", f"The temporary freeze of {freeze.amount:,} Tk in {freeze.account} ended", "It was not confirmed in time.", failed=True)
                await self.services.store.save_case(case)
                await self._advance(case)

    async def _on_rule_change(self, event: dict) -> None:
        s, document = self.services, event["document"]
        if document["body"] is None:
            document["body"] = (await s.files([document["attachment"]]))[0].text
        rule, summary = await s.reader.read_rule(document, event["bank"], s.rule(event["withdrawn"]), s.journal.cost_of())
        await s.store.add_run_rule(s.run, event["withdrawn"], document, rule.to_dict() if rule else None)
        s.rules = [r for r in s.rules if r.basis != event["withdrawn"]] + ([rule] if rule else [])
        s.library = s.library.with_change(document, event["withdrawn"])
        await s.journal.step(None, "RULE", f"{event['bank']} replaced {event['withdrawn']} with {document['id']}", summary, documents=[event["withdrawn"], document["id"]])
        for case in s.cases.values():
            for freeze in case.state.freezes.values():
                if freeze.freeze_id in event["freezes_under_review"]:
                    freeze.status = "UNDER_REVIEW"
                    await s.journal.step(case, "RULE", f"The freeze in {freeze.account} is under review", f"{document['id']} replaced {event['withdrawn']}, so it must be confirmed again.", documents=[document["id"]])
            await self._advance(case)

    async def _on_end(self, event: dict) -> None:
        await self.stop()
        for case in self.services.cases.values():
            if not case.closed:
                case.status = "UNFINISHED"
                await self.services.journal.step(case, "ERROR", "The run ended before this case was closed", failed=True)
                await self.services.store.save_case(case)
        await self.services.store.end_run(self.services.run)


def is_same_matter(case: Case, message: CallerMessage) -> bool:
    if case.kind != message.reading.intent:
        return False
    state, reading = case.state, message.reading
    known_refs = {s.ref for s in state.stolen} | {ref for r in state.readings for ref in r.transfer_ids}
    if reading.transfer_ids and known_refs:
        return bool(known_refs & set(reading.transfer_ids))
    amounts = {r.amount for r in state.readings if r.amount} | {state.total_stolen} - {0}
    same_amount = not reading.amount or not amounts or reading.amount in amounts
    writes_again = any(m.customer_id == message.customer_id for m in state.messages)
    about_known_person = any(
        is_same_name(reading.owner_name, m.customer_name) or is_same_name(m.reading.owner_name, message.customer_name) for m in state.messages
    )
    return same_amount and (writes_again or about_known_person)


def is_same_name(mentioned: str | None, full_name: str) -> bool:
    words = set((mentioned or "").casefold().split())
    return bool(words) and words <= set(full_name.casefold().split())
