import pytest

from services.llm import cache, router


@pytest.fixture(autouse=True)
def tmp_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "llm")


def test_key_is_stable_and_param_order_does_not_matter():
    a = cache.key_for("hi", "m", {"temperature": 0.3, "json_mode": True})
    b = cache.key_for("hi", "m", {"json_mode": True, "temperature": 0.3})
    assert a == b


def test_key_changes_with_model_or_params():
    base = cache.key_for("hi", "m", {"temperature": 0.3})
    assert cache.key_for("hi", "m2", {"temperature": 0.3}) != base
    assert cache.key_for("hi", "m", {"temperature": 0.0}) != base


def test_round_trip_and_stats():
    assert cache.stats() == {"entries": 0, "bytes": 0}
    k = cache.key_for("नमस्ते", "m", {})
    assert cache.get(k) is None
    cache.put(k, "उत्तर", "m", "test")
    assert cache.get(k) == "उत्तर"
    assert cache.stats()["entries"] == 1


def test_corrupt_entry_is_a_miss():
    k = cache.key_for("x", "m", {})
    cache.CACHE_DIR.mkdir(parents=True)
    (cache.CACHE_DIR / f"{k}.json").write_text('{"text": "half', encoding="utf-8")
    assert cache.get(k) is None


def test_complete_json_strips_prose_around_object(monkeypatch):
    monkeypatch.setattr(router, "complete", lambda *a, **k: 'Sure! {"a": 1} hope it helps')
    assert router.complete_json("p", purpose="t") == {"a": 1}


def test_complete_json_raises_truncated_on_unclosed_object(monkeypatch):
    monkeypatch.setattr(router, "complete", lambda *a, **k: '{"beats": [{"id": 1}')
    with pytest.raises(router.TruncatedResponse):
        router.complete_json("p", purpose="t")
