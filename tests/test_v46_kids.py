"""v4.6: kids videos tested end to end. Eight very different sample stories, a video judge, shot variety,
things to count on screen, text that wraps instead of being cut, and effects that fire on whole words."""
import copy
import subprocess

import numpy as np
import pytest
from PIL import Image

from studio.config import load_config
from studio.kids import animate, art, assets, judge, samples, writer
from studio.kids import config as kc


def _cfg(band):
    return kc.classic(kc.load({**load_config(), "_kids_overrides": {"age_band": band}}))


@pytest.mark.parametrize("i", range(len(samples.SAMPLES)))
def test_every_sample_story_passes_the_story_rules(i):
    s = samples.SAMPLES[i]
    story = writer.normalise(copy.deepcopy(s))
    assert writer.validate(story, _cfg(s["age_band"])) == []


def test_samples_cover_many_kinds_of_story():
    st = samples.SAMPLES
    assert len({s["format"] for s in st}) >= 5
    assert {s["age_band"] for s in st} == {"3-5", "4-8", "7-12"}
    kinds = {c["kind"] for s in st for c in s["cast"]}
    assert {"animal", "bird", "child", "adult", "object"} <= kinds
    questions = {sc["interaction"]["type"] for s in st for sc in s["scenes"] if sc.get("interaction")}
    assert questions == set(writer.INTERACTIONS)
    assert {1, 2, 3} <= {len(s["cast"]) for s in st}


def test_practice_story_follows_the_idea():
    for x in samples.SAMPLES:  # each title finds its own story, even when titles share small words
        assert samples.pick({"topic": x["title"], "format": x["format"]})["title"] == x["title"]
    assert "शेर" in samples.pick({"topic": "शेर और चूहा"})["title"]
    a = samples.pick({"topic": "something new", "format": "bedtime"})
    assert a["format"] == "bedtime"


def test_effects_fire_on_whole_words_only():
    assert "zzz_sleep" not in assets.triggered("सोचो, तो रास्ता मिलता है")
    assert "zzz_sleep" in assets.triggered("ऊलू सो गया")
    assert "sparkle" in assets.triggered("मेरे दाँत चमकीले")  # a Hindi ending still counts


@pytest.mark.parametrize("text,lines", [("दोस्तों की मदद से हर खोज पूरी होती है, और हम सब खुश रहते हैं।", 2),
                                        ("सीख: रोज़ सुबह और रात ब्रश करो।", 2), ("गोलू क्या करे?", 1)])
def test_long_text_wraps_and_is_never_cut(text, lines):
    rows, size = assets.fit(text, 56, 860, lines)
    assert " ".join(rows) == text
    assert len(rows) <= lines and size > 30


def test_moral_card_shows_the_whole_lesson():
    b = assets.Board()
    lesson = "दोस्तों की मदद से हर खोज पूरी होती है, और हम सब खुश रहते हैं।"
    assets.draw(b, "moral_card", 0, 2, 540, 400, text_=lesson)
    body = "\n".join(b.lines)
    assert "रहते हैं।" in body and r"\N" in body


def test_countable_things_are_drawn_and_guessed():
    assert assets.guess_item("कितने कंकड़ हैं?") == "pebble"
    assert assets.guess_item("कितने सेब?") == "apple"
    assert assets.guess_item("कितने बच्चे?") == "star"
    for item in assets.COUNT_ITEMS:
        b = assets.Board()
        assert assets.draw(b, "count_items", 0, 3, 540, 1700, n=4, item=item)
        assert len(b.lines) >= 4
    spots = assets.item_spots(7, 1080, 1920)
    assert len(spots) == 7 and all(y > 1920 * .8 for _, y in spots)


def test_count_question_gets_an_item_from_the_writer():
    st = writer.normalise(copy.deepcopy(samples.SAMPLES[1]))
    it = next(sc["interaction"] for sc in st["scenes"] if sc.get("interaction"))
    assert it["type"] == "count" and it["item"] == "pebble"
    raw = copy.deepcopy(samples.SAMPLES[1])
    for sc in raw["scenes"]:
        if sc.get("interaction"):
            sc["interaction"].pop("item")
    it2 = next(sc["interaction"] for sc in writer.normalise(raw)["scenes"] if sc.get("interaction"))
    assert it2["item"] == "pebble"  # guessed from "कंकड़"


def _sprites(story):
    return {c["id"]: {"path": "x.png", "size": (400, 600), "cast_size": c["size"]} for c in story["cast"]}


