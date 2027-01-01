import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.portal.attempts import Attempts
from app.portal.auth import SignUp


def test_too_many_wrong_passwords_are_refused():
    attempts, limits = Attempts(300, "wait"), {"a@b.co 1.1.1.1": 3, "1.1.1.1": 5}
    for _ in range(3):
        attempts.check(limits)
        attempts.add(limits)
    with pytest.raises(HTTPException) as refused:
        attempts.check(limits)
    assert refused.value.status_code == 429


def test_another_address_is_not_locked_out():
    attempts = Attempts(300, "wait")
    for _ in range(9):
        attempts.add({"a@b.co 1.1.1.1": 8, "a@b.co": 60})
    attempts.check({"a@b.co 2.2.2.2": 8, "a@b.co": 60})


def test_old_tries_are_forgotten():
    attempts = Attempts(-1, "wait")
    attempts.add({"x": 1})
    attempts.check({"x": 1})


@pytest.mark.parametrize("password", ["short1", "onlyletters", "1234567890"])
def test_weak_passwords_are_refused(password):
    with pytest.raises(ValidationError):
        SignUp(name="Some One", email="a@b.co", password=password, bank="BCB")
