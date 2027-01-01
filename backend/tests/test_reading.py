"""What the code makes sure of, whatever the LLM returns."""
import pytest

from app.engine.guess import says_money_is_stuck
from app.engine.models import Reading
from app.engine.reader import _checked


@pytest.mark.parametrize("text", ["TX-9088123", "tx 9088123 ami kori nai", "TX9088123", "TX-৯০৮৮১২৩ আমি করিনি"])
def test_transfer_ids_are_kept_the_way_banks_write_them(text):
    assert _checked(Reading(), text).transfer_ids == ["TX-9088123"]


def test_ids_from_the_llm_and_from_the_text_are_the_same_id():
    reading = _checked(Reading(transfer_ids=["TX-৯০৮৮১২৩"], account_ids=["bc4471", "my account"]), "TX-9088123 BC-4471 e gese")
    assert (reading.transfer_ids, reading.account_ids) == (["TX-9088123"], ["BC-4471"])


@pytest.mark.parametrize(("text", "said", "language"), [
    ("আমার টাকা নাই", "banglish", "bn"), ("amar taka nai", "bn", "banglish"), ("my money is gone", "en", "en"), ("আমার account খালি", "bn", "bn"),
])
def test_the_letters_show_the_language(text, said, language):
    assert _checked(Reading(language=said), text).language == language


@pytest.mark.parametrize(("text", "stuck"), [
    ("taka tulte partesi na keno", True), ("why can't I use my money", True), ("আমার টাকা আটকে আছে", True), ("branch kobe khulbe", False),
])
def test_words_about_stuck_money(text, stuck):
    assert says_money_is_stuck(text) == stuck
