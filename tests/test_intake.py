"""Offline intake parser, the path used when no model is reachable."""

from __future__ import annotations

import pytest

from services.pedagogy.planner import _intake_fallback


@pytest.mark.parametrize(
    "request_text,expect_lang",
    [
        ("Teach me photosynthesis in Tamil, 10 minutes", "ta-IN"),
        ("Explain Ohm's law in Marathi", "mr-IN"),
        ("Teach chapter 2 in Bengali please", "bn-IN"),
        ("Explain it in Telugu", "te-IN"),
        ("విద్యుత్ ప్రవాహం గురించి చెప్పండి", "te-IN"),
        ("மின்னோட்டம் பற்றி கற்பிக்கவும்", "ta-IN"),
        ("বিদ্যুৎ প্রবাহ বুঝিয়ে দাও", "bn-IN"),
        ("मला मराठी मध्ये विद्युत प्रवाह शिकवा", "mr-IN"),
        ("मुझे विद्युत धारा समझाओ", "hi-IN"),
        ("Teach me Ohm's law", "en-IN"),
    ],
)
def test_language_detection(request_text, expect_lang):
    assert _intake_fallback(request_text).language == expect_lang
