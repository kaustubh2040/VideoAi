"""v4.8: one natural storyteller voice for kids stories, no quiz by default, characters never cut in half,
effects that never cover captions, and a new Stories 18-24 section (not made for kids, discloses AI media)."""
import copy

from studio.config import load_config
from studio.kids import animate, judge, render, samples, voices, writer
from studio.kids import config as kc
from studio.stories import channel as s_channel
from studio.stories import config as s_config
from studio.stories import pipeline as s_pipeline
from studio.stories import samples as s_samples
from studio.stories import topics as s_topics
from studio.stories import writer as s_writer


def _kids(**over):
    cfg = kc.load({**load_config(), "_kids_overrides": {"age_band": "4-8"}})
    cfg["images"]["order"] = ["mock"]
    for k, v in over.items():
        cfg["story"][k] = v
    return cfg


def _stories():
    return s_config.load(load_config())


# ---------------------------------------------------------------- kids: new defaults
def test_kids_defaults_are_60_to_75_seconds_without_quiz():
    cfg = _kids()
    assert cfg["story"]["quiz"] is False and cfg["story"]["lesson_line"] is False
    assert 58 <= cfg["story"]["target_seconds"] <= 75
    assert {"mystery", "magic", "journey", "adventure"} <= set(cfg["channel"]["formats"])
    assert cfg["voices"]["engine"] == "gemini"


def test_no_quiz_and_no_lesson_label_when_switched_off():
    cfg = _kids()
    st = writer.normalise(copy.deepcopy(samples.SAMPLES[0]))
    st["scenes"][-1]["line"] = "सीख: दोस्ती सबसे बड़ी ताकत है।"
    st = writer.apply_settings(st, cfg)
    assert all(not s.get("interaction") for s in st["scenes"])
    assert all(s.get("beat") != "ask" for s in st["scenes"])
    assert not any("सीख" in s["line"] for s in st["scenes"])
    assert "दोस्ती" in st["scenes"][-1]["line"]
    assert "always null" in writer.system_prompt(cfg)


def test_quiz_still_works_when_switched_on():
    cfg = kc.classic(_kids())
    st = writer.apply_settings(writer.normalise(copy.deepcopy(samples.SAMPLES[0])), cfg)
    assert any(s.get("interaction") for s in st["scenes"])


def test_storyteller_voice_settings():
    cfg = _kids()
    tc = voices.storyteller_cfg(cfg)
    assert tc["voice"]["engine"] == "gemini" and tc["voice"]["gemini_tts_voice"]
    assert "natural" in tc["voice"]["gemini_tts_style"]
    cfg["voices"]["engine"] = "edge"
    assert voices.storyteller_cfg(cfg) is None


def test_storyteller_reads_answers_only_with_quiz():
    st = writer.normalise(copy.deepcopy(samples.SAMPLES[0]))
    off = voices.segments(_kids(), st)
    on = voices.segments(kc.classic(_kids()), st)
    assert all(s["part"] == "line" for s in off) and len(off) == len(st["scenes"])
    assert any(s["part"] == "reveal" for s in on) or not any(sc.get("interaction") for sc in st["scenes"])


# ---------------------------------------------------------------- kids: nothing overlaps
def _sprites(story):
    return {c["id"]: {"path": "x.png", "size": (400, 600), "cast_size": c["size"]} for c in story["cast"]}


def test_no_character_is_cut_in_half():
    for s in samples.SAMPLES:
        st = writer.normalise(copy.deepcopy(s))
        sp = _sprites(st)
        for sc, shot in zip(st["scenes"], animate.plan_shots(st["scenes"], sp, 1080, 1920)):
            lay = animate.layout(sc, sp, 1080, 1920)
            assert animate._half_cut(lay, shot["cx"], shot["zoom"], 1080) == [], (s["title_en"], shot)


def test_effects_stay_below_captions_and_titles():
    W, H, top = 1080, 1920, 900
    for place in ("head", "body"):
        for x in (150, 540, 930):
            fx, fy = render.fx_spot(place, (x, 1500, 380, 560), W, H, 1.0, top)
            r = render.FX_R
            assert fy - r >= top - 1 and r <= fx <= W - r


