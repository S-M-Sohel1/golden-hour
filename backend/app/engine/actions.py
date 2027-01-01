"""Starts actions so that each one happens once, whatever fails on the way.

An action is saved before it is sent. If no answer comes, we look at what the city
recorded before asking again, because the first request may have worked.
"""
from datetime import datetime, timedelta

from app.city import CityClient, CityError, OutcomeUnknown
from app.engine.clock import CityClock
from app.engine.journal import Journal
from app.engine.models import Action, ActionStatus, Case
from app.store import Store

LATE_BY = timedelta(minutes=2)
MAX_SENDS = 3


class ActionDesk:
    def __init__(self, city: CityClient, run_id: str, store: Store, journal: Journal, clock: CityClock):
        self._city = city
        self._run_id = run_id
        self._store = store
        self._journal = journal
        self._clock = clock
        self._sends: dict[int, int] = {}

    async def ensure(self, case: Case, purpose: str, request: dict) -> Action:
        """Start this action unless the case already has it."""
        if purpose not in case.actions:
            case.actions[purpose] = await self._store.add_action(case.id, purpose, request)
            await self._send(case, case.actions[purpose])
        return case.actions[purpose]

    async def settle(self, case: Case) -> list[Action]:
        """Deal with actions that got no answer. Returns the ones that turn out to be finished."""
        finished = []
        for action in list(case.actions.values()):
            if action.status == ActionStatus.PLANNED:
                await self._send(case, action)
            elif action.status == ActionStatus.UNKNOWN:
                await self._find_out(case, action)
                if action.status == ActionStatus.DONE:
                    finished.append(action)
            late = action.status == ActionStatus.STARTED and self._clock.now() > action.ready_at + LATE_BY
            if late and await self._read_result(action):
                finished.append(action)
        return finished

    async def finish(self, action: Action, result: dict) -> None:
        action.status, action.result = ActionStatus.DONE, result
        await self._store.save_action(action)

    async def _send(self, case: Case, action: Action) -> None:
        self._sends[action.id] = self._sends.get(action.id, 0) + 1
        try:
            started = await self._city.start_action(self._run_id, case.city_case_id, action.request, f"{case.id}:{action.purpose}")
        except OutcomeUnknown:
            action.status = ActionStatus.UNKNOWN
            await self._journal.step(
                case, "RETRY", f"No answer to {describe(action)}",
                "It may or may not have worked, so the system checks before it asks again.", failed=True,
            )
        except CityError as error:
            bank_is_down = error.status in (429, 503)
            if not bank_is_down:
                action.status, action.result = ActionStatus.FAILED, {"status": "REJECTED", "reason": error.code}
            title = f"The bank is down for {describe(action)}" if bank_is_down else f"Could not start {describe(action)}"
            await self._journal.step(case, "RETRY" if bank_is_down else "ACTION", title, str(error), failed=True)
        else:
            self._adopt(action, started["action_id"], started["ready_at"])
        await self._store.save_action(action)

    async def _find_out(self, case: Case, action: Action) -> None:
        """Compare the city's list of our actions with ours. One that we don't know is the lost one."""
        run = await self._city.get(self._run_id, "")
        listed = next((c["action_ids"] for c in run["cases"] if c["case_id"] == case.city_case_id), [])
        known = {a.city_action_id for a in case.actions.values()}
        for action_id in listed:
            if action_id in known:
                continue
            found = await self._city.get(self._run_id, f"/actions/{action_id}")
            if found["type"] == action.type:
                self._adopt(action, action_id, found["ready_at"])
                await self._store.save_action(action)
                await self._journal.step(case, "RETRY", f"Found the lost request: {describe(action)}", f"The city has it as {action_id}.")
                return
        if action.type == "REQUEST_FREEZE" and not await self._bank_never_got_it(case, action):
            return
        if self._sends.get(action.id, 0) < MAX_SENDS:
            await self._journal.step(case, "RETRY", f"Sending again: {describe(action)}", "The city has no trace of the first request.")
            await self._send(case, action)

    async def _bank_never_got_it(self, case: Case, action: Action) -> bool:
        """Ask the banks which freeze requests they received, again and again while ours is pending.

        False while we don't know yet, or if the bank has the request.
        """
        prefix = f"list:{action.purpose}:{self._sends.get(action.id, 0)}:"
        listings = case.with_purpose(prefix)
        if listings and listings[-1].open:
            return False
        if listings and listings[-1].status == ActionStatus.DONE:
            received = self._same_request(case, action, listings[-1].result["requests"])
            if received is None:
                return True
            if received["status"] != "PENDING":
                await self.finish(action, received)
                await self._journal.step(case, "RETRY", f"The bank did get the lost request: {describe(action)}", f"Its answer was: {received['status'].lower()}.")
                return False
        await self.ensure(case, f"{prefix}{len(listings)}", {"type": "LIST_REQUESTS"})
        return False

    @staticmethod
    def _same_request(case: Case, action: Action, requests: list[dict]) -> dict | None:
        adopted = {a.result["freeze_id"] for a in case.with_purpose("freeze:") if a.result and a.result.get("freeze_id")}
        wanted = action.request["account_id"], action.request["amount"]
        return next((r for r in requests if (r["account_id"], r["amount"]) == wanted and r.get("freeze_id") not in adopted), None)

    async def _read_result(self, action: Action) -> bool:
        found = await self._city.get(self._run_id, f"/actions/{action.city_action_id}")
        if found["result"] is None:
            return False
        await self.finish(action, found["result"])
        return True

    @staticmethod
    def _adopt(action: Action, city_action_id: str, ready_at: str) -> None:
        action.status = ActionStatus.STARTED
        action.city_action_id = city_action_id
        action.ready_at = datetime.fromisoformat(ready_at)


def describe(action: Action) -> str:
    target = action.request.get("account_id") or action.request.get("freeze_id") or action.request.get("info") or ""
    amount = f" {action.request['amount']:,} Tk" if "amount" in action.request else ""
    return f"{action.type.replace('_', ' ').lower()}{amount} {target}".strip()
