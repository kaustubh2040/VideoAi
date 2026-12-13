"""v4.4: best script kept, JSON shape repaired, Wikipedia facts, one vision call per image, AI budget,
self-repair doctor, viral story engine and loop ending."""
import copy
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from studio import doctor, evidence, llm, planner, quota, viral
from studio.config import load_config


# ---------------------------------------------------------------- reliability and efficiency
def test_json_list_is_repaired_locally():
    assert llm.fix_shape([{"a": 1}]) == {"a": 1}
    assert llm.fix_shape([{"narration": "x"}, {"narration": "y"}]) == {"scenes": [{"narration": "x"}, {"narration": "y"}]}
    assert llm.fix_shape([{"claim": "c", "status": "supported"}, {"claim": "d", "status": "unsupported"}])["verdicts"]
    assert llm.fix_shape([{"a": 1}, {"b": 2, "c": 3}]) == {"b": 2, "c": 3}
    assert llm.fix_shape({"k": 1}) == {"k": 1}


def test_plan_rank_prefers_fewer_problems_and_risk():
    assert planner.plan_rank(6.5, [], {}) > planner.plan_rank(4.0, [], {})
    assert planner.plan_rank(8, ["x", "y"], {}) < planner.plan_rank(6, [], {})
    assert planner.plan_rank(8, [], {"accuracy_risk": "high"}) < planner.plan_rank(6, [], {})


def _plan(tag, n=8):
    return {"title": f"t{tag}", "hook": "एक राजा का रहस्य", "hook_options": ["एक राजा का रहस्य", "b", "c"],
            "angle": f"angle {tag}", "takeaway": "",
            "scenes": [{"narration": f"एक राजा का रहस्य {tag} {i}", "image_prompt": "a detailed prompt here ok"}
                       for i in range(n)]}


def test_best_script_is_kept_not_the_last(monkeypatch):
    cfg = load_config()
    cfg = {**cfg, "quality": {**cfg["quality"], "fact_check": False, "max_revisions": 2, "min_plan_score": 9}}
    scores = iter([6.5, 4.0, 4.0])
    versions = iter([_plan("v2"), _plan("v3")])
    monkeypatch.setattr(planner, "research", lambda *a, **k: {"notes": "", "sources": [], "grounded": False})
    monkeypatch.setattr(planner, "plan", lambda *a, **k: _plan("v1"))
    monkeypatch.setattr(planner, "critique", lambda *a, **k: {"score": next(scores), "accuracy_risk": "low",
                                                               "ad_safety": "full", "problems": [], "fixes": []})
    monkeypatch.setattr(planner, "revise", lambda *a, **k: next(versions))
    monkeypatch.setattr(planner, "tighten", lambda c, d, *a, **k: d)
    monkeypatch.setattr(planner, "load_history", lambda: [])
    out = planner.build_plan(cfg, {"topic": "x", "format": "myth vs fact"}, log=lambda *_: None)
    assert out["title"] == "tv1" and out["_review"]["score"] == 6.5


class _Resp:
    def __init__(self, data):
        self._d = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._d


def _fake_wiki(url, params=None, headers=None, timeout=None):
    if params.get("list") == "search":
        return _Resp({"query": {"search": [{"title": "François Bernier"}]}})
    return _Resp({"query": {"pages": {"1": {"extract": "François Bernier was a French physician and traveller "
                                                       "who lived at the Mughal court for 12 years. " * 6}}}})


def test_wikipedia_grounded_fact_check(monkeypatch, tmp_path):
    monkeypatch.setattr(evidence, "CACHE", tmp_path)
    monkeypatch.setattr(evidence.requests, "get", _fake_wiki)
    monkeypatch.setattr(evidence, "_last", [0.0])
    calls = []

    def fake_generate(cfg, system, user, want_json=True, search=False, log=print, role="write"):
        calls.append((search, role, system[:30]))
        if search:  # Gemini search is busy: an answer with no sources
            return {"verdicts": [{"claim": "x", "status": "supported"}]}, [], "groq:x"
        assert "Bernier" in user and role == "check"
        return {"verdicts": [{"claim": "बर्नियर 12 साल रहे", "status": "supported"}]}, [], "groq:x"

    monkeypatch.setattr(llm, "generate", fake_generate)
    cfg = {"channel": {"language": "Hindi"}, "llm": {}, "quality": {}}
    fc = planner.fact_check(cfg, {"scenes": [{"narration": "बर्नियर 12 साल रहे"}]}, log=lambda *_: None,
                            topic_text="Bernier at the Mughal court")
    assert fc["grounding"] == "wikipedia" and fc["sources"] and not fc.get("skipped")
    assert fc["sources"][0]["url"].startswith("https://en.wikipedia.org/wiki/")
    assert calls[0][1] == "check"  # fact check now starts on Flash-Lite, Flash is kept for writing


