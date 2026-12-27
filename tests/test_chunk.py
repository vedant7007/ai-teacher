from services.ingest import chunk as ch
from services.ingest.parse import Line
from services.ingest.structure import Node


def _line(text, page=1):
    return Line(text=text, page=page, size=10.0, font="body", y=0.0, x0=0.0)


def _prose(n, page=1):
    # about 25 tokens each
    return [_line(f"Sentence {i} about current flowing through a wire in a circuit.", page)
            for i in range(n)]


def test_small_section_is_one_chunk():
    groups = ch._pack(_prose(5))
    assert len(groups) == 1
    assert len(groups[0]) == 5


def test_long_section_splits_with_overlap_and_stays_under_cap():
    lines = _prose(60)
    groups = ch._pack(lines)
    assert len(groups) > 1
    for g in groups[:-1]:
        assert sum(ch._tokens(l.text) for l in g) <= ch.MAX_TOKENS * 1.2
    # the next group starts with the tail of the previous one
    assert groups[1][0] in groups[0]


def test_equation_is_not_left_at_the_start_of_a_new_chunk():
    long = [_line("x" * 400) for _ in range(5)]  # exactly MAX_TOKENS
    eq = _line("V = I R (11.5)")
    groups = ch._pack(long + [eq] + _prose(20))
    assert eq in groups[0]
    assert groups[1][0] is not eq


def test_chunk_tree_carries_chapter_section_and_pages():
    root = Node(title="Book", level=-1, page=1)
    chapter = Node(title="Electricity", level=0, page=1, number="11")
    section = Node(title="Ohm's Law", level=1, page=3, number="11.4",
                   lines=_prose(4, page=3) + _prose(2, page=4))
    chapter.children.append(section)
    root.children.append(chapter)

    chunks = ch.chunk_tree(root, "doc1")
    assert len(chunks) == 1
    c = chunks[0]
    assert c.chapter == "Electricity"
    assert c.section == "Ohm's Law"
    assert (c.page_start, c.page_end) == (3, 4)
    assert c.char_end - c.char_start == len(c.text)
    assert c.id == "doc1:0000"


def test_tiny_stub_chunks_are_dropped():
    root = Node(title="Book", level=-1, page=1)
    root.children.append(Node(title="A", level=0, page=1, lines=[_line("12")]))
    root.children.append(Node(title="B", level=0, page=2, lines=_prose(4, page=2)))
    chunks = ch.chunk_tree(root, "d")
    assert [c.subsection for c in chunks] == ["B"]
