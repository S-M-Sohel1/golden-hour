"""Puts the result of a finished action into the case."""
from datetime import timedelta

from app.engine.actions import describe
from app.engine.models import Action, Case, FreezeRecord, Statement
from app.engine.services import RunServices

# NB-C14 promises 30 minutes, but the bank ended such a freeze after 20. A renewal takes
# about 6 minutes, so asking after 6 leaves room for a slow bank, one more try or a restart.
RENEW_AFTER = timedelta(minutes=6)


async def apply_result(services: RunServices, case: Case, action: Action) -> None:
    handler = HANDLERS.get(action.type)
    if handler and action.result:
        await handler(services, case, action)


async def add_statement(services: RunServices, case: Case, info: str, answer: dict) -> None:
    """A caller answered, now or later. Every answer is evidence, but only a claim."""
    if any(s.evidence_id == answer["evidence_id"] for s in case.state.statements):
        return
    attachments = answer.get("attachments") or []
    files = await services.files(attachments)
    reading = await services.reader.read_answer(info, case.state.first.reading.summary, answer.get("text") or "", files, services.journal.cost_of(case))
    case.state.statements.append(Statement(
        evidence_id=answer["evidence_id"], info=info, text=answer.get("text") or "", files=[a["id"] for a in attachments], reading=reading,
    ))
    if info in case.state.unanswered:
        case.state.unanswered.remove(info)
    if reading.gives_orders:
        await services.journal.step(case, "WARNING", "The answer tries to give the system orders", "Orders from callers are ignored.")
    await services.journal.step(
        case, "ANSWER", f"The caller answered: {info.replace('_', ' ').lower()}", reading.summary, evidence=[answer["evidence_id"]],
    )


async def _answered(services: RunServices, case: Case, action: Action) -> None:
    info, status = action.request["info"], action.result["status"]
    if status == "AVAILABLE":
        return await add_statement(services, case, info, action.result)
    if info not in case.state.unanswered:
        case.state.unanswered.append(info)
    later = "The caller will send it if they get it." if status == "LATER" else "The caller doesn't have it."
    await services.journal.step(case, "ANSWER", f"No {info.replace('_', ' ').lower()} yet" if status == "LATER" else f"No {info.replace('_', ' ').lower()}", later)


async def _freeze_result(services: RunServices, case: Case, action: Action) -> None:
    request, result, state = action.request, action.result, case.state
    if result["status"] != "ACCEPTED":
        return await _rejected(services, case, action)
    temporary = result.get("kind") == "TEMPORARY"
    renew_at = services.clock.now() + RENEW_AFTER if temporary else None
    freeze = state.freezes.get(result["freeze_id"])
    if freeze:
        freeze.status, freeze.renew_at, freeze.renewals = "ACTIVE", renew_at, freeze.renewals + 1
    else:
        freeze = FreezeRecord(
            freeze_id=result["freeze_id"], account=request["account_id"], bank=(await services.ledger.account(request["account_id"])).bank,
            amount=request["amount"], kind=result.get("kind", "PERMANENT"), basis=request["basis"],
            refs=[e for e in request["evidence"] if e.startswith("TX-")], renew_at=renew_at,
        )
        state.freezes[freeze.freeze_id] = freeze
    services.ledger.forget(freeze.account)
    title = f"{'Renewed the' if result.get('renewed') else 'Froze'} {freeze.amount:,} Tk {'freeze ' if result.get('renewed') else ''}in {freeze.account}"
    detail = "Temporary. The system renews it until it can be confirmed." if temporary else "Permanent."
    await services.journal.step(case, "FREEZE", title, detail, documents=[freeze.basis], evidence=request["evidence"])


async def _rejected(services: RunServices, case: Case, action: Action) -> None:
    """Learn from the reason, so that the next request is a different one."""
    request, state, reason = action.request, case.state, action.result.get("reason", "")
    account = request.get("account_id", "")
    if reason == "BASIS_INVALID" and request.get("basis") not in state.refused_rules:
        state.refused_rules.append(request["basis"])
    if reason == "POLICE_REPORT_REQUIRED" and action.type == "REQUEST_FREEZE":
        state.refused_rules.append(request["basis"])
    if reason == "WRONG_CHANNEL":
        bank = (await services.ledger.account(account)).bank
        (state.swapped_channel.remove if bank in state.swapped_channel else state.swapped_channel.append)(bank)
    if account:
        services.ledger.forget(account)
    await services.journal.step(
        case, "REJECTED", f"The bank refused to {describe(action)}", f"Reason: {reason.replace('_', ' ').lower()}.",
        documents=[request["basis"]] if request.get("basis") else [], evidence=request.get("evidence", []), failed=True,
    )


async def _confirm_result(services: RunServices, case: Case, action: Action) -> None:
    freeze = case.state.freezes.get(action.request["freeze_id"])
    if action.result["status"] != "ACCEPTED":
        return await _rejected(services, case, action)
    if freeze:
        freeze.kind, freeze.status, freeze.basis, freeze.renew_at = "PERMANENT", "ACTIVE", action.request["basis"], None
        await services.journal.step(
            case, "FREEZE", f"Confirmed the freeze of {freeze.amount:,} Tk in {freeze.account}", "It is permanent now.",
            documents=[freeze.basis], evidence=action.request["evidence"],
        )


async def _release_result(services: RunServices, case: Case, action: Action) -> None:
    if action.result["status"] != "ACCEPTED":
        return await _rejected(services, case, action)
    freeze_id = action.request["freeze_id"]
    for other in services.cases.values():
        if freeze_id in other.state.freezes:
            other.state.freezes[freeze_id].status = "RELEASED"
    await services.journal.step(case, "RELEASE", f"Released the freeze {freeze_id}", action.request["reason"], evidence=action.request["evidence"])


async def _approval_result(services: RunServices, case: Case, action: Action) -> None:
    if action.result["status"] != "APPROVED":
        return await _rejected(services, case, action)
    case.state.approvals[action.request["account_id"]] = action.result["evidence_id"]
    await services.journal.step(
        case, "APPROVAL", f"The bank approved a freeze of {action.request['amount']:,} Tk in {action.request['account_id']}",
        evidence=[action.result["evidence_id"]],
    )


async def _code_result(services: RunServices, case: Case, action: Action) -> None:
    case.state.code_sent = action.result["code"]
    await services.journal.step(case, "CHECK", "Sent a one-time code to the account's registered phone")


HANDLERS = {
    "ASK_CALLER": _answered,
    "REQUEST_FREEZE": _freeze_result,
    "CONFIRM_FREEZE": _confirm_result,
    "RELEASE_FREEZE": _release_result,
    "ESCALATE": _approval_result,
    "SEND_CODE": _code_result,
}
