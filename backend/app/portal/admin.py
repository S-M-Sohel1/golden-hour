"""The admin panel: banks, activity, failures and cost across every bank."""
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.portal.auth import Admin, Pool
from app.portal.cases import case_details, latest_run, list_cases

router = APIRouter(prefix="/api/admin", tags=["admin"])


class Access(BaseModel):
    status: Literal["APPROVED", "SUSPENDED"]


@router.get("/banks")
async def banks(admin: Admin, pool: Pool) -> list[dict]:
    rows = await pool.fetch("SELECT id, name, status FROM golden.banks ORDER BY name")
    officers = await pool.fetch("SELECT id, name, email, bank, status, created_at FROM golden.users WHERE role = 'OFFICER' ORDER BY id")
    return [{**dict(row), "officers": [dict(o) for o in officers if o["bank"] == row["id"]]} for row in rows]


@router.put("/banks/{bank}")
async def set_bank_access(bank: str, form: Access, admin: Admin, pool: Pool) -> dict:
    """Suspending a bank closes its portal. The AI goes on handling its cases."""
    if not await pool.fetchval("UPDATE golden.banks SET status = $2 WHERE id = $1 RETURNING id", bank, form.status):
        raise HTTPException(404, "No such bank.")
    return {"status": form.status}


@router.put("/officers/{officer_id}")
async def set_officer_access(officer_id: int, form: Access, admin: Admin, pool: Pool) -> dict:
    """Approving the first officer also lets their bank in."""
    bank = await pool.fetchval("UPDATE golden.users SET status = $2 WHERE id = $1 AND role = 'OFFICER' RETURNING bank", officer_id, form.status)
    if bank is None:
        raise HTTPException(404, "No such officer.")
    if form.status == "APPROVED":
        await pool.execute("UPDATE golden.banks SET status = 'APPROVED' WHERE id = $1 AND status = 'PENDING'", bank)
    return {"status": form.status}


@router.get("/runs")
async def runs(admin: Admin, pool: Pool) -> list[dict]:
    rows = await pool.fetch(
        """SELECT r.id, r.run_id, r.status, r.created_at, (SELECT count(*) FROM golden.cases c WHERE c.run = r.id)::int AS cases
           FROM golden.runs r ORDER BY r.id DESC LIMIT 30""",
    )
    return [dict(row) for row in rows]


@router.get("/cases")
async def cases(admin: Admin, pool: Pool, run: int | None = None) -> list[dict]:
    return await list_cases(pool, run or await latest_run(pool), None)


@router.get("/cases/{case_id}")
async def case(case_id: int, admin: Admin, pool: Pool, request: Request) -> dict:
    found = await case_details(pool, request.app.state.library, case_id, None)
    if found is None:
        raise HTTPException(404, "No such case.")
    return found


@router.get("/activity")
async def activity(admin: Admin, pool: Pool, run: int | None = None, failed: bool = False, bank: str | None = None) -> list[dict]:
    rows = await pool.fetch(
        """SELECT s.id, s.case_id, s.message_id, s.at, s.kind, s.title, s.detail, s.failed, c.banks FROM golden.steps s LEFT JOIN golden.cases c ON c.id = s.case_id
           WHERE s.run = $1 AND (s.failed OR NOT $2) AND ($3::text IS NULL OR $3 = ANY(c.banks)) ORDER BY s.id DESC LIMIT 100""",
        run or await latest_run(pool), failed, bank,
    )
    return [dict(row) for row in rows]


@router.get("/messages")
async def messages(admin: Admin, pool: Pool, run: int | None = None) -> list[dict]:
    rows = await pool.fetch(
        "SELECT message_id, bank, customer_name, text, at, intent, reply, case_id FROM golden.messages WHERE run = $1 ORDER BY at DESC", run or await latest_run(pool),
    )
    return [dict(row) for row in rows]


@router.get("/costs")
async def costs(admin: Admin, pool: Pool, run: int | None = None) -> dict:
    chosen = run or await latest_run(pool)
    total = await pool.fetchrow(
        """SELECT COALESCE(sum(cost_usd), 0)::float8 AS all_runs, COALESCE(sum(cost_usd) FILTER (WHERE run = $1), 0)::float8 AS this_run,
                  COALESCE(sum(input_tokens + output_tokens), 0)::bigint AS all_tokens, COALESCE(sum(input_tokens + output_tokens) FILTER (WHERE run = $1), 0)::bigint AS tokens,
                  count(*) FILTER (WHERE cost_usd IS NULL)::int AS unpriced, count(*) FILTER (WHERE run = $1)::int AS calls, count(*) FILTER (WHERE run = $1 AND NOT ok)::int AS failed,
                  COALESCE(avg(milliseconds) FILTER (WHERE run = $1), 0)::int AS average_ms FROM golden.llm_calls""", chosen,
    )
    purposes = await pool.fetch(
        """SELECT purpose, model, count(*)::int AS calls, sum(input_tokens + output_tokens)::int AS tokens, sum(cost_usd)::float8 AS cost_usd
           FROM golden.llm_calls WHERE run = $1 GROUP BY purpose, model ORDER BY tokens DESC""", chosen,
    )
    return {**dict(total), "by_purpose": [dict(p) for p in purposes]}
