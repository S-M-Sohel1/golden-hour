from datetime import date

import pytest

from app.library import LONGEST_PASSAGE, Library, split

TODAY = date(2027, 1, 1)


@pytest.fixture(scope="module")
def library():
    return Library.load()


def test_replaced_and_foreign_documents_are_never_used(library):
    found = {d["id"] for d in library.published("BCB", TODAY)}
    assert "BC-M13" in found and "CN-05" in found
    assert not {"BC-M02", "BC-M03", "FC-02", "NB-M12"} & found  # Replaced, replaced, not a bank, another bank.


def test_every_section_of_a_long_document_can_be_found(library):
    longest = max(library.documents.values(), key=lambda d: len(d["body"]))
    passages = split(longest)
    assert max(len(p.text) for p in passages) <= LONGEST_PASSAGE
    assert sum(len(p.text) for p in passages) > 0.9 * len(longest["body"])  # Only the table of contents and headings are left out.
    assert any("appeal in writing to the Head of Branch Operations within 60 days" in p.text.replace("\n", " ") for p in passages)


@pytest.mark.parametrize(("bank", "words", "document"), [
    ("NEON", "nominee brother", "NB-M13"), ("OHB", "locker rent ভাড়া", "OH-N03"), ("DOEL", "নমিনি বদল", "DW-M03"), ("SKY", "credit card income", "SK-M05"),
])
def test_word_search_finds_the_document_without_the_llm(library, bank, words, document):
    assert document in [p.document["id"] for p in library.search(bank, words, TODAY, 6)]
