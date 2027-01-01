"""All reading and writing of our own records for a run."""
import asyncio
from datetime import datetime

import asyncpg

from app.domain.assessment import Lesson, Verdict
from app.engine.models import Action, ActionStatus, CallerMessage, Case, CaseState, Intent
from app.llm import LlmUsage
from app.privacy import hide_phones


class Store:
    def __init__(self, pool: asyncpg.Pool):
        self._pool = pool
        self._saving_event = asyncio.Lock()

    # Runs and events

    async def save_event(self, city_url: str, event: dict) -> tuple[int, bool]:
        """Save an event before it is answered. Returns our run id, and whether the event is new."""
        async with self._saving_event:
            run = await self._run_of(city_url, event)
            saved = await self._pool.fetchval(
                "INSERT INTO golden.events (run, n, kind, payload) VALUES ($1, $2, $3, $4) ON CONFLICT DO NOTHING RETURNING n",
                run, event["n"], event["kind"], hide_phones(event),
            )
        return run, saved is not None

    async def _run_of(self, city_url: str, event: dict) -> int:
        """The city reuses ids such as R-1, so a new bank token means that a new run began."""
        latest = await self._pool.fetchrow(
            "SELECT id, status FROM golden.runs WHERE city_url = $1 AND run_id = $2 ORDER BY id DESC LIMIT 1", city_url, event["run_id"],
        )
        if latest and event["kind"] != "BANK_JOINED":
            return latest["id"]
        if latest:
            token = await self._pool.fetchval(
                "SELECT payload->>'token' FROM golden.events WHERE run = $1 AND kind = 'BANK_JOINED' AND payload->>'bank' = $2",
                latest["id"], event["bank"],
            )
            if token == event["token"] or (token is None and latest["status"] == "JOINING"):
                return latest["id"]
        return await self._pool.fetchval(
            "INSERT INTO golden.runs (city_url, run_id) VALUES ($1, $2) RETURNING id", city_url, event["run_id"],
        )

    async def mark_processed(self, run: int, n: int) -> None:
        await self._pool.execute("UPDATE golden.events SET processed_at = now() WHERE run = $1 AND n = $2", run, n)

    async def waiting_events(self, run: int) -> list[dict]:
        rows = await self._pool.fetch("SELECT payload FROM golden.events WHERE run = $1 AND processed_at IS NULL ORDER BY n", run)
        return [row["payload"] for row in rows]

    async def last_event(self, run: int) -> int:
        return await self._pool.fetchval("SELECT COALESCE(max(n), 0) FROM golden.events WHERE run = $1", run)

    async def start_event(self, run: int) -> dict | None:
        return await self._pool.fetchval("SELECT payload FROM golden.events WHERE run = $1 AND kind = 'RUN_STARTED'", run)

    async def connected_banks(self, run: int) -> list[str]:
        rows = await self._pool.fetch("SELECT payload->>'bank' AS bank FROM golden.events WHERE run = $1 AND kind = 'BANK_JOINED'", run)
        return [row["bank"] for row in rows]

    async def unfinished_runs(self, city_url: str) -> list[asyncpg.Record]:
        return await self._pool.fetch("SELECT id, run_id FROM golden.runs WHERE city_url = $1 AND status <> 'ENDED' ORDER BY id", city_url)

    async def start_run(self, run: int, starts_at: datetime, ends_at: datetime, seconds_per_minute: float) -> None:
        await self._pool.execute(
            "UPDATE golden.runs SET status = 'RUNNING', starts_at = $2, ends_at = $3, seconds_per_minute = $4 WHERE id = $1 AND status = 'JOINING'",
            run, starts_at, ends_at, seconds_per_minute,
        )

    async def end_run(self, run: int) -> None:
        await self._pool.execute("UPDATE golden.runs SET status = 'ENDED' WHERE id = $1", run)

    # Messages

    async def save_message(self, run: int, message: CallerMessage) -> None:
        await self._pool.execute(
            """INSERT INTO golden.messages (run, message_id, bank, customer_id, customer_name, text, at, intent)
               VALUES ($1, $2, $3, $4, $5, $6, $7, $8) ON CONFLICT (run, message_id) DO UPDATE SET intent = EXCLUDED.intent""",
            run, message.id, message.bank, message.customer_id, message.customer_name, message.text, message.at, message.reading.intent,
        )

    async def save_reply(self, run: int, message_id: str, reply: str) -> None:
        await self._pool.execute("UPDATE golden.messages SET reply = $3 WHERE run = $1 AND message_id = $2", run, message_id, reply)

    async def put_in_case(self, run: int, message_id: str, case_id: int) -> None:
        await self._pool.execute("UPDATE golden.messages SET case_id = $3 WHERE run = $1 AND message_id = $2", run, message_id, case_id)

    # Cases and actions

    async def add_case(self, run: int, kind: Intent, state: CaseState, at: datetime) -> Case:
        case_id = await self._pool.fetchval(
            "INSERT INTO golden.cases (run, kind, status, state, summary, urgent, opened_at) VALUES ($1, $2, 'OPEN', $3, $4, $5, $6) RETURNING id",
            run, kind, state.model_dump(mode="json"), state.first.reading.summary, kind == Intent.THEFT, at,
        )
        return Case(case_id, kind, state)

    async def save_case(self, case: Case) -> None:
        state = case.state
        banks = {m.bank for m in state.messages} | {s.bank for s in state.suspects.values()} | {f.bank for f in state.freezes.values()}
        await self._pool.execute(
            """UPDATE golden.cases SET city_case_id = $2, status = $3, state = $4, unsure = $5, banks = $6, urgent = $7, outcome = $8 WHERE id = $1""",
            case.id, case.city_case_id, case.status, state.model_dump(mode="json"), case.unsure, sorted(banks),
            case.kind == Intent.THEFT and not case.closed, case.outcome,
        )

    async def close_case(self, case: Case, to_caller: str, to_bank: str, at: datetime) -> None:
        await self._pool.execute(
            "UPDATE golden.cases SET message_to_caller = $2, report_to_bank = $3, closed_at = $4 WHERE id = $1", case.id, to_caller, to_bank, at,
        )

    async def cases(self, run: int) -> list[Case]:
        actions: dict[int, dict[str, Action]] = {}
        for row in await self._pool.fetch(
            "SELECT a.* FROM golden.actions a JOIN golden.cases c ON c.id = a.case_id WHERE c.run = $1 ORDER BY a.id", run,
        ):
            action = Action(
                row["id"], row["purpose"], row["type"], row["request"], ActionStatus(row["status"]),
                row["city_action_id"], row["ready_at"], row["result"],
            )
            actions.setdefault(row["case_id"], {})[action.purpose] = action
        return [
            Case(
                row["id"], Intent(row["kind"]), CaseState.model_validate(row["state"]), row["city_case_id"], row["status"],
                row["outcome"], list(row["unsure"]), actions.get(row["id"], {}),
            )
            for row in await self._pool.fetch("SELECT * FROM golden.cases WHERE run = $1 ORDER BY id", run)
        ]

    async def add_action(self, case_id: int, purpose: str, request: dict) -> Action:
        action_id = await self._pool.fetchval(
            "INSERT INTO golden.actions (case_id, purpose, type, request, status) VALUES ($1, $2, $3, $4, 'PLANNED') RETURNING id",
            case_id, purpose, request["type"], request,
        )
        return Action(action_id, purpose, request["type"], request)

    async def save_action(self, action: Action) -> None:
        await self._pool.execute(
            "UPDATE golden.actions SET status = $2, city_action_id = $3, ready_at = $4, result = $5 WHERE id = $1",
            action.id, action.status, action.city_action_id, action.ready_at, hide_phones(action.result),
        )

    # What officers read

    async def add_step(
        self, run: int, case_id: int | None, message_id: str | None, at: datetime, kind: str, title: str,
        detail: str, documents: list[str], evidence: list[str], failed: bool,
    ) -> None:
        await self._pool.execute(
            """INSERT INTO golden.steps (run, case_id, message_id, at, kind, title, detail, documents, evidence, failed)
               VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)""",
            run, case_id, message_id, at, kind, hide_phones(title), hide_phones(detail), documents, evidence, failed,
        )

    async def add_llm_call(self, run: int, case_id: int | None, message_id: str | None, usage: LlmUsage) -> None:
        await self._pool.execute(
            """INSERT INTO golden.llm_calls (run, case_id, message_id, purpose, model, input_tokens, output_tokens, cost_usd, milliseconds, ok)
               VALUES ($1, $2, $3, $4, $5, $6, $7, $8::float8, $9, $10)""",
            run, case_id, message_id, usage.purpose, usage.model, usage.input_tokens, usage.output_tokens, usage.cost_usd,
            usage.milliseconds, usage.ok,
        )

    async def move_llm_calls_to_case(self, run: int, message_id: str, case_id: int) -> None:
        """The cost of reading a message belongs to the case that it opened."""
        await self._pool.execute(
            "UPDATE golden.llm_calls SET case_id = $3 WHERE run = $1 AND message_id = $2 AND case_id IS NULL", run, message_id, case_id,
        )

    # Rules, notices and corrections

    async def add_run_rule(self, run: int, withdrawn: str, document: dict, rule: dict | None) -> None:
        await self._pool.execute(
            "INSERT INTO golden.run_rules (run, document_id, withdrawn, document, rule) VALUES ($1, $2, $3, $4, $5) ON CONFLICT DO NOTHING",
            run, document["id"], withdrawn, document, rule,
        )

    async def run_rules(self, run: int) -> list[asyncpg.Record]:
        return await self._pool.fetch("SELECT withdrawn, document, rule FROM golden.run_rules WHERE run = $1", run)

    async def notices(self, bank: str) -> list[str]:
        rows = await self._pool.fetch("SELECT title, body FROM golden.notices WHERE bank = $1 ORDER BY updated_at DESC", bank)
        return [f"{row['title']}: {row['body']}" for row in rows]

    async def lessons(self, bank: str) -> tuple[Lesson, ...]:
        rows = await self._pool.fetch("SELECT * FROM golden.corrections WHERE bank = $1 ORDER BY id DESC LIMIT 50", bank)
        return tuple(Lesson(r["account_id"], frozenset(r["signals"]), Verdict(r["should_be"]), r["reason"]) for r in rows)
