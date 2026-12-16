import json

from app.ratelimit import RateLimiter
from scripts.evaluate_retrieval import QUESTIONS, evaluate


def test_limiter_blocks_after_limit_and_per_client():
    limiter = RateLimiter(limit=2, window_seconds=60)
    assert limiter.check("a") and limiter.check("a")
    assert not limiter.check("a")
    assert limiter.check("b")


def test_limiter_window_expires(monkeypatch):
    limiter = RateLimiter(limit=1, window_seconds=10)
    t = [100.0]
    monkeypatch.setattr("app.ratelimit.time.monotonic", lambda: t[0])
    assert limiter.check("a")
    assert not limiter.check("a")
    t[0] = 111.0
    assert limiter.check("a")


def test_eval_questions_point_at_existing_clauses():
    from app.search import load_chunks

    ids = {c["id"] for c in load_chunks()}
    for item in json.loads(QUESTIONS.read_text(encoding="utf-8")):
        assert set(item["expected"]) <= ids


def test_evaluate_metrics():
    questions = [{"question": "q1", "expected": ["a"]}, {"question": "q2", "expected": ["b"]}]
    results = {"q1": [{"id": "a"}], "q2": [{"id": "x"}, {"id": "b"}]}
    out = evaluate(questions, k=2, search=lambda q, k: results[q])
    assert out["hit_at_k"] == 1.0 and out["mrr"] == 0.75
