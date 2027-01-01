import logging

import pytest

from app.privacy import HIDDEN, PrivateFormatter, hide_phones


@pytest.mark.parametrize("number", ["01712345678", "+8801712345678", "01712-345678", "01XXX-220871", "০১৭১২৩৪৫৬৭৮"])
def test_hides_phone_numbers(number):
    assert hide_phones(f"call {number} now") == f"call {HIDDEN} now" or HIDDEN in hide_phones(number)
    assert number not in hide_phones(f"call {number} now")


@pytest.mark.parametrize("text", ["TX-7043816", "BC-2207", "1,30,000 taka", "2027-01-01T23:15:00+06:00", "C-204"])
def test_keeps_ids_amounts_and_times(text):
    assert hide_phones(text) == text


def test_hides_phone_fields_at_any_depth():
    assert hide_phones({"result": [{"phone": "anything", "code": "1234"}]}) == {"result": [{"phone": HIDDEN, "code": "1234"}]}


def test_hides_numbers_in_log_lines_and_tracebacks():
    try:
        raise ValueError("bad caller 01712345678")
    except ValueError as error:
        record = logging.LogRecord("x", 40, "f", 1, "from %s", ("01812345678",), (type(error), error, error.__traceback__))
    line = PrivateFormatter().format(record)
    assert "01712345678" not in line and "01812345678" not in line