def test_judge_rewards_a_surprise_when_there_is_no_quiz():
    st = writer.apply_settings(writer.normalise(copy.deepcopy(samples.SAMPLES[0])), _kids())
    n = len(st["scenes"])
    times = [(k * 5.5, k * 5.5 + 5.5) for k in range(n)]
    voice = [{"pause": None, "line_start": .2, "line_end": 5.2, "duration": 5.5, "words": []} for _ in st["scenes"]]
    m = {"first_second_motion": 3, "longest_still_s": .5, "motion_mean": 3, "colourful": 60, "brightness": 140,
         "motion_per_second": [2] * 80}
    res = judge.judge("x.mp4", st, voice, times, {"assets_used": list("abcdef"), "events": 99}, [], measured=m)
    names = {i["check"] for i in res["items"]}
    assert "a surprise keeps them watching" in names and 0 <= res["score"] <= 100


# ---------------------------------------------------------------- stories 18-24
def test_stories_settings():
    cfg = _stories()
    assert cfg["youtube"]["made_for_kids"] is False and cfg["youtube"]["contains_synthetic_media"] is True
    assert 58 <= cfg["story"]["target_seconds"] <= 75 and cfg["voice"]["engine"] == "gemini"
    assert s_config.HOME.name == "stories"


def test_practice_stories_pass_every_check():
    cfg = _stories()
    for s in s_samples.SAMPLES:
        st = s_writer.normalise(copy.deepcopy(s))
        st["practice"] = True
        assert s_writer.validate(st, cfg) == [], s["title"]
        assert s_writer.safety_problems(st) == []


def test_safety_and_originality_checks():
    st = s_writer.normalise(copy.deepcopy(s_samples.SAMPLES[0]))
    st["scenes"][2]["narration"] = "वो अपने खोए भाई की तलाश में निकली।"
    assert s_writer.safety_problems(st) == []  # "तलाश" (search) is not a bad word
    st["scenes"][3]["narration"] = "नदी किनारे एक लाश पड़ी थी।"
    st["scenes"][4]["narration"] = "जैसे हैरी पॉटर की छड़ी।"
    probs = " ".join(s_writer.safety_problems(st))
    assert "SAFETY" in probs and "ORIGINALITY" in probs


def test_stories_never_go_out_as_made_for_kids():
    cfg = _stories()
    meta = s_pipeline.upload_meta(s_writer.normalise(copy.deepcopy(s_samples.SAMPLES[1])), cfg)
    assert meta["made_for_kids"] is False and meta["contains_synthetic_media"] is True
    assert "काल्पनिक" in meta["description"]
    assert s_channel.FORCED["made_for_kids"] is False and s_channel.FORCED["contains_synthetic_media"] is True


def test_story_ideas_rotate_and_are_original(tmp_path, monkeypatch):
    monkeypatch.setattr(s_config, "HISTORY", tmp_path / "history.json")
    monkeypatch.setattr(s_config, "TOPICS", tmp_path / "topics.txt")
    cfg = _stories()
    seen = []
    for _ in range(4):
        idea = s_topics.pick(cfg, log=lambda *_: None)
        assert idea["genre"] in s_topics.GENRES and idea["topic"]
        s_topics.remember({"topic": idea["topic"], "genre": idea["genre"], "setting": idea["setting"]})
        seen.append(idea["topic"])
    assert len(set(seen)) == 4
    assert len(s_topics.BANK) >= 20 and len({b[2] for b in s_topics.BANK}) >= 15


def test_screen_wide_effects_are_clipped_below_the_caption():
    from studio.kids import assets as A
    B = A.Board()
    B.clip_top = 500
    A.draw(B, "confetti", 1.0, 3.0, 540, 960, 1)
    assert B.lines and all(r"\clip(0,500," in ln for ln in B.lines)
    B2 = A.Board()
    A.draw(B2, "confetti", 1.0, 3.0, 540, 960, 1)
    assert not any(r"\clip(0," in ln for ln in B2.lines)
