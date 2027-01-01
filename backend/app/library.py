"""The bank documents, prepared before any run, and a small search over them."""
import json
import math
import re
from collections import Counter
from datetime import date
from pathlib import Path

LIBRARY_FILE = Path(__file__).with_name("data") / "documents.json"
WORD = re.compile(r"[a-z0-9]+|[\u0980-\u09ff]+")
LONGEST_EXCERPT = 3500


class Library:
    def __init__(self, documents: list[dict]):
        self.documents = {d["id"]: d for d in documents}
        self._words = {d["id"]: Counter(_words(f"{d['title']} {d['title']} {d['body']}")) for d in documents}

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

    def search(self, bank: str, query: str, today: date, limit: int = 4) -> list[dict]:
        wanted = set(_words(query))
        documents = self.published(bank, today)
        rarity = {w: math.log(1 + len(documents) / (1 + sum(w in self._words[d["id"]] for d in documents))) for w in wanted}

        def score(document: dict) -> float:
            words = self._words[document["id"]]
            length = sum(words.values())
            return sum(rarity[w] * words[w] / (words[w] + 1.2 * (0.4 + 0.6 * length / 600)) for w in wanted)

        ranked = sorted(documents, key=score, reverse=True)
        return [d for d in ranked[:limit] if score(d) > 0]


def excerpt(document: dict) -> str:
    return f"[{document['id']}] {document['title']} (starts on {document['effective']})\n{document['body'][:LONGEST_EXCERPT]}"


def _words(text: str) -> list[str]:
    return WORD.findall(text.lower())
