import time
from datetime import datetime

from app.domain.assessment import Verdict
from app.engine.models import CallerMessage, CaseState, HopRecord, Reading, Stolen, Suspect
from app.portal import auth
from app.portal.views import PRIVATE, REASONS, CaseView

AT = datetime(2027, 1, 1, 23, 0)


def state():
    """Rahima (BCB) -> BC-2 -> NB-3 (NEON) -> DW-4 (DOEL)."""
    message = CallerMessage(id="M", bank="BCB", customer_id="C", customer_name="Rahima Khatun", accounts=["BC-1"], text="help", at=AT, reading=Reading())
    path = ["BC-1", "BC-2", "NB-3", "DW-4"]
    return CaseState(
        messages=[message], stolen=[Stolen(ref="T0", at=AT, amount=5000, sender="BC-1", receiver="BC-2")],
        suspects={a: Suspect(account=a, bank="X", verdict=Verdict.FREEZE, score=5, reason="") for a in path[1:]},
        hops=[HopRecord(ref=f"T{i}", at=AT, source=a, target=b, amount=5000) for i, (a, b) in enumerate(zip(path, path[1:]))],
    )


def test_a_bank_sees_its_accounts_and_their_neighbours_only():
    view = CaseView(state(), "DOEL")
    assert view.text("BC-1 BC-2 NB-3 DW-4") == "an account at BCB an account at BCB NB-3 DW-4"


def test_only_the_customers_bank_reads_what_they_wrote():
    step = {"kind": "MESSAGE", "title": "Rahima Khatun wrote through BCB", "detail": "help", "evidence": ["BC-1"]}
    assert CaseView(state(), "BCB").step(step)["detail"] == "help"
    hidden = CaseView(state(), "DOEL").step(step)
    assert hidden == {"kind": "MESSAGE", "title": "A customer wrote through BCB", "detail": PRIVATE, "evidence": ["an account at BCB"]}


def test_reasons_are_shown_to_the_accounts_bank_only():
    step = {"kind": "DECISION", "title": "Part of the theft: NB-3", "detail": "5,000 Tk, against 900 Tk in a usual month", "evidence": []}
    assert CaseView(state(), "NEON").step(step)["detail"] == step["detail"]
    assert CaseView(state(), "DOEL").step(step)["detail"] == REASONS


def test_closing_report_hides_the_story_and_other_banks_records():
    report = "Outcome: LOST.\nCaller's story (tricked): they gave a code\nNB-3 (NEON): freeze, score 5. 900 Tk in a usual month.\nDW-4 (DOEL): freeze, score 6. 700 Tk in a usual month."
    step = {"kind": "CLOSE", "title": "Closed the case: lost", "detail": report, "evidence": []}
    shown = CaseView(state(), "DOEL").step(step)["detail"]
    assert shown == f"Outcome: LOST.\nNB-3 (NEON): freeze, score 5. {REASONS}\nDW-4 (DOEL): freeze, score 6. 700 Tk in a usual month."
    assert CaseView(state(), "BCB").step(step)["detail"].startswith("Outcome: LOST.\nCaller's story")


def test_a_bank_reads_its_own_customers_message():
    helper = state()
    helper.messages.append(helper.messages[0].model_copy(update={"id": "M2", "bank": "DOEL", "customer_name": "Tanvir Hasan", "text": "my mother"}))
    first, second = (CaseView(helper, "DOEL").message(m) for m in helper.messages)
    assert (first["customer"], first["text"]) == ("A customer", PRIVATE)
    assert (second["customer"], second["text"]) == ("Tanvir Hasan", "my mother")


def test_administrators_see_everything():
    assert CaseView(state(), None).text("Rahima Khatun BC-1") == "Rahima Khatun BC-1"


def test_passwords_and_tokens(monkeypatch):
    monkeypatch.setattr(auth, "get_settings", lambda: type("S", (), {"session_secret": "s"}))
    stored = auth.hash_password("correct horse")
    assert auth.is_password("correct horse", stored) and not auth.is_password("wrong", stored)
    token = auth.make_token(7, time.time())
    assert auth.read_token(token, time.time()) == 7
    assert auth.read_token(token.replace("7.", "8.", 1), time.time()) is None
    assert auth.read_token(token, time.time() + auth.SIGNED_IN_FOR + 1) is None
    assert auth.read_token("", time.time()) is None