def test_wikipedia_unreachable_never_raises(monkeypatch, tmp_path):
    monkeypatch.setattr(evidence, "CACHE", tmp_path)

    def boom(*a, **k):
        raise OSError("offline")

    monkeypatch.setattr(evidence.requests, "get", boom)
    out = evidence.gather(["anything"])
    assert out["sources"] == [] and "offline" in out["error"]


def test_ungrounded_check_costs_no_rewrite(monkeypatch):
    # v4.4.2: back to v4.3 behaviour; an ungrounded check spent extra AI calls for little gain
    cfg = load_config()
    cfg = {**cfg, "quality": {**cfg["quality"], "fact_check": True, "fact_check_rounds": 2, "max_revisions": 0,
                              "min_plan_score": 0}}
    fixed = []
    monkeypatch.setattr(planner, "research", lambda *a, **k: {"notes": "", "sources": [], "grounded": False})
    monkeypatch.setattr(planner, "plan", lambda *a, **k: _plan("v1"))
    monkeypatch.setattr(planner, "critique", lambda *a, **k: {"score": 9, "accuracy_risk": "low",
                                                               "ad_safety": "full", "problems": [], "fixes": []})
    monkeypatch.setattr(planner, "fact_check", lambda *a, **k: {
        "verdicts": [{"claim": "x", "status": "unsupported"}], "skipped": True, "ungrounded": True})
    monkeypatch.setattr(planner, "revise", lambda c, d, r, log=None: fixed.append(r) or d)
    monkeypatch.setattr(planner, "tighten", lambda c, d, *a, **k: d)
    monkeypatch.setattr(planner, "load_history", lambda: [])
    planner.build_plan(cfg, {"topic": "x", "format": "myth vs fact"}, log=lambda *_: None)
    assert not fixed


def test_one_vision_call_marks_the_scene(monkeypatch, tmp_path):
    from PIL import Image
    from studio import scene_intel
    img = tmp_path / "scene_01.png"
    Image.new("RGB", (360, 640), (120, 90, 60)).save(img)
    raw = {"ok": True, "problems": [], "subject": {"label": "king", "box_2d": [100, 200, 600, 800]},
           "faces": [[150, 350, 300, 600]], "motion": [{"effect": "fire", "box_2d": [700, 100, 900, 400]}],
           "text_zone": "top", "mood": "tense"}
    scene_intel.store_ai(img, raw)
    monkeypatch.setattr(scene_intel, "_gemini_vision", lambda *a, **k: (_ for _ in ()).throw(AssertionError("2nd call")))
    monkeypatch.setattr(scene_intel, "secret", lambda k: "key")
    out = scene_intel.analyze({"intel": {"ai_vision": True}, "llm": {}, "channel": {}}, img, {"narration": "x"})
    assert out["source"] == "gemini-vision" and out["merged_check"] and out["motion"][0]["effect"] == "fire"


def test_budget_panel_numbers(monkeypatch, tmp_path):
    monkeypatch.setattr(quota, "PATH", tmp_path / "quota.json")
    b = quota.budget({"llm": {}})
    assert b["videos_left"] >= 6 and any(r["model"] == "gemini-flash-latest" for r in b["rows"])


# ---------------------------------------------------------------- doctor
def _result(checks, edit=7.5, video="v.mp4"):
    return {"video": video, "scenes": [], "qa": {"passed": all(c[1] or not c[2] for c in checks), "edit": {"score": edit},
                                                  "checks": [{"check": n, "ok": ok, "blocking": b, "detail": "d"}
                                                             for n, ok, b in checks]}}


def test_diagnosis_order_and_reasons():
    r = _result([("edit score", False, False), ("loudness", False, False), ("title length", False, False),
                 ("no dead air", False, False)])
    d = doctor.diagnose(r)
    assert [x["problem"] for x in d[:3]] == ["title length", "loudness", "edit score"]
    assert not d[-1]["repairable"] and d[-1]["why"]


def test_short_title():
    t = "एक बहुत लंबा शीर्षक " * 8
    assert len(doctor.short_title(t)) <= 70 and not doctor.short_title(t).endswith(" ")


@pytest.fixture
def fake_video_folder(tmp_path, monkeypatch):
    from studio import pipeline
    monkeypatch.setattr(pipeline, "OUTPUT", tmp_path)
    folder = tmp_path / "vid1"
    folder.mkdir()
    (folder / "final_video.mp4").write_bytes(b"old")
    (folder / "meta.json").write_text("{}", encoding="utf-8")
    (folder / "plan.json").write_text(json.dumps({"title": "t", "scenes": []}), encoding="utf-8")
    monkeypatch.setattr(pipeline, "save_meta", lambda f, m: None)
    return folder


