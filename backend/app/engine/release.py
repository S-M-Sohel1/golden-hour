"""Works a request to give frozen money back."""
import asyncio
import re

from app.city import CityError
from app.domain.assessment import Context, Verdict, assess
from app.domain.records import AccountRecord, Movement
from app.domain.releases import ReleaseDecision, assess_release, find_frozen_payment
from app.domain.tracing import Holding
from app.engine.models import ActionStatus, Case, Intent
from app.engine.services import RunServices


class ReleaseHandler:
    def __init__(self, services: RunServices):
        self._s = services

    async def advance(self, case: Case) -> None:
        asked_release = case.with_purpose("release:")
        if asked_release:
            return await self._finish_release(case, asked_release[0])
        account = await self._frozen_account(case)
        if account is None:
            return await self._nothing_frozen(case)
        if account.customer_id != case.state.first.customer_id and not await self._proves_identity(case, account):
            return
        await self._s.ask(case, "SOURCE_OF_MONEY")
        if case.actions["ask:SOURCE_OF_MONEY"].open:
            return
        await self._decide(case, account)

    async def _frozen_account(self, case: Case) -> AccountRecord | None:
        """The caller's frozen account, or one they name. The newest freeze of the claimed amount comes first."""
        claimed = case.state.first.reading.amount
        names = dict.fromkeys([*case.state.first.accounts, *case.state.first.reading.account_ids])
        for name in names:
            try:
                account = await self._s.ledger.account(name)
            except CityError:
                continue
            active = [f for f in account.freezes if f["status"] in ("ACTIVE", "UNDER_REVIEW")]
            if active:
                chosen = next((f for f in active if f["amount"] == claimed), active[-1])
                case.state.release_freeze = chosen["freeze_id"]
                return account
        return None

    async def _nothing_frozen(self, case: Case) -> None:
        await self._s.journal.step(case, "CHECK", "No fraud freeze on the caller's accounts", evidence=case.state.first.accounts)
        await self._s.close(
            case, "REJECTED",
            ["We checked your accounts and there is no fraud freeze on them.", "If you still can't use your money, it may be another kind of block, such as a dormant account.", "Your bank's branch or help line can check that."],
            "The caller asked for a release, but no fraud freeze is active on their accounts.", case.state.first.accounts,
        )

    # Is this the owner?

    async def _proves_identity(self, case: Case, account: AccountRecord) -> bool:
        """Someone else's login needs the full check of CN-02: the code from the phone, and the recent activity."""
        await asyncio.gather(
            self._s.desk.ensure(case, "code", {"type": "SEND_CODE", "account_id": account.id}),
            self._s.ask(case, "RECENT_ACTIVITY"),
        )
        if case.actions["code"].open or case.actions["ask:RECENT_ACTIVITY"].open:
            return False
        await self._s.ask(case, "ONE_TIME_CODE")
        if case.actions["ask:ONE_TIME_CODE"].open:
            return False
        answers = {s.info: s for s in case.state.statements}
        code, activity = answers.get("ONE_TIME_CODE"), answers.get("RECENT_ACTIVITY")
        code_matches = bool(code and case.state.code_sent and case.state.code_sent in re.findall(r"\d+", code.text))
        knows_activity = bool(activity) and self._matches_records(activity.reading.amount, activity.reading.transfer_ids, account)
        if code_matches and knows_activity:
            await self._s.journal.step(case, "CHECK", "The caller passed the full identity check", documents=["CN-02"])
            return True
        why = "the code was wrong or missing" if not code_matches else "they couldn't describe the recent activity"
        await self._s.close(
            case, "RELEASE_REFUSED",
            ["We have your request.", "We can't act on this account, because we could not confirm that it is yours.", "The owner should contact the bank from their own login or visit a branch."],
            f"The caller doesn't own {account.id} and failed the identity check: {why}. The freeze stays.", [account.id],
        )
        return False

    @staticmethod
    def _matches_records(amount: int | None, refs: list[str], account: AccountRecord) -> bool:
        recent = account.movements[-10:]
        return any(m.ref in refs or (amount and m.amount == amount) for m in recent)

    # Does the story fit the records?

    async def _decide(self, case: Case, account: AccountRecord) -> None:
        state = case.state
        freeze = next((f for f in account.freezes if f["freeze_id"] == state.release_freeze), None)
        if freeze is None:
            return
        payment = find_frozen_payment(account, freeze["amount"])
        statement = next((s for s in state.statements if s.info == "SOURCE_OF_MONEY"), None)
        if payment is None or statement is None:
            return await self._refuse(case, account, freeze, "no statement or no matching payment was found")
        regular = statement.reading.regular_income or state.first.reading.regular_income
        reported = self._is_reported(account.id)
        suspect_sender = not reported and await self._sender_looks_suspect(payment)
        decision = assess_release(account, payment, regular, suspect_sender, reported, self._s.clock.now())
        await self._s.journal.step(
            case, "DECISION", f"{'Release' if decision.release else 'Keep'} the freeze on {account.id}",
            f"Checked the payment of {payment.amount:,} Tk from {payment.other} on {payment.at:%d %b}. {decision.assessment.explain()}. Score {decision.assessment.score}.",
            evidence=[account.id, payment.ref, statement.evidence_id],
        )
        if not decision.release:
            return await self._refuse(case, account, freeze, decision.assessment.explain())
        await self._s.desk.ensure(case, f"release:{freeze['freeze_id']}", {
            "type": "RELEASE_FREEZE", "freeze_id": freeze["freeze_id"], "reason": self._reason(decision),
            "evidence": [account.id, payment.ref, statement.evidence_id],
        })

    async def _sender_looks_suspect(self, payment: Movement) -> bool:
        """Check the sender the way we check an account in a theft, if the bank shows it to us."""
        if payment.other is None or not payment.other.count("-"):
            return False
        sender = await self._s.ledger.account(payment.other)
        source = next((m for m in reversed(sender.movements) if m.direction == "IN" and m.at <= payment.at and m.amount >= payment.amount * 0.5), None)
        if source is None:
            return False
        holding = Holding(sender.id, source.amount, source.ref, source.at, (source.other or "", sender.id))
        return assess(sender, holding, Context(now=payment.at)).verdict == Verdict.FREEZE

    def _is_reported(self, account: str) -> bool:
        suspects = [c.state.suspects.get(account) for c in self._s.cases.values() if c.kind == Intent.THEFT]
        return any(s and s.verdict == Verdict.FREEZE for s in suspects)

    @staticmethod
    def _reason(decision: ReleaseDecision) -> str:
        return f"The bank records support the owner's explanation: {decision.assessment.explain()}."

    async def _refuse(self, case: Case, account: AccountRecord, freeze: dict, why: str) -> None:
        await self._s.close(
            case, "RELEASE_REFUSED",
            [f"We checked the {freeze['amount']:,} Tk that is frozen in your account.", "The bank's records don't yet support the explanation of where this money came from, so it stays frozen for now.",
             "The rest of your money is free to use.", "You can bring proof to your bank, such as a salary slip or a letter from the sender."],
            f"Freeze {freeze['freeze_id']} of {freeze['amount']:,} Tk on {account.id} stays. Reason: {why}.",
            [account.id, *(s.evidence_id for s in case.state.statements)],
        )

    async def _finish_release(self, case: Case, action) -> None:
        if action.open:
            return
        freeze_id, evidence = action.request["freeze_id"], action.request["evidence"]
        if action.status == ActionStatus.DONE and action.result["status"] == "ACCEPTED":
            facts = ["We checked your account, and your explanation agrees with the bank's records.", "The freeze is lifted and you can use the money now.", "We are sorry for the trouble this caused."]
            return await self._s.close(case, "RELEASED", facts, f"Released {freeze_id}. {action.request['reason']}", evidence)
        reason = (action.result or {}).get("reason", "no answer")
        case.doubt("The records support a release, but the bank refused it.")
        await self._s.close(
            case, "RELEASE_REFUSED", ["We checked your account and asked the bank to lift the freeze.", "The bank has not accepted this yet, so the money is still frozen.", "Please contact your bank and mention this request."],
            f"We asked to release {freeze_id}, but the bank answered: {reason}.", evidence,
        )
