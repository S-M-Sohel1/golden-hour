"""Reads cases for the portals."""
import asyncpg

from app.domain.assessment import Verdict
from app.engine.models import CaseState
from app.library import Library
from app.portal.views import CaseView, bank_of

CASE_COLUMNS = """c.id, c.run, r.run_id, c.city_case_id, c.kind, c.status, c.outcome, c.summary, c.urgent, c.unsure, c.banks, c.opened_at,
    c.closed_at, c.state, COALESCE((SELECT sum(cost_usd) FROM golden.llm_calls l WHERE l.case_id = c.id), 0)::float8 AS cost_usd"""


async def latest_run(pool: asyncpg.Pool) -> int | None:
    return await pool.fetchval("SELECT max(id) FROM golden.runs")


async def list_cases(pool: asyncpg.Pool, run: int | None, bank: str | None) -> list[dict]:
    rows = await pool.fetch(
        f"""SELECT {CASE_COLUMNS} FROM golden.cases c JOIN golden.runs r ON r.id = c.run
            WHERE c.run = $1 AND ($2::text IS NULL OR $2 = ANY(c.banks)) ORDER BY c.status = 'OPEN' DESC, c.id DESC""",
        run, bank,
    )
    return [_overview(row, bank) for row in rows]


def _overview(row: asyncpg.Record, bank: str | None) -> dict:
    state = CaseState.model_validate(row["state"])
    view = CaseView(state, bank)
    return {
        **{key: row[key] for key in ("id", "run", "run_id", "city_case_id", "kind", "status", "outcome", "urgent", "banks", "opened_at", "closed_at", "cost_usd")},
        "summary": view.customer_text(row["summary"]), "unsure": [view.text(u) for u in row["unsure"]],
        "stolen": state.total_stolen, "secured": state.secured("PERMANENT"), "temporary": state.secured("TEMPORARY"),
        "cashed_out": state.cashed_out,
    }


async def case_details(pool: asyncpg.Pool, library: Library, case_id: int, bank: str | None) -> dict | None:
    """None when the case doesn't exist or doesn't involve this bank: the answer is the same for both."""
    row = await pool.fetchrow(
        f"""SELECT {CASE_COLUMNS}, c.message_to_caller, c.report_to_bank FROM golden.cases c JOIN golden.runs r ON r.id = c.run
            WHERE c.id = $1 AND ($2::text IS NULL OR $2 = ANY(c.banks))""",
        case_id, bank,
    )
    if row is None:
        return None
    state = CaseState.model_validate(row["state"])
    view = CaseView(state, bank)
    steps = await pool.fetch("SELECT id, at, kind, title, detail, documents, evidence, failed FROM golden.steps WHERE case_id = $1 ORDER BY id", case_id)
    calls = await pool.fetch(
        """SELECT purpose, model, count(*)::int AS calls, sum(input_tokens + output_tokens)::int AS tokens, sum(cost_usd)::float8 AS cost_usd
           FROM golden.llm_calls WHERE case_id = $1 GROUP BY purpose, model ORDER BY cost_usd DESC""", case_id,
    )
    corrections = await pool.fetch("SELECT account_id, was, should_be, reason, created_at FROM golden.corrections WHERE case_id = $1 AND ($2::text IS NULL OR bank = $2)", case_id, bank)
    run_documents = await pool.fetch("SELECT document FROM golden.run_rules WHERE run = $1", row["run"])
    titles = {d["id"]: d["title"] for d in [*library.documents.values(), *(r["document"] for r in run_documents)]}
    cited = sorted({d for step in steps for d in step["documents"]})
    return {
        **_overview(row, bank),
        "messages": [
            {"id": m.id, "bank": m.bank, "at": m.at, "customer": view.customer_text(m.customer_name), "text": view.customer_text(m.text), "files": len(m.files)}
            for m in state.messages
        ],
        "steps": [view.step(dict(step)) for step in steps],
        "suspects": [
            {**s.model_dump(exclude={"refs"}), "account": view.account(s.account), "reason": view.text(s.reason), "mine": s.bank == bank}
            for s in state.suspects.values()
        ],
        "freezes": [{**f.model_dump(include={"freeze_id", "bank", "amount", "kind", "basis", "status"}), "account": view.account(f.account)} for f in state.freezes.values()],
        "map": _money_map(state, view),
        "documents": [{"id": d, "title": titles.get(d, d)} for d in cited],
        "llm_calls": [dict(c) for c in calls],
        "linked": await _linked_cases(pool, row["run"], case_id, state, bank),
        "corrections": [dict(c) for c in corrections],
        "message_to_caller": view.customer_text(row["message_to_caller"]),
        "report_to_bank": view.report(row["report_to_bank"]),
    }


def _money_map(state: CaseState, view: CaseView) -> list[dict]:
    frozen = {}
    for freeze in state.freezes.values():
        if freeze.holds_money:
            frozen[freeze.account] = frozen.get(freeze.account, 0) + freeze.amount
    return [
        {
            "ref": hop.ref, "at": hop.at, "amount": hop.amount, "from": view.account(hop.source), "from_bank": bank_of(hop.source),
            "to": view.account(hop.target), "to_bank": bank_of(hop.target), "frozen": frozen.get(hop.target, 0),
            # Two hidden accounts at one bank must stay two boxes, so each has a key that reveals nothing.
            "from_key": f"n{_position(state, hop.source)}", "to_key": f"n{_position(state, hop.target)}",
        }
        for hop in state.hops
    ]


def _position(state: CaseState, account: str) -> int:
    return list(dict.fromkeys(name for hop in state.hops for name in (hop.source, hop.target))).index(account)


async def _linked_cases(pool: asyncpg.Pool, run: int, case_id: int, state: CaseState, bank: str | None) -> list[dict]:
    """Other victims whose money went through the same accounts."""
    mine = {a for a, s in state.suspects.items() if s.verdict != Verdict.LEAVE}
    linked = []
    for row in await pool.fetch("SELECT id, state, banks FROM golden.cases WHERE run = $1 AND id <> $2 AND kind = 'THEFT'", run, case_id):
        other = CaseState.model_validate(row["state"])
        shared = sorted(mine & {a for a, s in other.suspects.items() if s.verdict != Verdict.LEAVE})
        if shared:
            view, may_open = CaseView(state, bank), bank is None or bank in row["banks"]
            linked.append({"case_id": row["id"] if may_open else None, "shared_accounts": [view.account(a) for a in shared], "stolen": other.total_stolen if may_open else None})
    return linked
