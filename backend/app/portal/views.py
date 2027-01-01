"""Decides what each bank may see of a case that crosses banks.

Every bank in a case sees what was decided and why, its own accounts, and the accounts
that paid them or were paid by them, because its own records show those anyway.
Other accounts appear only as "an account at NEON". What a customer wrote is shown to
the bank they wrote through and to the victim's bank, and to nobody else.
"""
import re

from app.engine.models import CaseState

PREFIXES = {"BC": "BCB", "DW": "DOEL", "NB": "NEON", "OH": "OHB", "SK": "SKY"}
ACCOUNT = re.compile(r"\b(BC|DW|NB|OH|SK)-\d+\b")
CALLERS_WORDS = ("MESSAGE", "ANSWER")
PRIVATE = "Shown only to the customer's own bank."


def bank_of(account: str) -> str:
    return PREFIXES.get(account.split("-")[0], account)


class CaseView:
    """`bank` is None for our own administrators, who see everything."""

    def __init__(self, state: CaseState, bank: str | None):
        self._bank = bank
        victims = {bank_of(s.sender) for s in state.stolen}
        self.sees_customer = bank is None or bank in victims or bank == state.first.bank
        self._names = {m.customer_name for m in state.messages}
        self._visible = {a for m in state.messages if m.bank == bank for a in m.accounts}
        for hop in state.hops:
            if bank in (bank_of(hop.source), bank_of(hop.target)):
                self._visible |= {hop.source, hop.target}

    def account(self, account: str) -> str:
        hidden = self._bank and ACCOUNT.fullmatch(account) and bank_of(account) != self._bank and account not in self._visible
        return f"an account at {bank_of(account)}" if hidden else account

    def text(self, text: str | None) -> str:
        shown = ACCOUNT.sub(lambda found: self.account(found.group()), text or "")
        if not self.sees_customer:
            for name in self._names:
                shown = shown.replace(name, "A customer")
        return shown

    def customer_text(self, text: str | None) -> str:
        return self.text(text) if self.sees_customer else PRIVATE

    def report(self, text: str | None) -> str:
        lines = (text or "").split("\n")
        return "\n".join(self.text(line) for line in lines if self.sees_customer or not line.startswith("Caller's story"))

    def step(self, step: dict) -> dict:
        private = step["kind"] in CALLERS_WORDS and not self.sees_customer
        evidence = [self.account(item) for item in step["evidence"]]
        return {**step, "title": self.text(step["title"]), "detail": PRIVATE if private else self.text(step["detail"]), "evidence": evidence}
