"""v4.7: kids stories that hang together, answers that never show early, no theatre-stage backgrounds,
no practice drawings in real videos, characters that never cover each other, and voices that differ."""
import copy
import json

import pytest
from PIL import Image, ImageDraw

from studio.config import load_config
from studio.kids import animate, art, judge, render, samples, voices, writer
from studio.kids import config as kc


@pytest.fixture
def kids_dirs(tmp_path, monkeypatch):
    for name, sub in (("KIDS", ""), ("OUTPUT", "output"), ("DATA", "data"), ("CAST", "cast")):
        monkeypatch.setattr(kc, name, tmp_path / sub if sub else tmp_path)
    (tmp_path / "cast").mkdir(parents=True, exist_ok=True)
    return tmp_path


def _cfg(real=False):
    cfg = kc.classic(kc.load({**load_config(), "_kids_overrides": {"age_band": "4-8"}}))
    cfg["images"]["order"] = ["cloudflare"] if real else ["mock"]
    return cfg


def _story(i=0):
    return writer.normalise(copy.deepcopy(samples.SAMPLES[i]))


# ---------------------------------------------------------------- story logic
def test_every_sample_story_hangs_together():
    for i in range(len(samples.SAMPLES)):
        assert writer.logic_problems(_story(i)) == [], samples.SAMPLES[i]["title"]


def test_a_lesson_the_hero_never_shows_is_flagged():
    st = _story(0)
    st["moral"] = "सब्र का फल मीठा होता है।"
    probs = " ".join(writer.logic_problems(st))
    assert "सब्र" in probs and "hero never does it" in probs


def test_again_without_a_loss_is_flagged_and_with_a_loss_is_fine():
    st = _story(0)
    k = next(i for i, s in enumerate(st["scenes"]) if s["beat"] == "solve")
    st["scenes"][k]["line"] = "गोलू के पंख फिर से चमक उठे!"
    assert any("again" in p for p in writer.logic_problems(st))
    st["scenes"][2]["line"] = "पर गोलू की चमक खो गई!"
    assert not any("again" in p for p in writer.logic_problems(st))


def test_scenes_joined_by_and_then_are_flagged():
    st = _story(0)
    for s in st["scenes"]:
        if s["beat"] in ("meet", "problem", "try", "twist", "solve"):
            s["line"] = "गोलू खुश था और खेल रहा था।"
    assert any("link the scenes" in p for p in writer.logic_problems(st))


def test_a_guess_question_that_says_its_own_answer_is_flagged():
    st = _story(0)
    k = next(i for i, s in enumerate(st["scenes"]) if s.get("interaction"))
    st["scenes"][k]["interaction"] = {**st["scenes"][k]["interaction"], "type": "guess", "answer": "लाल सेब",
                                      "prompt": "पेड़ पर लाल सेब है, बताओ क्या है?"}
    assert any("gives the answer away" in p for p in writer.logic_problems(st))


def test_the_spine_is_kept_and_checked():
    raw = copy.deepcopy(samples.SAMPLES[0])
    raw["spine"] = {"want": "एक सेब", "obstacle": "सेब ऊँचा है", "choice": "", "result": "मिलकर तोड़ा",
                    "lesson": "मिलकर काम"}
    st = writer.normalise(raw)
    assert set(st["spine"]) == set(writer.SPINE)
    assert any("spine" in p and "choice" in p for p in writer.logic_problems(st))


def test_prompt_asks_for_linked_scenes_and_more_than_one_place():
    p = writer.system_prompt(_cfg())
    assert "spine" in p and "इसलिए" in p and "2 or 3 places" in p and "फिर से" in p


# ---------------------------------------------------------------- captions
def test_question_and_answer_are_captioned_apart():
    words = [{"text": "बताओ", "start": .2, "end": .5}, {"text": "क्या", "start": .5, "end": .7},
             {"text": "होगा?", "start": .7, "end": 1.0}, {"text": "बिल्कुल", "start": 3.4, "end": 3.8},
             {"text": "सही!", "start": 3.8, "end": 4.1}]
    before, after = render.split_at_pause(words, [1.1, 3.3])
    assert [w["text"] for w in before] == ["बताओ", "क्या", "होगा?"]
    assert [w["text"] for w in after] == ["बिल्कुल", "सही!"]
    assert render.split_at_pause(words, None) == [words]


# ---------------------------------------------------------------- pictures
def test_a_stage_like_background_is_recognised(tmp_path):
    im = Image.new("RGB", (768, 1344), (120, 200, 120))
    ImageDraw.Draw(im).rectangle([0, 1150, 768, 1344], fill=(150, 150, 155))
    im.save(tmp_path / "stage.png")
    assert art.stage_like(tmp_path / "stage.png")
    for look in ("a sunny forest clearing", "a starry night village", "a cozy bathroom", "underwater coral reef"):
        art.mock_background(look, tmp_path / "bg.png", 384, 672)
        assert not art.stage_like(tmp_path / "bg.png"), look


