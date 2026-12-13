"""v4.4.2: the problems from Kaustubh's Panipat run must not come back."""
import json

from studio import evidence, images, planner, youtube_ready
from studio.config import load_config


def _plan():
    return {"title": "पानीपत", "scenes": [{"narration": "1761 में 45000 सैनिक पानीपत पहुंचे।", "evidence": "x y z",
                                          "image_prompt": "army", "shot": "wide"}] * 8}


def test_wikipedia_notes_do_not_drive_evidence_check(monkeypatch):
    cfg = load_config()
    cfg = {**cfg, "quality": {**cfg["quality"], "fact_check": False, "max_revisions": 2, "min_plan_score": 0}}
    seen = []
    notes = {"notes": "Third Battle of Panipat " * 40, "sources": [{"url": "u"}], "grounded": True,
             "provider": "wikipedia"}
    monkeypatch.setattr(planner, "research", lambda *a, **k: notes)
    monkeypatch.setattr(planner, "plan", lambda *a, **k: _plan())
    monkeypatch.setattr(planner, "critique", lambda *a, **k: {"score": 9, "clarity": 9, "accuracy_risk": "low",
                                                               "ad_safety": "full", "problems": [], "fixes": []})
    real = planner.validate
    monkeypatch.setattr(planner, "validate", lambda d, n, p=None, notes="": seen.append(notes) or real(d, n, p, notes))
    monkeypatch.setattr(planner, "revise", lambda *a, **k: _plan())
    monkeypatch.setattr(planner, "tighten", lambda c, d, *a, **k: d)
    monkeypatch.setattr(planner, "load_history", lambda: [])
    planner.build_plan(cfg, {"topic": "Panipat", "format": "versus"}, log=lambda *_: None)
    assert seen and all(n == "" for n in seen)


def test_wikipedia_fact_check_gets_one_fix_round(monkeypatch):
    cfg = load_config()
    cfg = {**cfg, "quality": {**cfg["quality"], "fact_check": True, "fact_check_rounds": 3, "max_revisions": 0,
                              "min_plan_score": 0}}
    checks, fixes = [], []
    monkeypatch.setattr(planner, "research", lambda *a, **k: {"notes": "", "sources": [], "grounded": False})
    monkeypatch.setattr(planner, "plan", lambda *a, **k: _plan())
    monkeypatch.setattr(planner, "critique", lambda *a, **k: {"score": 9, "clarity": 9, "accuracy_risk": "low",
                                                               "ad_safety": "full", "problems": [], "fixes": []})
    monkeypatch.setattr(planner, "fact_check", lambda *a, **k: checks.append(1) or {
        "verdicts": [{"claim": "x", "status": "unsupported"}], "grounding": "wikipedia"})
    monkeypatch.setattr(planner, "revise", lambda c, d, r, log=None: fixes.append(r) or d)
    monkeypatch.setattr(planner, "tighten", lambda c, d, *a, **k: d)
    monkeypatch.setattr(planner, "load_history", lambda: [])
    planner.build_plan(cfg, {"topic": "Panipat", "format": "versus"}, log=lambda *_: None)
    assert len(checks) == 2 and len(fixes) == 1


def test_wiki_fact_check_skips_questions_and_is_lenient(monkeypatch):
    sent = {}
    monkeypatch.setattr(evidence, "gather", lambda *a, **k: {"text": "E" * 30000, "sources": [{"url": "u"}]})
    from studio import llm
    monkeypatch.setattr(llm, "generate", lambda c, sys_, user, **k: sent.update(sys=sys_, user=user) or (
        {"verdicts": [{"claim": "a", "status": "supported"}]}, [], "groq"))
    evidence.wiki_fact_check(load_config(), {}, ["मराठों ने तरीका क्यों बदला?", "1761 में युद्ध हुआ।"], "Panipat",
                             log=lambda *_: None)
    assert "क्यों बदला?" not in sent["user"] and "1761" in sent["user"]
    assert "E" * 10001 not in sent["user"]  # fits Groq's free per-minute token limit
    assert "Never mark a claim unsupported only because the evidence does not mention it" in sent["sys"]


def test_used_up_pictures_stop_before_any_ai_call(monkeypatch, tmp_path):
    monkeypatch.setattr(images, "_used_up_file", lambda: tmp_path / "used.txt")
    calls = []

    def fake_cf(*a, **k):
        calls.append(1)
        images.mark_used_up()
        raise images.ImagesUsedUp("Cloudflare daily free neurons used up (429)")
    monkeypatch.setattr(images, "_cloudflare", fake_cf)
    cfg = {"images": {"order": ["cloudflare"]}}
    try:
        images.preflight(cfg, log=lambda *_: None)
        raise AssertionError("should stop")
    except images.ImagesUsedUp:
        pass
    assert images.used_up_today()
    try:  # remembered: no second probe
        images.preflight(cfg, log=lambda *_: None)
    except images.ImagesUsedUp as e:
        assert "5:30 AM India time" in str(e)
    assert len(calls) == 1


def test_preflight_runs_before_topic(monkeypatch):
    from studio import pipeline
    order = []
    monkeypatch.setattr(images, "preflight", lambda *a, **k: (order.append("pictures"),
                                                               (_ for _ in ()).throw(images.ImagesUsedUp("used up")))[1])
    monkeypatch.setattr(planner, "pick_topic", lambda *a, **k: order.append("topic"))
    try:
        pipeline.prepare_one(load_config())
    except images.ImagesUsedUp:
        pass
    assert order == ["pictures"]
