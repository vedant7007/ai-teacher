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


@pytest.mark.parametrize(
    "request_text,expect_minutes",
    [
        ("Teach me Chapter 4 in 20 minutes", 20),
        ("I have 1.5 hours, teach me optics", 90),
        ("Teach me in 1 hour 30 minutes", 90),
        ("2 ghante mein samjhao", 120),
        ("Teach me Ohm's law", 20),
    ],
)
def test_time_budget(request_text, expect_minutes):
    assert _intake_fallback(request_text).time_budget_minutes == expect_minutes


@pytest.mark.parametrize(
    "request_text,expect",
    [
        ("Ask me questions and test me at the end", True),
        ("Quiz me at the end", True),
        ("I have an exam tomorrow, teach me optics", True),
        ("Teach me the latest on circuits", False),
        ("Explain the contest rules of physics olympiad", False),
    ],
)
def test_final_test_flag(request_text, expect):
    assert _intake_fallback(request_text).wants_final_test is expect
