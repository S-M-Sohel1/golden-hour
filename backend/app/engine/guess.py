"""Reads a message by its words alone, for when the LLM is down.

It is right less often than the LLM. That is safe, because what a caller says is only
a claim: the bank's records still decide what is frozen or released.
"""
import re

from app.domain.assessment import Story
from app.engine.models import Intent, Reading

BANGLA_LETTER = re.compile(r"[\u0980-\u09ff]")
BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
STUCK = r"atke|atka |freez|frozen|unblock|release|tulte par\w* na|can'?t (?:i )?(?:withdraw|use|take out|spend)|on hold|আটক|ছেড়ে|ফ্রিজ|তুলতে পার"
STOLEN = r"churi|chole ge|taka ge[sc]|stolen|scam|fraud|hack|চুরি|প্রতারণ|চলে গে"
BALANCE = r"balance|koto (?:taka )?a(?:ch|s)e|ব্যালেন্স|কত টাকা আছে"
SOMEONE_ELSE = r"\b(?:wife|husband|mother|father|ammu\w*|abbu\w*)\b|স্ত্রী|স্বামী|আম্মু|আব্বু|মায়ের|বাবার"
REGULAR_INCOME = r"salary|beton|tuition|every month|proti mash|বেতন|টিউশন|প্রতি মাসে"
TWICE = r"duibar|dui bar|twice|দুইবার|দুই বার"
STORIES = (
    (Story.WRONG_NUMBER, r"(?:bhul|wrong) n(?:umber|ambar)|ভুল ন(?:ম্বর|াম্বার)"),
    (Story.DEAL, r"deliver|ডেলিভারি"),
    (Story.UNAUTHORISED, r"\b(?:pin|otp|code|app|link)\b|ki(?:ch|s)u kori na|did ?n.t make|did not make|পিন|কোড|অ্যাপ|লিংক"),
    (Story.TRICKED, r"bolse|bollo|bolche|lottery|told me|pretend|বলেছে|বলল|লটারি"),
)
AMOUNTS = ((r"(\d+(?:\.\d+)?)\s*(?:lakh|lac|লাখ|লক্ষ)", 100_000), (r"(\d+(?:\.\d+)?)\s*(?:hajar|hazar|হাজার)", 1_000), (r"(?<![\w.,-])(\d{1,3}(?:,\d{2,3})+|\d{4,7})(?![\w,-])", 1))


def guess_reading(text: str, transfer_ref: str | None = None) -> Reading:
    words = text.lower()
    return Reading(
        intent=_intent(words, transfer_ref), language="bn" if BANGLA_LETTER.search(text) else "banglish",
        about_self=not re.search(SOMEONE_ELSE, words), amount=guess_amount(words), payments=2 if re.search(TWICE, words) else None,
        story=next((story for story, pattern in STORIES if re.search(pattern, words)), Story.UNKNOWN),
        regular_income=bool(re.search(REGULAR_INCOME, words)), summary="Read without the LLM: " + text[:150],
    )


def _intent(words: str, transfer_ref: str | None) -> Intent:
    """A named transfer is almost always a theft report."""
    if transfer_ref:
        return Intent.THEFT
    for intent, pattern in ((Intent.RELEASE, STUCK), (Intent.ACCOUNT_INFO, BALANCE), (Intent.THEFT, STOLEN)):
        if re.search(pattern, words):
            return intent
    return Intent.QUESTION


def says_money_is_stuck(text: str) -> bool:
    return bool(re.search(STUCK, text.lower()))


def guess_amount(words: str) -> int | None:
    """None when several amounts are written, because one of them may be a promised prize."""
    rest, found = words.translate(BANGLA_DIGITS), set()
    for pattern, unit in AMOUNTS:
        found |= {round(float(number.replace(",", "")) * unit) for number in re.findall(pattern, rest)}
        rest = re.sub(pattern, " ", rest)
    return found.pop() if len(found) == 1 else None
