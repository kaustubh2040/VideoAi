"""v4.5: the Kids stories section. Separate settings, files and channel; never touches the history section."""
import copy
import json
import os
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from studio import youtube
from studio.config import load_config
from studio.kids import art, assets, channel, safety, topics, writer
from studio.kids import config as kc


@pytest.fixture
def kids_dirs(tmp_path, monkeypatch):
    """Point every kids folder at a temporary place so tests never touch real videos or characters."""
    for name, sub in (("KIDS", ""), ("OUTPUT", "output"), ("DATA", "data"), ("CAST", "cast")):
        monkeypatch.setattr(kc, name, tmp_path / sub if sub else tmp_path)
    monkeypatch.setattr(kc, "HISTORY", tmp_path / "data" / "history.json")
    monkeypatch.setattr(kc, "TOPICS", tmp_path / "topics.txt")
    return tmp_path


def _cfg(kids_dirs=None, band="4-8"):
    base = load_config()
    base = {**base, "_kids_overrides": {"age_band": band}}
    return kc.classic(kc.load(base))  # these tests cover the quiz-and-lesson shape


def test_59_assets_in_six_groups():
    c = assets.count()
    assert sum(c.values()) == len(assets.CATALOG) == 59
    assert set(c) == {"nature", "emotion", "magic", "interaction", "object", "frame"}
    for a in assets.CATALOG.values():
        assert a.place in {"sky", "head", "speaker", "ground", "card", "full", "feet", "transition"}


def test_every_drawn_asset_renders_without_error():
    board = assets.Board()
    events = []
    for i, (aid, a) in enumerate(assets.CATALOG.items()):
        if a.draw is None:
            continue
        kw = {}
        if aid == "quiz_card":
            kw = {"prompt": "कौन?", "options": ["A", "B"], "right": 1, "reveal_at": 1.0}
        out = assets.draw(board, aid, 0.0, 2.0, 540, 900, seed=i, **kw)
        events.append((aid, out))
    assert len(events) >= 50 and all(ok for _, ok in events)
    assert len(board.lines) > 150


def test_emoji_is_stripped_from_on_screen_text():
    assert "\U0001F622" not in assets.safe_text("रोने लगे \U0001F622")


def test_kids_settings_are_separate_and_use_the_same_keys(kids_dirs):
    base = load_config()
    cfg = _cfg(band="3-5")
    assert cfg["channel"]["age_band"] == "3-5"
    assert cfg["llm"].get("order") == base["llm"].get("order")
    assert cfg["images"]["order"] == base["images"]["order"]
    assert (cfg["images"]["width"], cfg["images"]["height"]) == (768, 1344)
    assert cfg["youtube"]["made_for_kids"] is True
    assert base["images"].get("width") != 768 or base is not cfg  # history settings object untouched
    assert (kids_dirs / "output").is_dir() and (kids_dirs / "cast").is_dir()


def test_loading_kids_settings_does_not_change_history_settings():
    base = load_config()
    snap = copy.deepcopy(base)
    kc.load(base)
    assert base == snap


def test_mock_story_passes_its_own_rules(kids_dirs):
    cfg = _cfg()
    story = writer.normalise(writer.mock_story({"topic": "गोलू", "format": "fable"}))
    assert writer.validate(story, cfg) == []
    assert len(story["scenes"]) == 10
    assert any(s.get("interaction") for s in story["scenes"])


def test_validate_flags_missing_question_and_moral(kids_dirs):
    cfg = _cfg()
    story = writer.normalise(writer.mock_story({"topic": "गोलू", "format": "fable"}))
    for s in story["scenes"]:
        s.pop("interaction", None)
    story["moral"] = ""
    for s in story["scenes"]:
        s["line"] = (s.get("line") or "").replace("सीख:", "").replace("सीख", "")
    probs = " ".join(writer.validate(story, cfg))
    assert "interaction" in probs.lower() or "सवाल" in probs or "question" in probs.lower()
    assert "moral" in probs.lower() or "सीख" in probs


def test_normalise_keeps_only_known_assets_and_actions():
    story = writer.mock_story({"topic": "x", "format": "fable"})
    story["scenes"][0]["fx"] = ["confetti", "made_up_effect"]
    story["scenes"][0]["on_stage"] = [{"id": story["cast"][0]["id"], "pos": "middle-ish", "action": "teleport"}]
    out = writer.normalise(story)
    assert "made_up_effect" not in out["scenes"][0]["fx"]
    stage = out["scenes"][0]["on_stage"]
    assert stage and all(o["action"] in writer.ACTIONS for o in stage)
    assert all(o["pos"] in writer.POSITIONS for o in stage)


@pytest.mark.parametrize("line", ["भूत ने डराया", "माचिस से आग लगा दी", "छोटा भीम आया", "यह खिलौना खरीदो"])
def test_safety_blocks_unsuitable_lines(line):
    story = writer.mock_story({"topic": "x", "format": "fable"})
    story["scenes"][3]["line"] = line
    assert safety.text_problems(story)


def test_safety_passes_a_gentle_story():
    assert safety.all_problems(writer.mock_story({"topic": "x", "format": "fable"})) == []


