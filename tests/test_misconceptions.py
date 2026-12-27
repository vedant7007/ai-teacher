import pytest

from services.pedagogy import misconceptions as tax

ENTRIES = list(tax.load().values())


def test_taxonomy_has_enough_entries():
    assert len(ENTRIES) >= 30


@pytest.mark.parametrize("m", ENTRIES, ids=lambda m: m.id)
def test_entry_is_complete(m):
    assert m.trigger_patterns
    assert m.correct_model
    assert m.diagnostic_question
    assert m.analogy_family in tax.ANALOGY_FAMILIES


@pytest.mark.parametrize("m", ENTRIES, ids=lambda m: m.id)
def test_correct_model_is_not_flagged_as_its_own_misconception(m):
    hit = tax.match(m.correct_model, concept_id=m.concept)
    assert hit is None or hit.id != m.id, f"fired on {hit.pattern!r}"


@pytest.mark.parametrize("answer,expected", [
    ("in parallel you just add them", "parallel_resistance_adds"),
    ("In parallel the reciprocals add", None),
    ("antibiotics will cure the flu virus", "immunity_from_antibiotics"),
    ("antibiotics do not work on a virus", None),
])
def test_negated_or_correct_phrasing(answer, expected):
    hit = tax.match(answer)
    assert (hit.id if hit else None) == expected


def test_blank_answer_matches_nothing():
    assert tax.match("") is None
    assert tax.match("   ") is None


def test_different_family_never_repeats():
    for fam in tax.ANALOGY_FAMILIES:
        assert tax.different_family(fam) != fam
