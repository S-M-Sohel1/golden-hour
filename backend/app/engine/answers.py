"""Answers messages that need no case."""
from datetime import datetime

from app.city import CityError
from app.domain.identify import unusual_payments
from app.engine.models import CallerMessage, Intent
from app.engine.services import RunServices
from app.engine.writer import Writer
from app.library import Library
from app.llm import Recorder

FIRST_LOOK, SECOND_LOOK = 6, 24  # Passages. Whole documents cost several times more.
REPORT_RECEIVED = [
    "We received the message and the bank will look into it.",
    "We can't share any details about this account, because only its owner may see them.",
    "The owner should write from their own login or call their bank now.",
]
COURT = [
    "A court order has to come from the court straight to the legal office of the bank that holds the account.",
    "A letter, a copy or a photo is not enough, and we can't hold or free money because of it.",
    "The bank's legal office can tell the customer the name of the court and the file number.",
]


class Answers:
    def __init__(self, services: RunServices):
        self._s = services

    async def reply_to(self, message: CallerMessage) -> None:
        intent, documents = message.reading.intent, []
        if intent == Intent.ACCOUNT_INFO:
            reply = await self._about_an_account(message)
        elif intent == Intent.COURT_ORDER:
            reply, documents = await self._write(message, COURT), ["CN-04"]
        elif intent == Intent.QUESTION:
            reply, documents = await self._from_documents(message)
        else:
            reply = await self._write(message, ["Thank you for writing to us."], f"In short, the customer wrote: {message.reading.summary} It needs nothing from the bank, so answer it warmly in one or two sentences.")
        await self.send(message, reply, documents)

    async def send(self, message: CallerMessage, reply: str, documents: list[str]) -> None:
        await self._s.city.post(self._s.run_id, f"/messages/{message.id}/reply", {"message": reply})
        await self._s.store.save_reply(self._s.run, message.id, reply)
        await self._s.journal.step(None, "REPLY", f"Answered {message.customer_name}", reply, message_id=message.id, documents=documents)

    async def report_received(self, message: CallerMessage) -> None:
        """What someone who doesn't own the account may be told (CN-02 2.3)."""
        await self.send(message, await self._write(message, REPORT_RECEIVED), ["CN-02"])

    async def _write(self, message: CallerMessage, facts: list[str], note: str = "") -> str:
        return await self._s.writer.to_caller(message.reading.language, facts, self._s.journal.cost_of(message_id=message.id), note)

    async def _about_an_account(self, message: CallerMessage) -> str:
        others = [a for a in message.reading.account_ids if a not in message.accounts]
        if others or not message.reading.about_self:
            await self._check_quietly(message, others)
            return await self._write(message, REPORT_RECEIVED)
        facts, payments = [], []
        for name in message.accounts:
            account = await self._s.ledger.account(name)
            facts.append(f"The balance of your account {name} is {account.balance:,} Tk, of which {account.frozen:,} Tk is frozen.")
            last = ", ".join(f"{m.amount:,} Tk {'in' if m.direction == 'IN' else 'out'} on {m.at:%d %b}" for m in account.movements[-3:])
            payments.append(f"{name}: {last}")
        note = f"The customer asked: {message.reading.summary} Only if they asked about payments, add the last ones: {'; '.join(payments)}."
        return await self._write(message, facts, note)

    async def _check_quietly(self, message: CallerMessage, accounts: list[str]) -> None:
        """Look for signs of a theft for the bank's sake, and tell the caller nothing about it."""
        for name in accounts:
            try:
                found = unusual_payments(await self._s.ledger.account(name), message.at)
            except CityError:
                continue
            detail = f"{len(found)} unusual payment(s) tonight" if found else "Nothing unusual tonight"
            await self._s.journal.step(
                None, "CHECK", f"Checked {name} without telling the caller", f"{detail}. The caller doesn't own it, so no details were shared.",
                message_id=message.id, documents=["CN-02"], evidence=[name], failed=bool(found),
            )

    async def _from_documents(self, message: CallerMessage) -> tuple[str, list[str]]:
        return await answer_question(
            self._s.writer, self._s.library, message.bank, f"{message.text}\nIn English: {message.reading.summary}", message.reading.language,
            self._s.clock.now(), await self._s.store.notices(message.bank), self._s.journal.cost_of(message_id=message.id),
        )


async def answer_question(
    writer: Writer, library: Library, bank: str, question: str, language: str, now: datetime, notices: list[str], cost: Recorder,
) -> tuple[str, list[str]]:
    """Give the LLM only the passages that fit best, and more of them only when those don't answer the question."""
    words = await writer.search_words(question, cost)
    passages = [str(p) for p in library.search(bank, f"{question} {words}", now.date(), SECOND_LOOK)]
    from_bank = [f"[NOTICE] Notice from the bank itself: {notice}" for notice in notices]
    reply, used = "", []
    for found in (passages[:FIRST_LOOK], passages[FIRST_LOOK:]):
        reply, used = await writer.answer(language, question, f"{now:%A %d %B %Y, %H:%M}", from_bank + found, cost)
        if used:
            break
    return reply, [d for d in used if d in library.documents or d == "NOTICE"]
