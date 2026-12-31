"""Heading detection by font size and section lookup, on a hand built page."""

from __future__ import annotations

import pytest

from services.ingest.parse import Line
from services.ingest.structure import body_size, build_tree, find_section

BODY = "Electric current is the rate of flow of charge through a conductor."


def _l(text, size, page=1, font="body"):
    return Line(text=text, page=page, size=size, font=font, y=0.0, x0=0.0)


@pytest.fixture
def lines():
    return [
        _l("Electricity", 20, font="title"),
        _l(BODY, 10),
        _l("11.1 Electric Current and", 14, font="h"),
        _l("Circuit", 14, font="h"),
        _l(BODY, 10),
        _l("Activity 11.1", 12, font="box"),
        _l(BODY, 10),
        _l("11.4 Ohm\u2019s Law", 14, page=2, font="h"),
        _l(BODY, 10, page=2),
        _l("11.6.1 Resistors in Series", 13, page=3, font="h2"),
        _l(BODY, 10, page=3),
        _l("12", 14, page=3, font="h"),  # a page number, not a heading
        _l(BODY, 10, page=3),
    ]


def test_body_size_is_the_common_long_line_size(lines):
    assert body_size(lines) == 10


def test_tree_nests_by_number_and_merges_wrapped_heading(lines):
    root = build_tree(lines, "Science")
    chapter = root.children[0]
    assert chapter.title == "Electricity"
    titles = [c.title for c in chapter.children]
    assert titles == ["11.1 Electric Current and Circuit", "11.4 Ohm\u2019s Law"]
    # The activity box sits inside its section, it does not outrank it.
    assert chapter.children[0].children[0].title == "Activity 11.1"
    assert chapter.children[1].children[0].number == "11.6.1"


def test_page_number_is_kept_as_body_text(lines):
    root = build_tree(lines, "Science")
    series = find_section(root, "11.6.1")
    assert "12" in series.text


@pytest.mark.parametrize(
    "query,expect",
    [
        ("11.4", "11.4 Ohm\u2019s Law"),
        ("ohm's law", "11.4 Ohm\u2019s Law"),
        ("Teach me resistors connected in series", "11.6.1 Resistors in Series"),
        ("electricity", "Electricity"),
    ],
)
def test_find_section(lines, query, expect):
    node = find_section(build_tree(lines, "Science"), query)
    assert node is not None and node.title == expect


def test_find_section_returns_none_when_nothing_matches(lines):
    assert find_section(build_tree(lines, "Science"), "photosynthesis") is None