def test_shots_vary_and_questions_stay_wide():
    for s in samples.SAMPLES:
        st = writer.normalise(copy.deepcopy(s))
        shots = animate.plan_shots(st["scenes"], _sprites(st), 1080, 1920)
        kinds = [x["kind"] for x in shots]
        assert kinds[0] == "wide"
        assert len(set(kinds)) >= 2, s["title_en"]
        for sc, x in zip(st["scenes"], shots):
            if sc.get("interaction"):
                assert x["kind"] == "wide"
            room = animate.BG_COVER * 1080 / 2 - 1080 / (2 * x["zoom"])
            assert abs(x["cx"] - 540) <= room  # the picture never runs off the background
        for a, b in zip(kinds, kinds[1:]):
            assert not (a == b == "close")


def test_overlays_follow_the_camera():
    cam = {"zoom": 1.34, "cx": 700}
    x, y = animate.to_screen(700, 1920 * animate.CAM_Y, cam, 1080, 1920)
    assert (round(x), round(y)) == (540, 960)
    x, y = animate.to_screen(300, 900, {"zoom": 1.0, "cx": 540}, 1080, 1920)
    assert round(x) == 300 and round(y) == round(900 - (animate.CAM_Y - .5) * 1920)  # same as the frames


def test_objects_do_not_breathe_and_find_targets_stay_visible(tmp_path):
    st = writer.normalise(copy.deepcopy(samples.SAMPLES[1]))
    voice = [{"duration": 3.0, "words": [], "pause": None} for _ in st["scenes"]]
    jobs = animate.build_jobs(st, voice, _sprites(st), {p["id"]: "bg.png" for p in st["places"]}, tmp_path, {})
    pot = [a for j in jobs for a in j["actors"] if a["sprite"] and a.get("still")]
    assert pot, "the pot should be drawn as a still object"
    m = animate.motion("idle", 1.1, 3, 1, 0, still=True)
    assert m["sx"] == 1 and m["sy"] == 1
    fish = writer.normalise(copy.deepcopy(samples.SAMPLES[4]))
    vo = [{"duration": 3.0, "words": [], "pause": [1, 2] if sc.get("interaction") else None} for sc in fish["scenes"]]
    jobs = animate.build_jobs(fish, vo, _sprites(fish), {p["id"]: "bg.png" for p in fish["places"]}, tmp_path, {})
    k = next(i for i, sc in enumerate(fish["scenes"]) if (sc.get("interaction") or {}).get("type") == "find")
    target = fish["scenes"][k]["interaction"]["target"]
    ids = [o["id"] for o in fish["scenes"][k]["on_stage"]]
    assert target in ids
    assert jobs[k]["actors"][ids.index(target)]["action"] not in ("hide", "walk_out")


def test_cutout_drops_grass_and_shadow_under_the_feet():
    im = Image.new("RGB", (300, 400), (0, 221, 0))
    from PIL import ImageDraw
    d = ImageDraw.Draw(im)
    d.ellipse([90, 60, 210, 340], fill=(230, 120, 60), outline=(40, 30, 50), width=6)
    d.rectangle([60, 330, 240, 380], fill=(60, 170, 40))  # a grass patch an AI painter added
    d.ellipse([80, 360, 220, 395], fill=(0, 140, 0))       # and a darker green shadow
    out, _ = art.cutout(im, (0, 221, 0))
    a = np.asarray(out)[..., 3]
    assert a[a.shape[0] // 2, a.shape[1] // 2] > 200  # the character stays
    assert out.width < 170 and out.height < 320  # the 180 px grass strip and the shadow below are gone


def _video(path, frames):
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "90x160", "-r", "6",
                          "-i", "-", "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE)
    for f in frames:
        p.stdin.write(f.astype(np.uint8).tobytes())
    p.stdin.close()
    assert p.wait() == 0


def test_judge_marks_a_still_video_as_boring(tmp_path):
    still = tmp_path / "still.mp4"
    _video(still, [np.full((160, 90, 3), 120) for _ in range(60)])
    m = judge.measure(still)
    assert m["longest_still_s"] > 5 and m["motion_mean"] < .5
    rng = np.random.default_rng(1)
    busy = tmp_path / "busy.mp4"
    base = rng.integers(0, 255, (160, 90, 3))
    _video(busy, [np.roll(base, k * 3, axis=1) for k in range(60)])
    assert judge.measure(busy)["motion_mean"] > m["motion_mean"] + 3


def test_fingerprint_is_used_for_variety():
    a = judge.fingerprint(writer.normalise(copy.deepcopy(samples.SAMPLES[0])))
    assert a["format"] == "fable" and "choose" in a["questions"] and a["places"]
