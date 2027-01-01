"""What happens to a freeze request when the bank doesn't answer."""
import asyncio
from datetime import datetime, timedelta

from app.city import OutcomeUnknown
from app.engine.actions import ActionDesk
from app.engine.models import Action, ActionStatus, Case, Intent

NOW = datetime(2027, 1, 1, 23, 0)
FREEZE = {"type": "REQUEST_FREEZE", "account_id": "OH-1", "amount": 25_000}


class FakeCity:
    """Loses the first freeze request, and answers LIST_REQUESTS from a script."""

    def __init__(self):
        self.freezes_sent = 0
        self.actions = 0

    async def start_action(self, run, case, request, key):
        if request["type"] == "REQUEST_FREEZE":
            self.freezes_sent += 1
            if self.freezes_sent == 1:
                raise OutcomeUnknown
        self.actions += 1
        return {"action_id": f"A-{self.actions}", "ready_at": NOW.isoformat()}

    async def get(self, run, path):
        return {"cases": [{"case_id": "K-1", "action_ids": [f"A-{n + 1}" for n in range(self.actions)]}]}


class FakeStore:
    def __init__(self):
        self.ids = 0

    async def add_action(self, case_id, purpose, request):
        self.ids += 1
        return Action(self.ids, purpose, request["type"], request)

    async def save_action(self, action):
        pass


class FakeJournal:
    async def step(self, *args, **kwargs):
        pass


class FakeClock:
    def now(self):
        return NOW + timedelta(minutes=1)


def play(*listings):
    """Lose a request, then show the bank's lists one after another. Returns the action and the city."""
    city, case = FakeCity(), Case(1, Intent.THEFT, None, "K-1")
    desk = ActionDesk(city, "R-1", FakeStore(), FakeJournal(), FakeClock())

    async def go():
        action = await desk.ensure(case, "freeze:OH-1:0", FREEZE)
        assert action.status == ActionStatus.UNKNOWN
        finished = await desk.settle(case)
        for requests in listings:
            listing = [a for a in case.with_purpose("list:") if a.open][0]
            await desk.finish(listing, {"requests": requests})
            finished += await desk.settle(case)
        return action, finished

    return *asyncio.run(go()), city


def received(status, **more):
    return {"account_id": "OH-1", "amount": 25_000, "status": status, **more}


def test_keeps_looking_while_the_bank_says_pending_and_never_asks_twice():
    action, finished, city = play([received("PENDING")], [received("ACCEPTED", freeze_id="FZ-1")])
    assert finished == [action] and action.result["freeze_id"] == "FZ-1"
    assert city.freezes_sent == 1


def test_sends_again_only_when_the_bank_never_got_it():
    action, _, city = play([])
    assert city.freezes_sent == 2 and action.status == ActionStatus.STARTED
