"""Decides what each bank may see of a case that crosses banks.

Every bank in a case sees what was decided, its own accounts, and the accounts that
paid them or were paid by them, because its own records show those anyway.
- Other accounts appear only as "an account at NEON".
- The reasons for a decision come from an account's records, so only its bank sees them.
- What a customer wrote is shown to the victim's bank and the bank they wrote through.
"""
import re

from app.engine.models import CallerMessage, CaseState

PREFIXES = {"BC": "BCB", "DW": "DOEL", "NB": "NEON", "OH": "OHB", "SK": "SKY"}
ACCOUNT = re.compile(r"\b(BC|DW|NB|OH|SK)-\d+\b")
JUDGED_ACCOUNT = re.compile(rf"(?P<account>{ACCOUNT.pattern}) \(\w+\): \w+, score -?\d+\.")
PRIVATE = "Shown only to the customer's own bank."
REASONS = "The reasons are shown to that account's bank."


def bank_of(account: str) -> str:
    return PREFIXES.get(account.split("-")[0], account)


class CaseView:
    """`bank` is None for our own administrators, who see everything."""

    def __init__(self, state: CaseState, bank: str | None):
        self._bank = bank
        victims = {bank_of(s.sender) for s in state.stolen}
        self.sees_customer = bank is None or bank in victims or bank == state.first.bank
        self._hidden_names = set() if self.sees_customer else {m.customer_name for m in state.messages if m.bank != bank}
        self._visible = {a for m in state.messages if m.bank == bank for a in m.accounts}
        for hop in state.hops:
            if bank in (bank_of(hop.source), bank_of(hop.target)):
                self._visible |= {hop.source, hop.target}

    def owns(self, account: str) -> bool:
        return self._bank is None or bank_of(account) == self._bank

    def account(self, account: str) -> str:
        shown = self.owns(account) or account in self._visible or not ACCOUNT.fullmatch(account)
        return account if shown else f"an account at {bank_of(account)}"

    def text(self, text: str | None) -> str:
        shown = ACCOUNT.sub(lambda found: self.account(found.group()), text or "")
        for name in self._hidden_names:
            shown = shown.replace(name, "A customer")
        return shown

    def customer_text(self, text: str | None) -> str:
        return self.text(text) if self.sees_customer else PRIVATE

    def message(self, message: CallerMessage) -> dict:
        text = self.text(message.text) if self.sees_customer or message.bank == self._bank else PRIVATE
        return {"id": message.id, "bank": message.bank, "at": message.at, "customer": self.text(message.customer_name), "text": text, "files": len(message.files)}

    def reason(self, account: str, reason: str) -> str:
        return self.text(reason) if self.owns(account) else REASONS

    def report(self, text: str | None) -> str:
        return "\n".join(self._report_line(line) for line in (text or "").split("\n") if self.sees_customer or not line.startswith("Caller's story"))

    def _report_line(self, line: str) -> str:
        judged = JUDGED_ACCOUNT.match(line)
        if judged and not self.owns(judged["account"]):
            return self.text(f"{judged.group()} {REASONS}")
        return self.text(line)

    def step(self, step: dict) -> dict:
        evidence = [self.account(item) for item in step["evidence"]]
        return {**step, "title": self.text(step["title"]), "detail": self._step_detail(step), "evidence": evidence}

    def _step_detail(self, step: dict) -> str:
        kind, title, detail = step["kind"], step["title"], step["detail"]
        about = ACCOUNT.search(title)
        if kind == "ANSWER" or (kind == "MESSAGE" and not title.endswith(f"through {self._bank}")):
            return self.customer_text(detail)
        if kind in ("DECISION", "REQUEST") and about:
            return self.reason(about.group(), detail)
        return self.report(detail)
