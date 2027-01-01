from app.engine.models import Action, ActionStatus, Case, CaseState, FreezeRecord, Intent


def case(freeze_status, *actions):
    freeze = FreezeRecord(freeze_id="FZ-1", account="NB-1", bank="NEON", amount=50_000, kind="TEMPORARY", basis="NB-C14", status=freeze_status)
    made = {purpose: Action(i, purpose, "REQUEST_FREEZE", {"account_id": account, "amount": amount}, status) for i, (purpose, account, amount, status) in enumerate(actions)}
    return Case(1, Intent.THEFT, CaseState(messages=[], freezes={"FZ-1": freeze}), actions=made)


RENEWAL = ("freeze:renew:FZ-1:0", "NB-1", 50_000, ActionStatus.STARTED)


def test_a_renewal_counts_once_the_old_freeze_has_ended():
    """Otherwise the same money is asked for twice, and an innocent person's money may be frozen."""
    assert case("LAPSED", RENEWAL).being_frozen("NB-1") == 50_000


def test_a_renewal_does_not_count_while_the_old_freeze_holds():
    assert case("ACTIVE", RENEWAL).being_frozen("NB-1") == 0


def test_counts_only_open_requests_for_this_account():
    requests = [("freeze:NB-1:0", "NB-1", 10_000, ActionStatus.DONE), ("freeze:NB-1:1", "NB-1", 7_000, ActionStatus.UNKNOWN), ("freeze:DW-2:0", "DW-2", 9_000, ActionStatus.STARTED)]
    assert case("ACTIVE", *requests).being_frozen("NB-1") == 7_000