def test_doctor_keeps_better_and_restores_worse(fake_video_folder, monkeypatch):
    from studio import pipeline
    folder = fake_video_folder
    start = _result([("edit score", False, False), ("visual pace", False, False)], edit=5.0)

    def rerender(cfg, vid, cached_only=False, voice=None):
        assert cached_only
        if cfg["effects"]["max_assets"] > 6 and not hasattr(rerender, "done"):
            rerender.done = True
            (folder / "final_video.mp4").write_bytes(b"better")
            return _result([("edit score", True, False), ("visual pace", False, False)], edit=7.4)
        (folder / "final_video.mp4").write_bytes(b"worse")
        return _result([("edit score", False, False), ("visual pace", False, False), ("loudness", False, False)], 4.0)

    monkeypatch.setattr(pipeline, "rerender", rerender)
    cfg = load_config()
    out = doctor.treat(cfg, "vid1", start, log=lambda *_: None)
    rep = out["repair_report"]
    assert rep["repairs"][0]["outcome"] == "fixed"
    assert "previous version was kept" in rep["repairs"][1]["outcome"]
    assert (folder / "final_video.mp4").read_bytes() == b"better"
    assert len(rep["repairs"]) <= 3 and not list(folder.glob(".doctor_*"))


def test_doctor_never_loops_and_respects_budget(fake_video_folder, monkeypatch):
    from studio import pipeline
    calls = []
    monkeypatch.setattr(pipeline, "rerender", lambda *a, **k: calls.append(1) or _result([("edit score", False, False)], 5))
    cfg = {**load_config(), "doctor": {"max_repairs": 3, "max_ai_calls": 0}}
    start = _result([("edit score", False, False), ("duration", False, True)], 5)
    out = doctor.treat(cfg, "vid1", start, plan_fixer=lambda *a: pytest.fail("over budget"), log=lambda *_: None)
    assert len(calls) == 1  # each problem once
    assert any("budget" in r["outcome"] for r in out["repair_report"]["repairs"])


def test_render_failure_gets_one_retry_without_effects(monkeypatch):
    from studio import pipeline
    seen = []
    monkeypatch.setattr(pipeline, "rerender", lambda cfg, vid, cached_only=False: seen.append(cfg["effects"]["enabled"])
                        or _result([]))
    out = doctor.render_failed(load_config(), "v", RuntimeError("FFmpeg failed:\nError when evaluating"),
                               log=lambda *_: None)
    assert seen == [False] and out["repair_report"]["repairs"][0]["outcome"] == "fixed"
    assert doctor.render_failed(load_config(), "v", RuntimeError("quota"), log=lambda *_: None) is None


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_remaster_fixes_quiet_audio(tmp_path):
    from studio import quality
    v = tmp_path / "q.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=108x192:r=10:d=6",
                    "-f", "lavfi", "-i", "sine=f=330:d=6", "-af", "volume=0.02", "-shortest", "-c:v", "libx264",
                    "-c:a", "aac", str(v)], check=True)
    assert quality._loudness(v) < -25
    assert doctor.remaster_audio(v)
    assert -15.5 <= quality._loudness(v) <= -12.5


# ---------------------------------------------------------------- viral engine
def test_formats_map_to_six_structures():
    assert {viral.canonical(f) for f in load_config()["channel"]["formats"]} == set(viral.FORMATS)
    assert "LOOP ENDING" in viral.prompt_block("a day in the life")


def test_viral_problems():
    p = _plan("x")
    assert not [x for x in viral.problems(p) if not x.startswith(("RETENTION", "VALUE"))]
    p["scenes"][-1]["narration"] = "वीडियो अच्छा लगा तो लाइक करें और सब्सक्राइब करें"
    probs = viral.problems(p)
    assert any(x.startswith("LOOP:") for x in probs) and any("echo the hook" in x for x in probs)
    from studio import youtube_ready
    assert not youtube_ready.is_soft([x for x in probs if x.startswith("LOOP:")][0])


def test_best_hook_swapped_locally():
    p = _plan("x")
    p["hook_options"] = ["एक राजा का रहस्य", "तीन सौ साल तक यह राज़ छिपा रहा", "c"]
    p["scenes"][0]["narration"] = "एक राजा का रहस्य। फिर कहानी।"
    assert viral.apply_best_hook(p, {"best_hook": "तीन सौ साल तक यह राज़ छिपा रहा"})
    assert p["scenes"][0]["narration"].startswith("तीन सौ साल") and p["hook"].startswith("तीन सौ")
    assert not viral.apply_best_hook(p, {"best_hook": "made up hook"})


def test_angle_repeat_is_an_originality_problem():
    p = _plan("x")
    p["angle"] = "Bernier saw the court as an outsider doctor"
    probs = planner.validate(p, 8, {"angles": ["Bernier saw the court as an outsider doctor!"], "openings": []})
    assert any(x.startswith("ORIGINALITY: the angle") for x in probs)


def test_plan_prompt_carries_the_structure(monkeypatch):
    seen = {}
    monkeypatch.setattr(llm, "generate", lambda cfg, sys_, user, **k: seen.update(u=user) or (_plan("p"), [], "x"))
    planner.plan(load_config(), {"topic": "x", "format": "versus: two rivals, one stake"}, {"notes": ""},
                 log=lambda *_: None)
    assert "Story structure (versus)" in seen["u"] and "hook_options" in seen["u"]
