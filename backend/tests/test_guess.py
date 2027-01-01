"""The simple reading that is used when the LLM is down."""
import pytest

from app.domain.assessment import Story
from app.engine.guess import guess_amount, guess_reading
from app.engine.models import Intent


@pytest.mark.parametrize(("text", "amount"), [
    ("85 hajar taka nai", 85_000), ("1.3 lakh taka", 130_000), ("1,30,000 taka", 130_000), ("৮৫ হাজার টাকা", 85_000), ("BDT 18,500 was taken", 18_500),
    ("2 lakh jitsi, age 12 hajar dite hobe", None), ("my account BC-1029", None), ("call at 11", None),
])
def test_amounts(text, amount):
    assert guess_amount(text) == amount


@pytest.mark.parametrize(("text", "ref", "intent"), [
    ("please taka ta atkan", "TX-1", Intent.THEFT), ("amar account atke rakhsen keno", None, Intent.RELEASE), ("আমার টাকা চুরি হয়েছে", None, Intent.THEFT),
    ("amar balance koto?", None, Intent.ACCOUNT_INFO), ("bank kobe khula?", None, Intent.QUESTION),
])
def test_intents(text, ref, intent):
    assert guess_reading(text, ref).intent == intent


def test_stories_and_other_owners():
    assert guess_reading("ekta link dilo, code ta dilam").story == Story.UNAUTHORISED
    assert guess_reading("bhul number e pathaisi").story == Story.WRONG_NUMBER
    assert not guess_reading("amar wife er balance koto").about_self