def test_background_prompt_never_asks_for_a_stage():
    p = art.background_prompt(_cfg(), {"look": "a calm pond"}).lower()
    assert "empty stage" not in p and "no stage" in p and "edge to edge" in p


def test_practice_drawings_are_never_used_in_a_real_video(kids_dirs, monkeypatch):
    c = {"id": "chintu", "name": "चिंटू", "kind": "animal", "size": "medium", "voice": "child",
         "look": "a small white swan with golden feathers and a blue bow"}
    first = art.character(_cfg(), c, mock=True)
    assert first["provider"] == "mock"
    assert art.library() == [] and len(art.library(include_practice=True)) == 1
    assert art.credits_needed(_cfg(real=True), {"cast": [c], "places": []})["characters"] == 1

    def fake(cfg, prompt, out, w, h, seed, log=print):
        art.mock_character(c, out, w, h, art.key_colour(c["look"])) if "character" in prompt else \
            art.mock_background("a pond", out, w, h)
        return {"provider": "cloudflare"}
    monkeypatch.setattr(art, "_generate", fake)
    real = art.character(_cfg(real=True), c, log=lambda *_: None)
    assert real["provider"] == "cloudflare" and not real["reused"]
    assert [m["id"] for m in art.library()] == ["chintu"]
    again = art.character(_cfg(real=True), c, log=lambda *_: None)
    assert again["reused"]


def test_practice_and_stage_backgrounds_are_drawn_again(kids_dirs, monkeypatch):
    p = {"id": "pond", "look": "a calm blue pond with lotus flowers"}
    out = art.background(_cfg(), p, mock=True)
    assert json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))["provider"] == "mock"
    calls = []

    def fake(cfg, prompt, path, w, h, seed, log=print):
        calls.append(prompt)
        art.mock_background(p["look"], path, w, h)
        return {"provider": "cloudflare"}
    monkeypatch.setattr(art, "_generate", fake)
    art.background(_cfg(real=True), p, log=lambda *_: None)
    assert len(calls) == 1 and "no stage" in calls[0]
    art.background(_cfg(real=True), p, log=lambda *_: None)
    assert len(calls) == 1  # a good real picture is reused


# ---------------------------------------------------------------- layout and voices
def test_wide_characters_never_cover_each_other():
    sp = {"a": {"size": (700, 600), "cast_size": "big"}, "b": {"size": (700, 600), "cast_size": "big"}}
    lay = animate.layout({"on_stage": [{"id": "a", "pos": "left"}, {"id": "b", "pos": "right"}]}, sp, 1080, 1920)
    a, b = sorted(lay.values())
    assert a[0] + a[2] / 2 <= b[0] - b[2] / 2
    one = animate.layout({"on_stage": [{"id": "a", "pos": "center"}]}, sp, 1080, 1920)
    assert one["a"][4] > lay["a"][4]  # alone, a character keeps its full size


def test_characters_on_one_voice_sound_different_and_pitch_is_capped():
    cfg = _cfg()
    cfg["voices"]["small_animal"] = {"voice": "hi-IN-SwaraNeural", "rate": "+8%", "pitch": "+90Hz"}
    st = {"cast": [{"id": "a", "voice": "small_animal"}, {"id": "b", "voice": "small_animal"},
                   {"id": "c", "voice": "hero"}]}
    a, b = voices.voice_for(cfg, st, "a"), voices.voice_for(cfg, st, "b")
    assert a["pitch"] == f"+{voices.PITCH_RANGE[1]}Hz" and a != b
    assert voices.voice_for(cfg, st, "narrator") == cfg["voices"]["narrator"]


# ---------------------------------------------------------------- judge
def test_judge_scores_the_story_not_only_the_pictures():
    st = _story(2)
    n = len(st["scenes"])
    times = [(0.0, 3.0)] + [(3.0 + k * 5.0, 8.0 + k * 5.0) for k in range(n - 1)]  # a short hook, then 5 s scenes
    voice = [{"pause": [1.0, 3.5] if s.get("interaction") else None, "line_start": .2, "line_end": 4.8,
              "duration": 5.0, "words": []}
             for s in st["scenes"]]
    m = {"first_second_motion": 3, "longest_still_s": .5, "motion_mean": 3, "colourful": 60, "brightness": 140,
         "motion_per_second": [2] * 50}
    good = judge.judge("x.mp4", st, voice, times, {"assets_used": list("abcdef"), "events": 99}, [], measured=m)
    checks = {i["check"]: i for i in good["items"]}
    assert checks["story hangs together"]["ok"] and checks["the problem starts early"]["ok"]
    assert checks["calm pace for little ones"]["ok"]  # sample 2 is for ages 3-5
    st["moral"] = "सब्र का फल मीठा होता है।"
    bad = judge.judge("x.mp4", st, voice, times, {"assets_used": list("abcdef"), "events": 99}, [], measured=m)
    assert not {i["check"]: i for i in bad["items"]}["story hangs together"]["ok"] and bad["score"] < good["score"]