def test_scary_picture_words_are_blocked():
    story = writer.mock_story({"topic": "x", "format": "fable"})
    story["places"][0]["look"] = "a dark forest with a skull and a ghost"
    assert safety.art_problems(story)


def test_topic_rotation_uses_file_then_bank(kids_dirs):
    (kids_dirs / "topics.txt").write_text("# ideas\nनन्हा हाथी और बारिश | fable\n", encoding="utf-8")
    cfg = _cfg()
    first = topics.pick(cfg, log=lambda *_: None)
    assert first["topic"] == "नन्हा हाथी और बारिश"
    topics.remember({"topic": first["topic"], "format": first["format"]})
    second = topics.pick(cfg, log=lambda *_: None)
    assert second["topic"] != first["topic"] and second["source"] != "your list"


def test_cutout_removes_green_and_keeps_the_character():
    im = Image.new("RGB", (400, 500), (0, 255, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((120, 100, 280, 420), fill=(240, 240, 240), outline=(40, 40, 40), width=6)
    out, problems = art.cutout(im, (0, 255, 0))
    a = out.getchannel("A")
    w, h = a.size
    assert a.getpixel((w // 2, h // 2)) == 255
    import numpy as np
    px = np.asarray(out.convert("RGBA")).astype(int)
    greenish = (px[..., 3] > 128) & (px[..., 1] > 200) & (px[..., 0] < 80) & (px[..., 2] < 80)
    assert int(greenish.sum()) == 0
    assert h > 250  # the character is kept, not eaten away
    assert not problems


def test_green_characters_get_a_magenta_key():
    assert art.key_colour("a small green turtle with glasses") != art.key_colour("a white bunny")


def test_kids_uploads_are_always_made_for_kids(kids_dirs, monkeypatch):
    monkeypatch.setattr(channel, "SETTINGS", kids_dirs / "data" / "yt.json")
    monkeypatch.setattr(channel, "TOKEN", kids_dirs / "data" / "tok.json")
    history_settings, history_token = youtube.SETTINGS, youtube.TOKEN
    meta = {"title": "गोलू", "description": "d", "tags": ["kids"]}
    body = channel.body(meta, _cfg(), None, "private")
    assert body["status"]["selfDeclaredMadeForKids"] is True
    assert (youtube.SETTINGS, youtube.TOKEN) == (history_settings, history_token)
    saved = json.loads((kids_dirs / "data" / "yt.json").read_text(encoding="utf-8"))
    assert saved.get("made_for_kids") is True and saved.get("post_question_comment") is False


def test_kids_channel_has_its_own_token_file():
    assert channel.TOKEN != youtube.TOKEN and channel.SETTINGS != youtube.SETTINGS
    assert "kids" in str(channel.TOKEN)


def test_gitignore_keeps_kids_files_private():
    text = (Path(__file__).resolve().parents[1] / ".gitignore").read_text(encoding="utf-8")
    for line in ("kids/config.toml", "kids/output/", "kids/data/", "kids/cast/"):
        assert line in text


def test_app_has_section_switch_and_history_is_default():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=60).run()
    assert not at.exception
    radio = at.sidebar.radio[0]
    assert radio.value == "📜 History shorts"
    assert any("Local Shorts Studio" in t.value for t in at.title)
    at = radio.set_value("🧸 Kids stories").run()
    assert not at.exception
    assert any("Kids Stories Studio" in t.value for t in at.title)
    assert len(at.tabs) >= 4


@pytest.mark.skipif(os.environ.get("KIDS_SLOW") != "1", reason="full render takes about 2 minutes; KIDS_SLOW=1")
def test_full_mock_video(kids_dirs):
    from studio.kids import pipeline
    r = pipeline.make(mock=True, idea={"topic": "गोलू और लाल सेब", "format": "fable", "source": "t", "note": ""},
                      log=lambda *_: None)
    assert r["qa"]["status"] == "ready_for_review"
    assert 25 <= r["qa"]["duration"] <= 80


def test_animation_falls_back_to_threads_when_processes_are_blocked(tmp_path, monkeypatch):
    from concurrent.futures.process import BrokenProcessPool

    from studio.kids import animate

    class Refuse:
        def __init__(self, *a, **k):
            raise BrokenProcessPool("blocked")

    done = []
    monkeypatch.setattr(animate, "ProcessPoolExecutor", Refuse)
    monkeypatch.setattr(animate, "render_scene", lambda j: done.append(j["out"]) or j["out"])
    jobs = [{"out": str(tmp_path / f"{i}.mp4")} for i in range(3)]
    out = animate.render_all(jobs, workers=2, log=lambda *_: None)
    assert out == [j["out"] for j in jobs] and sorted(done) == sorted(out)


def test_chosen_format_is_respected(kids_dirs):
    (kids_dirs / "topics.txt").write_text("एक मज़ेदार सफ़र | adventure\n", encoding="utf-8")
    base = {**load_config(), "_kids_overrides": {"format": "bedtime"}}
    cfg = kc.load(base)
    idea = topics.pick(cfg, log=lambda *_: None)
    assert idea["format"] == "bedtime"
