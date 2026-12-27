import pytest

from services.llm import budget


@pytest.fixture(autouse=True)
def tmp_log(tmp_path, monkeypatch):
    monkeypatch.setattr(budget, "LOG_PATH", tmp_path / "budget.jsonl")


def test_empty_log_reports_zero():
    t = budget.today()
    assert t["billed_total"] == 0
    assert t["providers"] == {}


def test_billed_and_cached_are_counted_separately():
    budget.record(model="gemini-2.5-flash", purpose="lesson", billed=True, latency_ms=900)
    budget.record(model="gemini-2.5-flash", purpose="lesson", billed=False, latency_ms=0)
    budget.record(model="gemini-2.5-flash", purpose="lesson", billed=True, latency_ms=50, ok=False)

    g = budget.today()["providers"]["gemini"]
    assert g["billed"] == 2
    assert g["cached"] == 1
    assert g["failed"] == 1
    assert g["remaining"] == budget.DAILY_LIMITS["gemini"] - 2


def test_explicit_provider_wins_over_model_name():
    # A GROQ_MODEL override like llama-3.1-8b-instant does not look like groq by
    # name, it must still count against the groq budget.
    budget.record(model="llama-3.1-8b-instant", purpose="grade", billed=True,
                  latency_ms=10, provider="groq")
    providers = budget.today()["providers"]
    assert "groq" in providers
    assert "ollama" not in providers


def test_corrupt_lines_are_skipped(tmp_path):
    budget.record(model="gemini-2.5-flash", purpose="x", billed=True, latency_ms=1)
    with budget.LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write("{not json\n\n")
    assert budget.today()["billed_total"] == 1


def test_warning_printed_past_threshold(monkeypatch, capsys):
    monkeypatch.setitem(budget.DAILY_LIMITS, "gemini", 5)
    for _ in range(3):
        budget.record(model="gemini-2.5-flash", purpose="x", billed=True, latency_ms=1)
    assert "WARNING gemini: 3/5" in capsys.readouterr().out
