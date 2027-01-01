"""The bank documents, prepared before any run, and a small search over their passages."""
import json
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path

LIBRARY_FILE = Path(__file__).with_name("data") / "documents.json"
HEADING = re.compile(r"^(?:#+ *)?(?:\d{1,2}|[০-৯]{1,2}|[A-Z])\. +([^\n|]{3,60})$", re.MULTILINE)
LONGEST_PASSAGE = 1500  # Characters. Most sections fit in one passage.
SHORTEST_PASSAGE = 40  # Less than this after a heading is a line in the table of contents.
COMMON_WORDS = frozenset("the a an is are to of in for and or on my your it i you we be can do does not no if with by at from this that as how what when where who bank customer".split())
STEM_LATIN, STEM_BANGLA = 6, 5  # Letters that are compared, so that "charges" finds "charge" and "নমিনির" finds "নমিনি".
OWN_DOCUMENTS = 1.5  # A bank's own documents say more about its services than the city's general notices.
WORD = re.compile(r"[a-z0-9]+|[\u0980-\u09ff]+")


@dataclass(frozen=True)
class Passage:
    document: dict
    heading: str
    text: str
    words: Counter

    def __str__(self) -> str:
        d = self.document
        speaker = "the City Banking Office" if d["issuer"] == "CITY" else "the bank"
        return f"[{d['id']}] {d['title']} (by {speaker}, starts on {d['effective']}): {self.heading}\n{self.text}"


class Library:
    def __init__(self, documents: list[dict]):
        self.documents = {d["id"]: d for d in documents}
        self._passages = {d["id"]: split(d) for d in documents}

    @classmethod
    def load(cls) -> "Library":
        return cls(json.loads(LIBRARY_FILE.read_text(encoding="utf-8")))

    def with_change(self, document: dict, withdrawn: str) -> "Library":
        """The library as it stands in one run, after a bank replaced a document."""
        return Library([d for d in self.documents.values() if d["id"] not in (withdrawn, document["id"])] + [document])

    def published(self, bank: str, today: date) -> list[dict]:
        """This bank's and the city's documents, without replaced ones (CN-01). Nobody else can make rules.

        Announcements that start later are included, because customers ask about those too.
        """
        known = [d for d in self.documents.values() if d["issuer"] in (bank, "CITY") and date.fromisoformat(d["issued"]) <= today]
        replaced = {d["replaces"] for d in known if date.fromisoformat(d["effective"]) <= today}
        return [d for d in known if d["id"] not in replaced]

    def search(self, bank: str, query: str, today: date, limit: int) -> list[Passage]:
        """The passages that share the rarest words with the query (BM25)."""
        passages = [p for d in self.published(bank, today) for p in self._passages[d["id"]]]
        usual_length = sum(p.words.total() for p in passages) / len(passages)
        wanted = set(_words(query))
        rarity = {w: math.log(1 + len(passages) / (1 + sum(w in p.words for p in passages))) for w in wanted}

        def score(passage: Passage) -> float:
            words, length = passage.words, passage.words.total() / usual_length
            own = OWN_DOCUMENTS if passage.document["issuer"] == bank else 1
            return own * sum(rarity[w] * words[w] / (words[w] + 1.2 * (0.4 + 0.6 * length)) for w in wanted)

        ranked = sorted(passages, key=score, reverse=True)
        return [p for p in ranked[:limit] if score(p) > 0]


def split(document: dict) -> list[Passage]:
    """One passage for each section, or several for a long one."""
    body, passages = document["body"], []
    starts = [(0, 0, ""), *((m.start(), m.end(), m[1]) for m in HEADING.finditer(body))]
    for (_, start, heading), end in zip(starts, [s for s, _, _ in starts[1:]] + [len(body)], strict=True):
        rest = body[start:end].strip()
        if len(rest) < SHORTEST_PASSAGE:
            continue
        while rest:
            cut = len(rest) if len(rest) <= LONGEST_PASSAGE else max(rest.rfind("\n", 0, LONGEST_PASSAGE), LONGEST_PASSAGE // 2)
            text, rest = rest[:cut].strip(), rest[cut:].strip()
            passages.append(Passage(document, heading, text, Counter(_words(f"{document['title']} {heading} {heading} {text}"))))
    return passages


def _words(text: str) -> list[str]:
    words = WORD.findall(unicodedata.normalize("NFC", text).lower())
    return [w if w.isdigit() else w[:STEM_BANGLA if w[0] >= "\u0980" else STEM_LATIN] for w in words if w not in COMMON_WORDS]
