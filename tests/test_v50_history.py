"""v5.0 history upgrades: fact lock helpers, map stage, top bar, evidence stamp, fast pace."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from studio import effects, explainer, map_stage, planner, top_bar


def W(text, t0=0.0):
    return [{"text": x, "start": t0 + i * 0.3, "end": t0 + i * 0.3 + 0.25} for i, x in enumerate(text.split())]


def test_spoken_dates_and_unsourced_date_is_a_problem():
    data = {"scenes": [{"narration": "5 मार्च की रात बहिर्जी अंदर गया।"}, {"narration": "फिर सुबह हुई।"}]}
    assert planner.spoken_dates(data["scenes"][0]["narration"])
    probs = planner.date_problems(data, "Shaista Khan was attacked on 5 April 1663 at Lal Mahal.")
    assert probs and "FACT" in probs[0]
    assert not planner.date_problems({"scenes": [{"narration": "5 अप्रैल की रात हमला हुआ।"}]},
                                     "The raid took place on 5 April 1663.")


def test_source_chip_needs_a_real_source_word():
    assert not explainer.source_ok({"type": "source", "text": "आम की गुठली"}, {"narration": "आम की गुठली में औज़ार"})
    assert explainer.source_ok({"type": "source", "text": "1901 की जनगणना रिपोर्ट"},
                               {"narration": "1901 की जनगणना रिपोर्ट में यही नाम है"})


def test_question_header_and_fact_chips():
    sc = [{"audio": {"duration": 4, "words": W("सोचिए")}},
          {"audio": {"duration": 5, "words": W("और डेढ़ सौ संतरी पहरा दे रहे थे")}},
          {"audio": {"duration": 5, "words": W("दो लोग आए, पाँच लाख सैनिक और 26 साल तक 1663 में")}},
          {"audio": {"duration": 5, "words": W("जवाब यह है")}}]
    chips = [c["text"] for c in top_bar.number_chips(sc, 3.0)]
    assert chips == ["डेढ़ सौ संतरी", "पाँच लाख सैनिक", "26 साल"]  # no "दो लोग", no bare year
    # v5.1: by default the question shows big in the hook only; the small header is opt-in, for a few seconds
    off = top_bar.build({"hook_overlay": "शाइस्ता खान कैसे बचा"}, sc, {"width": 1080, "height": 1920})
    assert not off["question"] and len(off["chips"]) == 3
    assert not any("शाइस्ता खान कैसे बचा?" in ln for ln in off["events"])
    cfg = {"explainer": {"question_header_seconds": 4}}
    tb = top_bar.build({"hook_overlay": "शाइस्ता खान कैसे बचा"}, sc, {"width": 1080, "height": 1920}, cfg)
    assert tb["question"].endswith("?") and len(tb["chips"]) == 3 and tb["tag_lane"] > 0.075
    q = [ln for ln in tb["events"] if "शाइस्ता खान कैसे बचा?" in ln]
    assert q and all(",0:00:07.15," in ln for ln in q)  # ends 4 s after the 3 s hook, not at the answer
    none = top_bar.build({"hook": "यह कहानी है"}, sc[:2], {"width": 1080, "height": 1920})
    assert not none["question"] and not none["chips"] and not none["events"]


def test_map_camera_lands_pins_on_screen():
    places = [{"name": "पुणे", "lat": 18.52, "lon": 73.85}, {"name": "आगरा", "lat": 27.18, "lon": 78.01}]
    cam = map_stage.plan_camera(places, 3.6, 1080, 1920)
    for x, y in cam["screen"]:
        assert 60 < x < 1020 and 200 < y < 1720
    times = map_stage.pin_times(places, 3.6, True, cam["move_end"])
    assert times[0] < times[1] < 3.6


@pytest.mark.skipif(not shutil.which("ffmpeg") or not map_stage.available(), reason="FFmpeg and relief map needed")
def test_map_stage_renders_a_clip(tmp_path):
    out = tmp_path / "m.mp4"
    cam = map_stage.render([{"name": "पुणे", "lat": 18.52, "lon": 73.85}], 1.2, out, W=270, H=480, fps=12)
    assert out.is_file() and out.stat().st_size > 1000 and cam["pin_times"]


def test_stage_labels_and_evidence_stamp_draw():
    cv = explainer.Canvas(1080, 1920)
    it = {"places": [{"name": "पुणे"}], "stage": {"screen": [[540, 960]], "pin_times": [2.0], "still_from": 2.2}}
    effects.stage_labels(cv, it, 4.0)
    assert any("पुणे" in ln for ln in cv.lines)
    cv2_ = explainer.Canvas(1080, 1920)
    effects.evidence_stamp(cv2_, {"start": 5.0, "end": 7.5, "year": "1663"}, 7.5)
    assert any("असली तस्वीर" in ln for ln in cv2_.lines) and any("1663" in ln for ln in cv2_.lines)


def test_old_config_gets_new_pace_and_depth():
    from studio.config import apply_v5
    cfg = apply_v5({"shots": {"pace": "live"}, "motion": {"parallax_strength": 0.55}})
    assert cfg["shots"]["pace"] in ("fast", "calm") and cfg["motion"]["parallax_strength"] == 0.8
    keep = apply_v5({"shots": {"pace": "live", "upgrade_pace": False}, "motion": {"parallax_strength": 0.4}})
    assert keep["shots"]["pace"] == "live" and keep["motion"]["parallax_strength"] == 0.4


def test_era_look_and_people_seeds():
    from studio import era_look, pipeline
    plan = {"period": "1663, Maratha Swarajya", "title": "शाइस्ता खान पर हमला",
            "people": [{"name": "शिवाजी महाराज", "name_en": "Shivaji", "look": "lean man, pointed beard, saffron pagadi"},
                       {"name": "शाइस्ता खान", "name_en": "Shaista Khan", "look": "heavy man, grey beard, white jama"}]}
    assert "Maratha" in era_look.era_line(plan) and era_look.era_key(plan) == "maratha"
    assert era_look.era_line({"title": "x"}, "अकबर का दरबार") .startswith("Mughal")
    one = {"narration": "रात को शिवाजी लाल महल में घुसे।"}
    both = {"narration": "शिवाजी और शाइस्ता खान आमने-सामने।"}
    assert [p["name_en"] for p in era_look.people_in(plan, one)] == ["Shivaji"]
    assert len(era_look.people_in(plan, both)) == 2
    s1 = pipeline.scene_seed(plan, one)
    assert s1 == pipeline.scene_seed(plan, {"narration": "फिर शिवाजी लौटे।"}) and s1
    assert pipeline.scene_seed(plan, both) is None
    assert pipeline.scene_seed(plan, {"narration": "सुबह हुई।"}) is None


def test_blink_is_short_and_regular():
    from studio import motion
    shut = [motion.blink_amount(i / 30, 5) for i in range(30 * 10)]
    assert max(shut) > 0.9 and sum(1 for v in shut if v > 0) < 30 * 10 * 0.08
    starts = sum(1 for a, b in zip(shut, shut[1:]) if a == 0 and b > 0)
    assert 2 <= starts <= 4


def test_timeline_fills_between_two_spoken_years_and_era_grade():
    from studio import era_look, fx_graphics
    cv = explainer.Canvas(1080, 1920)
    fx_graphics.timeline_events(cv, 0, 4, 1707, "1707", other_years=[1658])
    ev = "\n".join(cv.lines)
    assert "&H2E5BFF&" in ev and "1658" in ev  # the filled span and the start year
    cv2 = explainer.Canvas(1080, 1920)
    fx_graphics.timeline_events(cv2, 0, 4, 1707, "1707")
    assert "&H2E5BFF&" not in "\n".join(cv2.lines)
    assert era_look.era_grade({"period": "Mauryan empire, Ashoka"}).startswith("colorchannelmixer")
    assert era_look.era_grade({"period": "1663 Maratha"}).startswith("colorbalance")
    assert era_look.era_grade({"period": "space race"}) == ""
