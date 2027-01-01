"""The bank portal: only what concerns the officer's own bank."""
from datetime import date

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.domain.assessment import Verdict
from app.engine.models import CaseState
from app.portal.auth import Officer, Pool
from app.portal.cases import case_details, latest_run, list_cases
from app.portal.views import bank_of

router = APIRouter(prefix="/api/bank", tags=["bank"])


class Notice(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    body: str = Field(min_length=2, max_length=1500)


class Correction(BaseModel):
    account: str
    should_be: Verdict
    reason: str = Field(min_length=5, max_length=500)


@router.get("/runs")
async def runs(officer: Officer, pool: Pool) -> list[dict]:
    rows = await pool.fetch(
        """SELECT r.id, r.run_id, r.status, count(c.id)::int AS cases FROM golden.runs r JOIN golden.cases c ON c.run = r.id
           WHERE $1 = ANY(c.banks) GROUP BY r.id ORDER BY r.id DESC LIMIT 20""", officer.bank,
    )
    return [dict(row) for row in rows]


@router.get("/cases")
async def cases(officer: Officer, pool: Pool, run: int | None = None) -> list[dict]:
    return await list_cases(pool, run or await latest_run(pool), officer.bank)


@router.get("/cases/{case_id}")
async def case(case_id: int, officer: Officer, pool: Pool, request: Request) -> dict:
    found = await case_details(pool, request.app.state.library, case_id, officer.bank)
    if found is None:
        raise HTTPException(404, "No such case for your bank.")
    return found


@router.get("/freezes")
async def freezes(officer: Officer, pool: Pool, run: int | None = None) -> list[dict]:
    rows = await pool.fetch("SELECT id, state FROM golden.cases WHERE run = $1 AND $2 = ANY(banks) ORDER BY id DESC", run or await latest_run(pool), officer.bank)
    return [
        {"case_id": row["id"], **f.model_dump(include={"freeze_id", "account", "amount", "kind", "basis", "status"})}
        for row in rows for f in CaseState.model_validate(row["state"]).freezes.values() if f.bank == officer.bank
    ]


@router.post("/cases/{case_id}/corrections", status_code=201)
async def correct(case_id: int, form: Correction, officer: Officer, pool: Pool) -> dict:
    """An officer says that a decision about an account at their own bank was wrong."""
    state = await pool.fetchval("SELECT state FROM golden.cases WHERE id = $1 AND $2 = ANY(banks)", case_id, officer.bank)
    suspect = CaseState.model_validate(state).suspects.get(form.account) if state else None
    if suspect is None or bank_of(form.account) != officer.bank:
        raise HTTPException(404, "You can correct decisions about your own bank's accounts.")
    if form.should_be not in (Verdict.FREEZE, Verdict.LEAVE) or form.should_be == suspect.verdict:
        raise HTTPException(422, "Choose the decision that would have been right.")
    signals = [s for s in suspect.signals if s != "OFFICER_CORRECTION"]
    await pool.execute(
        """INSERT INTO golden.corrections (case_id, bank, account_id, signals, was, should_be, reason, created_by)
           VALUES ($1, $2, $3, $4, $5, $6, $7, $8)""",
        case_id, officer.bank, form.account, signals, suspect.verdict, form.should_be, form.reason, officer.id,
    )
    return {"saved": True}


@router.get("/documents")
async def documents(officer: Officer, request: Request) -> list[dict]:
    """The bank's own documents, to read only."""
    found = [d for d in request.app.state.library.documents.values() if d["issuer"] in (officer.bank, "CITY")]
    replaced = {d["replaces"] for d in found if date.fromisoformat(d["effective"]) <= date.today()}
    return [{**d, "replaced": d["id"] in replaced} for d in sorted(found, key=lambda d: d["effective"], reverse=True)]


@router.get("/notices")
async def notices(officer: Officer, pool: Pool) -> list[dict]:
    return [dict(r) for r in await pool.fetch("SELECT id, title, body, updated_at FROM golden.notices WHERE bank = $1 ORDER BY updated_at DESC", officer.bank)]


@router.post("/notices", status_code=201)
async def add_notice(form: Notice, officer: Officer, pool: Pool) -> dict:
    return {"id": await pool.fetchval(
        "INSERT INTO golden.notices (bank, title, body, updated_by) VALUES ($1, $2, $3, $4) RETURNING id", officer.bank, form.title, form.body, officer.id,
    )}


@router.put("/notices/{notice_id}")
async def replace_notice(notice_id: int, form: Notice, officer: Officer, pool: Pool) -> dict:
    return _found(await pool.fetchval(
        "UPDATE golden.notices SET title = $3, body = $4, updated_by = $5, updated_at = now() WHERE id = $1 AND bank = $2 RETURNING id",
        notice_id, officer.bank, form.title, form.body, officer.id,
    ))


@router.delete("/notices/{notice_id}")
async def remove_notice(notice_id: int, officer: Officer, pool: Pool) -> dict:
    return _found(await pool.fetchval("DELETE FROM golden.notices WHERE id = $1 AND bank = $2 RETURNING id", notice_id, officer.bank))


def _found(notice_id: int | None) -> dict:
    if notice_id is None:
        raise HTTPException(404, "Your bank has no such notice.")
    return {"id": notice_id}
