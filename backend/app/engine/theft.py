"""Works a theft case. `advance` looks at where things stand and takes every step that is possible now.

It keeps no plan in memory. Running it again after an event, a minute or a restart
gives the same next steps, and the action desk makes sure that none is taken twice.
"""
import asyncio

from app.domain.assessment import Context, Story, Verdict, assess
from app.domain.identify import choose_stolen, unusual_payments
from app.domain.records import CASH, Movement
from app.domain.rules import FreezePlan, plan_freeze
from app.domain.tracing import EVERYDAY_AMOUNT, Holding, Trace, trace_money
from app.engine.models import Case, FreezeRecord, HopRecord, Intent, Stolen, Suspect
from app.engine.reader import believable_police_report
from app.engine.services import CLOSE_ANYWAY, CLOSE_FROM, RunServices

WATCH_MINUTES = 30
MOST_REQUESTS_PER_ACCOUNT = 6
STATEMENTS = ("HOW_IT_HAPPENED", "AMOUNT_AND_TIME")


class TheftHandler:
    def __init__(self, services: RunServices):
        self._s = services

    async def advance(self, case: Case) -> None:
        if not case.state.stolen and not await self._identify(case):
            return
        await self._ask_for_statement(case)
        holdings = await self._trace(case)
        await self._weigh_unclear_accounts(case)
        if self._s.clock.time_left > CLOSE_ANYWAY:
            await self._freeze(case, holdings)
            await self._look_after_freezes(case)
        await self._close_when_done(case, holdings)

    # Which money was stolen?

    async def _identify(self, case: Case) -> bool:
        state, ledger = case.state, self._s.ledger
        refs = list(dict.fromkeys(ref for reading in state.readings for ref in reading.transfer_ids))
        transfers = [t for t in await asyncio.gather(*(ledger.find_transfer(ref) for ref in refs)) if t]
        own = [a for m in state.messages for a in m.accounts if m.reading.about_self]
        named_by_others = [a for m in state.messages if not m.reading.about_self for a in m.reading.account_ids]
        sources = list(dict.fromkeys([t["from_account"] for t in transfers] or own or named_by_others))
        claimed = next((r.amount for r in reversed(state.readings) if r.amount), None)
        payments = next((r.payments for r in state.readings if r.payments), None)

        found: dict[str, Stolen] = {}
        for source in sources:
            if source == CASH:
                continue
            record = await ledger.account(source)
            named = [m for m in record.movements if m.ref in refs and m.direction == "OUT"]
            around = named[0].at if named else state.first.at
            for m in choose_stolen(named, unusual_payments(record, around), claimed, payments):
                found[m.ref] = Stolen(ref=m.ref, at=m.at, amount=m.amount, sender=source, receiver=m.other or "")
        if not found:
            return await self._ask_which_transfer(case)

        state.stolen = list(found.values())
        says_own = all(m.reading.about_self for m in state.messages)
        state.false_owner = bool(own) and says_own and not {s.sender for s in state.stolen} & set(own)
        if state.false_owner:
            case.doubt("The caller says the money was theirs, but it left an account they don't own.")
        if claimed and abs(claimed - state.total_stolen) > claimed * 0.02:
            case.doubt(f"The caller says {claimed:,} Tk, but the records show {state.total_stolen:,} Tk.")
        await self._s.journal.step(
            case, "FOUND", f"Found {len(found)} reported transfer(s), {state.total_stolen:,} Tk in total",
            "; ".join(f"{s.amount:,} Tk from {s.sender} to {s.receiver} at {s.at:%H:%M}" for s in state.stolen), evidence=list(found),
        )
        return True

    async def _ask_which_transfer(self, case: Case) -> bool:
        """Ask for the most useful things first. Give up only when the caller has nothing more."""
        for group in (("TRANSACTION_ID", "AMOUNT_AND_TIME"), ("RECIPIENT", "PAYMENT_PROOF")):
            await asyncio.gather(*(self._s.ask(case, info) for info in group))
            if any(case.actions[f"ask:{info}"].open for info in group):
                return False
        if self._s.clock.time_left < CLOSE_FROM:
            case.doubt("The reported transfer could not be found.")
            await self._s.close(
                case, "REJECTED",
                ["We have your report.", "We could not find the payment in the bank's records with the details we have.", "Nothing was frozen.", "Please send your bank the transaction id."],
                "No transfer matches the report, and the caller had no further details. Nothing was frozen.", self._statement_ids(case),
            )
        return False

    async def _ask_for_statement(self, case: Case) -> None:
        """Some banks need a statement, and an answer takes 5 minutes, so ask before knowing whether we need it."""
        await self._s.ask(case, "HOW_IT_HAPPENED")
        if "HOW_IT_HAPPENED" in case.state.unanswered:
            await self._s.ask(case, "AMOUNT_AND_TIME")

    # Where is it now, and who has it?

    async def _trace(self, case: Case) -> list[Holding]:
        state = case.state
        phones: set[str] = set()
        seen: dict[str, Suspect] = {}

        async def visit(holding: Holding) -> tuple[Movement, ...]:
            record = await self._s.ledger.account(holding.account)
            result = assess(record, holding, Context(
                now=self._s.clock.now(), story=state.story, chain_phones=frozenset(phones), other_victims=self._other_victims(case, holding.account),
                false_owner=state.false_owner, lessons=self._s.lessons.get(record.bank, ()),
            ))
            if record.phone:
                phones.add(record.phone)
            before = state.suspects.get(holding.account)
            judged = bool(before and before.judged and result.verdict == Verdict.UNSURE)
            suspect = Suspect(
                account=holding.account, bank=record.bank, amount=holding.amount, refs=[holding.ref], score=result.score, judged=judged,
                verdict=before.verdict if judged else result.verdict, reason=before.reason if judged else result.explain(),
                signals=[s.code for s in result.signals],
            )
            if holding.account in seen:
                suspect.amount += seen[holding.account].amount
                suspect.refs = list(dict.fromkeys(seen[holding.account].refs + suspect.refs))
            seen[holding.account] = suspect
            return () if suspect.verdict == Verdict.LEAVE else record.movements

        def held_in(account: str) -> int:
            return sum(f.amount for f in state.freezes.values() if f.account == account and f.holds_money)

        total = Trace()
        for stolen in state.stolen:
            if stolen.receiver == CASH:
                total.cashed_out += stolen.amount
                continue
            trace = await trace_money(Holding(stolen.receiver, stolen.amount, stolen.ref, stolen.at, (stolen.sender, stolen.receiver)), visit, held_in)
            total.holdings += trace.holdings
            total.hops += trace.hops
            total.cashed_out += trace.cashed_out
            total.untraceable += trace.untraceable

        await self._note_changes(case, seen, total)
        state.suspects = seen
        state.hops = [HopRecord(ref=h.ref, at=h.at, source=h.source, target=h.target, amount=h.amount) for h in total.hops]
        state.cashed_out, state.untraceable = total.cashed_out, total.untraceable
        return total.holdings

    def _other_victims(self, case: Case, account: str) -> int:
        mine = {s.sender for s in case.state.stolen}
        others = [
            c for c in self._s.cases.values()
            if c.id != case.id and c.kind == Intent.THEFT and not mine & {s.sender for s in c.state.stolen}
        ]
        return sum(account in c.state.suspects and c.state.suspects[account].verdict != Verdict.LEAVE for c in others)

    async def _note_changes(self, case: Case, seen: dict[str, Suspect], trace: Trace) -> None:
        for account, suspect in seen.items():
            before = case.state.suspects.get(account)
            if not before or before.verdict != suspect.verdict:
                words = {Verdict.FREEZE: "Part of the theft", Verdict.UNSURE: "Not sure about", Verdict.LEAVE: "Leave alone"}[suspect.verdict]
                await self._s.journal.step(
                    case, "DECISION", f"{words}: {account}", f"{suspect.reason}. Score {suspect.score}.", evidence=[account, *suspect.refs],
                )
        known = {h.ref for h in case.state.hops}
        for hop in trace.hops:
            if hop.ref not in known:
                await self._s.journal.step(case, "TRACE", f"{hop.amount:,} Tk went from {hop.source} to {hop.target}", f"At {hop.at:%H:%M}.", evidence=[hop.ref])
        if trace.untraceable:
            case.doubt(f"{trace.untraceable:,} Tk left a bank that isn't connected, so the next account is hidden.")

    async def _weigh_unclear_accounts(self, case: Case) -> None:
        """When the fixed checks can't tell, and the caller has answered, let the LLM weigh the same facts once."""
        if case.actions["ask:HOW_IT_HAPPENED"].open:
            return
        for suspect in case.state.suspects.values():
            if suspect.verdict != Verdict.UNSURE or suspect.judged:
                continue
            holding = Holding(suspect.account, suspect.amount, suspect.refs[0], case.state.stolen[0].at, ("", suspect.account))
            facts = assess(await self._s.ledger.account(suspect.account), holding, Context(now=self._s.clock.now(), story=case.state.story))
            judgement = await self._s.reader.weigh(facts, [r.summary for r in case.state.readings], self._s.journal.cost_of(case))
            suspect.judged = True
            suspect.verdict = Verdict.FREEZE if judgement and judgement.freeze else Verdict.LEAVE
            suspect.reason = judgement.reason if judgement else "No clear sign of theft, so the account is left alone"
            case.doubt(f"The records alone didn't settle whether {suspect.account} is involved.")
            await self._s.journal.step(
                case, "DECISION", f"Weighed the unclear account {suspect.account}: {'freeze' if suspect.verdict == Verdict.FREEZE else 'leave alone'}",
                suspect.reason, evidence=[suspect.account, *suspect.refs],
            )

    # Hold the money

    async def _freeze(self, case: Case, holdings: list[Holding]) -> None:
        by_account: dict[str, list[Holding]] = {}
        for holding in holdings:
            suspect = case.state.suspects.get(holding.account)
            if suspect and suspect.verdict == Verdict.FREEZE:
                by_account.setdefault(holding.account, []).append(holding)
        await asyncio.gather(*(self._freeze_account(case, account, held) for account, held in by_account.items()))

    async def _freeze_account(self, case: Case, account: str, held: list[Holding]) -> None:
        state, record = case.state, await self._s.ledger.account(account)
        await self._s.desk.ensure(case, f"watch:{account}", {"type": "WATCH_ACCOUNT", "account_id": account, "minutes": WATCH_MINUTES})
        requests = case.with_purpose(f"freeze:{account}:")
        frozen = sum(f.amount for f in state.freezes.values() if f.account == account and f.holds_money)
        asked = sum(a.request["amount"] for a in requests if a.open)
        need = sum(h.amount for h in held) - frozen - asked
        if record.available is not None:
            need = min(need, record.available - asked)
        if need < min(EVERYDAY_AMOUNT, state.total_stolen) or len(requests) >= MOST_REQUESTS_PER_ACCOUNT:
            return

        plan = plan_freeze(self._s.rules_for(record.bank, state.refused_rules), record.bank, need, self._s.clock.now(), self._have(case, account))
        if plan is None:
            return case.doubt(f"No document of {record.bank} allows this freeze.")
        if plan.rule.one_request_per_account and requests:
            return case.doubt(f"{record.bank} takes one freeze request per account in a case, so the rest in {account} could not be frozen.")
        if not plan.ready:
            return await self._get_what_is_missing(case, account, need, plan, held)

        channel = {"channel": "NIGHT"} if (plan.channel == "NIGHT") != (record.bank in state.swapped_channel) else {}
        evidence = self._evidence(case, plan.rule.needs + (("APPROVAL",) if account in state.approvals else ()), account, [h.ref for h in held])
        await asyncio.gather(*(
            self._s.desk.ensure(case, f"freeze:{account}:{len(requests) + part}", {
                "type": "REQUEST_FREEZE", "account_id": account, "amount": amount, "basis": plan.rule.basis, "evidence": evidence, **channel,
            })
            for part, amount in enumerate(plan.amounts)
        ))
        await self._s.journal.step(
            case, "REQUEST", f"Asked {record.bank} to freeze {need:,} Tk in {account}" + (f", in {len(plan.amounts)} requests" if len(plan.amounts) > 1 else ""),
            state.suspects[account].reason, documents=[plan.rule.basis], evidence=evidence,
        )

    async def _get_what_is_missing(self, case: Case, account: str, amount: int, plan: FreezePlan, held: list[Holding]) -> None:
        if "APPROVAL" in plan.missing:
            tries = case.with_purpose(f"approve:{account}:")
            if any(a.open for a in tries) or len(tries) > len(case.state.statements) + 1:
                return
            evidence = self._evidence(case, ("TRACE", "ACCOUNT_CHECK", "STATEMENT"), account, [h.ref for h in held])
            await self._s.desk.ensure(case, f"approve:{account}:{len(tries)}", {"type": "ESCALATE", "account_id": account, "amount": amount, "evidence": evidence})

    def _have(self, case: Case, account: str) -> set[str]:
        have = {"TRACE", "ACCOUNT_CHECK"}
        if case.state.statements:
            have.add("STATEMENT")
        if account in case.state.approvals:
            have.add("APPROVAL")
        if self._police_files(case):
            have.add("POLICE_REPORT")
        return have

    def _evidence(self, case: Case, needs: tuple[str, ...], account: str, refs: list[str]) -> list[str]:
        """Only what the document asks for."""
        kinds = {
            "TRACE": refs, "ACCOUNT_CHECK": [account], "STATEMENT": self._statement_ids(case)[:1],
            "APPROVAL": [case.state.approvals[account]] if account in case.state.approvals else [], "POLICE_REPORT": self._police_files(case),
        }
        return [item for need in needs for item in dict.fromkeys(kinds[need])]

    @staticmethod
    def _statement_ids(case: Case) -> list[str]:
        """The caller's own story first, because that is what banks mean by a statement."""
        ordered = sorted(case.state.statements, key=lambda s: STATEMENTS.index(s.info) if s.info in STATEMENTS else len(STATEMENTS))
        return [s.evidence_id for s in ordered]

    @staticmethod
    def _police_files(case: Case) -> list[str]:
        state = case.state
        amounts, refs = {state.total_stolen, *(s.amount for s in state.stolen)}, {s.ref for s in state.stolen}
        reports = [c for c in (*state.statements, *state.messages) if believable_police_report(c, amounts, refs)]
        return [file for report in reports for file in report.files]

    # Keep it held, or give it back

    async def _look_after_freezes(self, case: Case) -> None:
        for freeze in list(case.state.freezes.values()):
            if not freeze.holds_money:
                continue
            suspect = case.state.suspects.get(freeze.account)
            if suspect and suspect.verdict == Verdict.LEAVE:
                await self._give_back(case, freeze, suspect)
            elif freeze.status == "UNDER_REVIEW" or freeze.kind == "TEMPORARY":
                await self._confirm_or_renew(case, freeze)

    async def _confirm_or_renew(self, case: Case, freeze: FreezeRecord) -> None:
        rules = self._s.rules_for(freeze.bank, case.state.refused_rules)
        rule = self._s.rule(freeze.basis) or (rules[0] if rules else None)
        if rule is None:
            return
        needs = tuple(n for n in rule.needs if n != "POLICE_REPORT" or freeze.status == "UNDER_REVIEW")
        limit = rule.police_report_to_confirm_above
        if limit is not None and freeze.amount > limit:
            needs += ("POLICE_REPORT",)
        missing = set(needs) - self._have(case, freeze.account)
        if "POLICE_REPORT" in missing:
            await self._s.ask(case, "POLICE_REPORT")
            self._doubt_police_report(case)
        if not missing:
            tries = case.with_purpose(f"confirm:{freeze.freeze_id}:{rule.basis}:")
            evidence = self._evidence(case, needs, freeze.account, freeze.refs)
            if not any(a.open for a in tries) and not any(a.request["evidence"] == evidence for a in tries):
                await self._s.desk.ensure(case, f"confirm:{freeze.freeze_id}:{rule.basis}:{len(tries)}", {
                    "type": "CONFIRM_FREEZE", "freeze_id": freeze.freeze_id, "basis": rule.basis, "evidence": evidence,
                })
            if any(a.open for a in tries) or not tries:
                return
        if freeze.kind == "TEMPORARY" and freeze.renew_at and freeze.renew_at <= self._s.clock.now():
            await self._s.desk.ensure(case, f"freeze:renew:{freeze.freeze_id}:{freeze.renewals}", {
                "type": "REQUEST_FREEZE", "account_id": freeze.account, "amount": freeze.amount, "basis": rule.basis,
                "evidence": self._evidence(case, rule.needs, freeze.account, freeze.refs),
            })

    def _doubt_police_report(self, case: Case) -> None:
        for statement in case.state.statements:
            if statement.info == "POLICE_REPORT" and statement.files:
                case.doubt("The police report doesn't match the bank's records, so it was not used.")

    async def _give_back(self, case: Case, freeze: FreezeRecord, suspect: Suspect) -> None:
        evidence = [freeze.account, *freeze.refs, *self._statement_ids(case)[:1]]
        await self._s.desk.ensure(case, f"release:{freeze.freeze_id}", {
            "type": "RELEASE_FREEZE", "freeze_id": freeze.freeze_id, "reason": f"New facts show that this account is not part of a theft: {suspect.reason}", "evidence": evidence,
        })

    # Finish

    async def _close_when_done(self, case: Case, holdings: list[Holding]) -> None:
        """A case that holds money stays open until late in the run.

        A closed case can't confirm a freeze again when a bank changes its rule.
        """
        state, left = case.state, self._s.clock.time_left
        busy = any(a.open for a in case.actions.values() if a.type not in ("WATCH_ACCOUNT", "LIST_REQUESTS"))
        last_call = left <= CLOSE_ANYWAY
        if busy and not last_call:
            return
        verdicts = {s.verdict for s in state.suspects.values()}
        money_to_save = any(state.suspects[h.account].verdict != Verdict.LEAVE for h in holdings if h.account in state.suspects)
        holds_money = state.secured() > 0
        if (money_to_save or holds_money) and left > CLOSE_FROM:
            return
        secured, temporary = state.secured("PERMANENT"), state.secured("TEMPORARY")
        innocent = bool(verdicts) and verdicts == {Verdict.LEAVE} and not secured
        outcome = "REJECTED" if innocent else "RECOVERED" if secured >= state.total_stolen * 0.99 else "PARTIAL" if secured else "LOST"
        if temporary:
            case.doubt(f"{temporary:,} Tk is only held for a short time, because the proof to make it permanent didn't come.")
        await self._s.close(case, outcome, self._facts(case, outcome, secured, temporary), self._report(case, outcome, secured, temporary), self._closing_evidence(case))

    def _facts(self, case: Case, outcome: str, secured: int, temporary: int) -> list[str]:
        """What this caller may know. Someone who doesn't own the account learns only that we have the report (CN-02)."""
        state = case.state
        owners_wrote = any(s.sender in m.accounts for s in state.stolen for m in [state.first])
        if not owners_wrote:
            return ["We received the report and looked into it.", "We can share details only with the owner of the account.",
                    "The owner should contact their bank now.", "A police report (GD copy) helps the bank."]
        if outcome == "REJECTED":
            deal = state.story in (Story.DEAL, Story.WRONG_NUMBER)
            return [f"We checked the payment of {state.total_stolen:,} Tk.",
                    "What you described is a disagreement or a mistake, not a theft." if deal else "The bank's records don't show a theft: the payment looks like ordinary business.",
                    "We did not freeze the other account, because that could harm an honest person.",
                    "You can talk to the receiver, or make a complaint at your bank. If you have proof of fraud, send it to your bank."]
        facts = [f"The stolen amount in the bank's records is {state.total_stolen:,} Tk."]
        if secured:
            facts.append(f"{secured:,} Tk is frozen and can't be taken out.")
        if temporary:
            facts.append(f"{temporary:,} Tk is held only for a short time. Your bank needs a police report (GD copy) quickly to keep it held.")
        lost = state.total_stolen - secured - temporary
        if lost > 0:
            facts.append(f"{lost:,} Tk could not be stopped; it was taken out or moved before it could be held.")
        return [*facts, "The bank will contact the customer later about the frozen money." if secured or temporary else "The bank keeps this report on record.",
                "Please make a police report (GD) if you haven't.", "Never share a code or PIN with anyone."]

    def _report(self, case: Case, outcome: str, secured: int, temporary: int) -> str:
        state = case.state
        lines = [
            f"Outcome: {outcome}. Stolen: {state.total_stolen:,} Tk in {len(state.stolen)} transfer(s). Frozen: {secured:,} Tk. Held temporarily: {temporary:,} Tk. "
            f"Cashed out: {state.cashed_out:,} Tk.",
            f"Caller's story ({state.story.lower()}): {state.first.reading.summary}",
            *(f"{s.account} ({s.bank}): {s.verdict.lower()}, score {s.score}. {s.reason}." for s in state.suspects.values()),
            *(f"Freeze {f.freeze_id}: {f.amount:,} Tk in {f.account}, {f.kind.lower()}, {f.status.lower()}, under {f.basis}." for f in state.freezes.values()),
        ]
        if case.unsure:
            lines.append("Not certain: " + " ".join(case.unsure))
        return "\n".join(lines)

    def _closing_evidence(self, case: Case) -> list[str]:
        state = case.state
        return list(dict.fromkeys([*(s.ref for s in state.stolen), *state.suspects, *self._statement_ids(case), *state.approvals.values(), *self._police_files(case)]))
