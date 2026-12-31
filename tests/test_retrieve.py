"""Fusion and section scoping, with the embedder and BM25 stubbed out."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from services.ingest.chunk import Chunk
from services.rag import retrieve as rv

SECTIONS = ["11.1 Electric Current", "11.10 Overloading", "11.2 Potential Difference",
            "11.12 Safety", "11.1.1 Ammeter", "Activity 11.1"]


def _chunk(i, section):
    return Chunk(id=f"d:{i:04d}", doc_id="d", text=f"text {i}", chapter="Electricity",
                 section=section, subsection=section, page_start=1, page_end=1,
                 char_start=0, char_end=6, lang="en")


@pytest.fixture
def idx(monkeypatch):
    chunks = [_chunk(i, s) for i, s in enumerate(SECTIONS)]
    # Same order on both sides, so fused score falls with the index.
    ranks = {i: i for i in range(len(chunks))}
    monkeypatch.setattr(rv, "_dense_ranks", lambda idx, q: dict(ranks))
    monkeypatch.setattr(rv, "_sparse_ranks", lambda idx, q: dict(ranks))
    return SimpleNamespace(chunks=chunks)


def test_rrf_keeps_rank_order_and_top_k(idx):
    hits = rv.retrieve(idx, "current", top_k=3)
    assert [h.chunk.id for h in hits] == ["d:0000", "d:0001", "d:0002"]
    assert hits[0].score == pytest.approx(2 / (rv.RRF_K + 1))


def test_section_number_does_not_match_a_longer_number(idx):
    hits = rv.retrieve(idx, "current", section="11.1")
    assert {h.chunk.section for h in hits} == {"11.1 Electric Current", "11.1.1 Ammeter"}


def test_section_by_title_still_works(idx):
    hits = rv.retrieve(idx, "q", section="overloading")
    assert [h.chunk.section for h in hits] == ["11.10 Overloading"]


def test_unknown_section_falls_back_to_whole_document(idx):
    hits = rv.retrieve(idx, "q", section="chapter 4", top_k=10)
    assert len(hits) == len(SECTIONS)
