from datetime import datetime

import pytest

from app.domain.rules import load_rules, plan_freeze

EVENING = datetime(2027, 1, 1, 23, 0)


def plan(bank, amount, have=("TRACE",), at=EVENING):
    return plan_freeze(load_rules(), bank, amount, at, set(have))


@pytest.mark.parametrize("amount, missing", [(100_000, ()), (100_001, ("APPROVAL",))])
def test_bcb_needs_approval_only_above_its_limit(amount, missing):
    result = plan("BCB", amount)
    assert result.missing == missing
    assert result.amounts == (amount,)


def test_doel_splits_large_amounts():
    assert plan("DOEL", 120_000).amounts == (50_000, 50_000, 20_000)


def test_neon_small_amount_uses_the_manual():
    result = plan("NEON", 25_000)
    assert (result.rule.basis, result.ready) == ("NB-M03", True)


def test_neon_large_amount_is_temporary_and_needs_a_statement():
    result = plan("NEON", 25_001)
    assert (result.rule.basis, result.missing) == ("NB-C14", ("STATEMENT",))


@pytest.mark.parametrize("hour, minute, channel", [(23, 29, None), (23, 30, "NIGHT"), (0, 10, "NIGHT"), (6, 0, None)])
def test_old_harbour_night_desk(hour, minute, channel):
    at = datetime(2027, 1, 1, hour, minute)
    assert plan("OHB", 500, ("TRACE", "ACCOUNT_CHECK"), at).channel == channel


def test_unknown_issuer_allows_nothing():
    assert plan("FRAUD_COUNCIL", 500) is None
