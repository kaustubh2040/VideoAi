"""v4.1: crash fix, motivated transitions with sounds, topic edit styles, and animated effects."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio import (continuity, edit_templates, effects, explainer, fx_graphics, gazetteer,  # noqa: E402
                    particles, transitions)
from studio.painter_component import safe_key  # noqa: E402

HAS_FFMPEG = shutil.which("ffmpeg") is not None


def _scene(text, dur):
    words, t = [], 0.0
    toks = text.split()
    step = dur / max(1, len(toks))
    for w in toks:
        words.append({"text": w, "start": round(t, 3), "end": round(t + step * 0.9, 3)})
        t += step
    return {"kind": "image", "src": "x.png", "audio": {"duration": dur, "words": words}}


STORY = [
    ("1345 की एक रात दिल्ली पर ऐसा तूफ़ान आया जिसे लोग आज भी याद करते हैं", "night storm over medieval Delhi, lightning, heavy rain", ["rain"]),
    ("आसमान में बिजली कड़की और मूसलाधार बारिश शुरू हो गई", "lightning over fort walls, rain", []),
    ("रात नौ बजे शहर के सारे दरवाज़े बंद कर दिए गए", "closed city gates at night, torches", []),
    ("इब्न बतूता ने बारह घंटे तक प्रार्थना की", "traveller praying in a mosque by lamp light", []),
    ("सुल्तान ने उसे दिल्ली से चीन भेजा", "royal court, sultan on throne", []),
    ("और यहीं से उसकी सबसे बड़ी यात्रा शुरू हुई", "caravan leaving at sunrise", []),
]


def _plan():
    return {"title": "इब्न बतूता", "music_mood": "mystery",
            "scenes": [{"narration": n, "image_prompt": p, "fx": fx} for n, p, fx in STORY]}


def _scenes():
    return [_scene(n, 4.0) for n, _, _ in STORY]


class TestCrashFix(unittest.TestCase):
    def test_safe_key_has_no_double_underscore(self):
        self.assertNotIn("__", safe_key("paint_20261212_x__scene_01_rain"))
        self.assertNotIn("__", safe_key("paint_a___b__"))
        self.assertEqual(safe_key("____"), "painter")

    def test_new_folder_slug_never_ends_with_underscore(self):
        from studio import pipeline
        p = pipeline.new_folder({"topic": "a" * 39 + " b c d e"})
        try:
            self.assertFalse(p.name.endswith("_"))
            self.assertNotIn("__", p.name)
        finally:
            shutil.rmtree(p, ignore_errors=True)


class TestTemplates(unittest.TestCase):
    def test_eight_templates_with_complete_fields(self):
        self.assertGreaterEqual(len(edit_templates.TEMPLATES), 8)
        for name, t in edit_templates.TEMPLATES.items():
            for key in ("keywords", "moods", "transitions", "grade", "highlight", "atmosphere"):
                self.assertIn(key, t, name)

    def test_storm_story_gets_a_fitting_style(self):
        t = edit_templates.choose(_plan(), "vid1")
        self.assertIn(t["name"], edit_templates.TEMPLATES)
        self.assertTrue(t["grade"])

    def test_recent_styles_are_avoided_when_another_fits(self):
        names = set()
        recent = []
        for k in range(6):
            t = edit_templates.choose(_plan(), f"vid{k}", recent=recent[-2:])
            names.add(t["name"])
            recent.append(t["name"])
            if len(recent) >= 2:
                self.assertNotEqual(recent[-1], recent[-2])
        self.assertGreaterEqual(len(names), 2)

    def test_forced_style(self):
        self.assertEqual(edit_templates.choose(_plan(), "v", forced="folk_legend")["name"], "folk_legend")


class TestTransitions(unittest.TestCase):
    def test_every_style_is_valid_in_the_editor(self):
        for st in transitions.STYLES:
            self.assertIn(st, continuity.ALL_STYLES)

    def test_old_default_plan_still_cut_or_dissolve(self):
        plan = continuity.new_plan([_scene("a b", 2.0) for _ in range(4)])
        self.assertTrue(all(b["style"] in ("cut", "dissolve") for b in plan["boundaries"]))

    def test_story_rules(self):
        t = edit_templates.choose(_plan(), "v")
        plan = transitions.plan_boundaries(_scenes(), t, plan_scenes=_plan()["scenes"])
        styles = [b["style"] for b in plan["boundaries"]]
        self.assertEqual(len(styles), len(STORY) - 1)
        for i in range(len(styles) - 2):
            self.assertFalse(styles[i] == styles[i + 1] == styles[i + 2], styles)
        self.assertGreater(len(set(styles)), 1)
        for b in plan["boundaries"]:
            if b["style"] != "cut":
                self.assertTrue(transitions.MIN_SEC <= b["duration"] <= transitions.MAX_SEC)

    def test_each_transition_has_a_sound_on_the_change(self):
        synth = {n: f"/x/{n}.wav" for n in ("whip", "swish", "swoosh_low", "shimmer", "dip", "air")}
        cues = transitions.sfx_cues(["whip_left", "cut", "flash"], [0.26, 1 / 30, 0.36], [3, 3, 3, 3], synth)
        self.assertEqual(len(cues), 2)
        self.assertAlmostEqual(cues[0]["start"], 3 + 0.13 - 0.14, places=2)

    @unittest.skipUnless(HAS_FFMPEG, "ffmpeg missing")
    def test_join_keeps_exact_length(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            styles = ["whip_left", "flash", "dip_black"]
            fades = [transitions.STYLES[s]["sec"] for s in styles]
            durs = [1.5, 1.2, 1.4, 1.3]
            clips, lengths = [], []
            for i, du in enumerate(durs):
                L = du + (fades[i] if i < len(fades) else 0.0)
                p = d / f"c{i}.mp4"
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                                f"color=c=0x{i * 40 + 30:02x}4080:s=270x480:r=30:d={L}", "-pix_fmt", "yuv420p", p],
                               check=True)
                clips.append(p)
                lengths.append(L)
            out = d / "joined.mp4"

            def run(cmd):
                subprocess.run([str(c) for c in cmd], check=True, capture_output=True)
            from studio.render import encoder
            transitions.join(clips, lengths, styles, fades, out, 23, 30, run, encoder)
            dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                                 "-of", "csv=p=0", out]).decode())
            self.assertAlmostEqual(dur, sum(durs), delta=0.1)


class TestDetection(unittest.TestCase):
    def test_gazetteer(self):
        found = gazetteer.find("सुल्तान ने उसे दिल्ली से चीन भेजा")
        self.assertEqual([f["name"] for f in found], ["दिल्ली", "चीन"])
        self.assertEqual(gazetteer.find("वह गया और लौट आया"), [])

    def test_clock_phrases(self):
        self.assertEqual(effects.detect_clock("रात नौ बजे शहर बंद हुआ")["hour"], 9)
        c = effects.detect_clock("सुबह साढ़े चार बजे")
        self.assertEqual((c["hour"], c["minute"], c["label"]), (4, 30, "सुबह साढ़े चार बजे"))
        self.assertEqual(effects.detect_clock("पौने दस बजे")["hour"], 9)
        self.assertEqual(effects.detect_clock("आधी रात को")["hour"], 12)
        self.assertEqual(effects.detect_clock("३ बजे")["hour"], 3)
        self.assertIsNone(effects.detect_clock("बाजे बजे"))

    def test_hours(self):
        self.assertEqual(effects.detect_hours("बारह घंटे तक")["hours"], 12)
        self.assertEqual(effects.detect_hours("तीन पहर")["hours"], 9)

    def test_weather_and_figurative(self):
        w = [e[0] for e in effects.detect_weather("बिजली कड़की और बारिश हुई", "", [])]
        self.assertIn("rain", w)
        self.assertIn("lightning", w)
        self.assertEqual(effects.detect_weather("वह बिजली बनकर टूट पड़ा", "royal court", []), [])
        self.assertEqual(effects.detect_weather("राजा आग बबूला हो गया", "throne room", []), [])
        self.assertEqual(effects.detect_weather("", "snowy mountain pass", [])[0][0], "snow")


class TestDirector(unittest.TestCase):
    def test_story_gets_three_or_more_effects_at_the_right_words(self):
        res = effects.plan(_plan(), _scenes(), {"atmosphere": ["fog"]}, hook_end=3.0)
        items = res["items"]
        kinds = [i["type"] for i in items]
        self.assertTrue(res["min_ok"])
        self.assertGreaterEqual(len(items), 3)
        self.assertIn("clock", kinds)
        self.assertIn("route", kinds)
        self.assertTrue({"storm", "rain", "lightning"} & set(kinds))
        clock = next(i for i in items if i["type"] == "clock")
        self.assertEqual(clock["scene"], 3)
        self.assertEqual(clock["hour"], 9)
        # v4.3: on "रात" at the start of scene 3, once the transition into the scene has finished
        self.assertAlmostEqual(clock["start"], 8.0 + effects.SETTLE, delta=0.2)
        graphics = sorted((i["start"], i["end"]) for i in items if i["type"] in effects.GRAPHICS)
        for (a0, b0), (a1, b1) in zip(graphics, graphics[1:]):
            self.assertLessEqual(b0, a1)  # never two cards at once
        for i in items:
            if i["type"] in effects.GRAPHICS:
                self.assertGreaterEqual(i["start"], 3.0)  # never under the hook title

    def test_plain_story_still_gets_the_minimum(self):
        plan = {"scenes": [{"narration": "वह एक साधारण आदमी था", "image_prompt": "man in a village"}] * 4}
        scenes = [_scene("वह एक साधारण आदमी था", 3.0) for _ in range(4)]
        res = effects.plan(plan, scenes, {"atmosphere": ["dust", "motes"]})
        self.assertGreaterEqual(len(res["items"]), 3)
        self.assertTrue(all(i.get("filler") for i in res["items"]))

    def test_aid_scenes_are_left_alone(self):
        res = effects.plan(_plan(), _scenes(), None, hook_end=3.0, avoid_scenes={3})
        self.assertFalse(any(i["type"] == "clock" for i in res["items"]))

    def test_trim_beats(self):
        bp = {"beats": {"2": [{"type": "date"}, {"type": "source"}], "3": [{"type": "stat"}]}}
        out = effects.trim_beats(bp, [2])
        self.assertEqual(out["beats"]["2"], [{"type": "source"}])
        self.assertEqual(out["beats"]["3"], [{"type": "stat"}])


class TestGraphicsAndParticles(unittest.TestCase):
    def test_graphics_write_ass_lines(self):
        cv = explainer.Canvas(1080, 1920)
        fx_graphics.map_events(cv, 4, 7, gazetteer.find("दिल्ली से चीन")[:2], route=True)
        n = len(cv.lines)
        self.assertGreater(n, 10)
        ticks = fx_graphics.clock_events(cv, 8, 10.6, hour=9, label="रात नौ बजे")
        self.assertTrue(ticks)
        land = fx_graphics.timeline_events(cv, 11, 13.6, 1345, "1345")
        self.assertTrue(11 < land < 13.6)
        self.assertTrue(all(line.startswith("Dialogue:") for line in cv.lines))

    def test_map_data_is_coastlines_only(self):
        data = fx_graphics.map_data()
        self.assertGreater(len(data["land"]), 10)
        self.assertNotIn("borders", data)

    @unittest.skipUnless(HAS_FFMPEG, "ffmpeg missing")
    def test_particle_overlay_renders_with_alpha(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "rain.mov"
            particles.render("rain", 1.0, out, fps=30, seed=3)
            probe = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                             "stream=pix_fmt,width", "-of", "json", out]).decode()
            s = json.loads(probe)["streams"][0]
            self.assertIn("a", s["pix_fmt"])  # has transparency
            self.assertEqual(s["width"], 540)

    def test_every_effect_draws_frames(self):
        for name in particles.EFFECTS:
            frames = list(particles.frames(name, 0.2, 10, 1, strikes=[0.05]))
            self.assertEqual(len(frames), 2, name)


if __name__ == "__main__":
    unittest.main()


class TestV42Placement(unittest.TestCase):
    """v4.2: small see-through map, graphics in empty space, never on a face."""

    def _scene(self, faces, subject=None):
        return {"kind": "image", "audio": {"duration": 6.0, "words": []},
                "intel": {"faces": faces, "subject": {"box": subject or [0.3, 0.1, 0.7, 0.6]}, "focus": []}}

    def test_best_spot_avoids_a_face(self):
        from studio import layout
        boxes = layout.scene_boxes(self._scene([[0.05, 0.15, 0.40, 0.35]]), 0, 5)
        x, y, cost = layout.best_spot(1080, 1920, 432, 432, boxes)
        self.assertLess(layout.face_cover(x, y, 432, 432, 1080, 1920, boxes), 0.02)

    def test_two_people_both_kept_clear(self):
        from studio import effects, gazetteer
        sc = self._scene([[0.10, 0.20, 0.30, 0.32], [0.68, 0.22, 0.88, 0.34]], [0.05, 0.15, 0.95, 0.9])
        it = {"type": "route", "start": 0.0, "end": 4.0, "places": gazetteer.find("आगरा से गोवा")}
        lines = effects.graphic_events({"graphics": [it]}, [sc], {"width": 1080, "height": 1920})
        self.assertTrue(lines)
        from studio import layout
        x, y, w, h = it["placed"]
        self.assertLessEqual(w, 432)  # small inset, not a full-width card
        self.assertLess(layout.face_cover(x, y, w, h, 1080, 1920, layout.scene_boxes(sc, 0, 4)), 0.05)

    def test_close_up_crop_moves_the_face_box(self):
        from studio import layout
        for got, want in zip(layout.map_box([0.4, 0.4, 0.6, 0.6], [0.25, 0.25, 0.75, 0.75]), [0.3, 0.3, 0.7, 0.7]):
            self.assertAlmostEqual(got, want)
        self.assertIsNone(layout.map_box([0.0, 0.0, 0.1, 0.1], [0.25, 0.25, 0.75, 0.75]))

    def test_map_card_is_see_through(self):
        cv = explainer.Canvas(1080, 1920)
        fx_graphics.map_events(cv, 0, 3, gazetteer.find("आगरा"), pos=(50, 260))
        card = cv.lines[0]
        self.assertIn(r"\1a&H88&", card)
        self.assertEqual(fx_graphics.map_size(1080), 432)

    def test_from_to_route_with_hindi_vowel_signs(self):
        self.assertTrue(effects.MOVE.search("आगरा से गोवा तक संदेश भेजने में महीनों लगते थे।"))

    def test_second_map_must_show_a_new_place(self):
        plan = {"scenes": [{"narration": "1630 के आगरा में जासूस थे", "image_prompt": "man"},
                           {"narration": "खबरें बाहर जाती थीं", "image_prompt": "men"},
                           {"narration": "आगरा से गोवा तक संदेश भेजने में महीनों लगते थे", "image_prompt": "camels"},
                           {"narration": "अंत", "image_prompt": "court"}]}
        scenes = [_scene(s["narration"], 4.0) for s in plan["scenes"]]
        items = effects.plan(plan, scenes, None, hook_end=1.0)["items"]
        maps = [i for i in items if i["type"] in ("map", "route")]
        self.assertEqual([m["type"] for m in maps], ["route"])

    def test_fact_tag_moves_off_a_head(self):
        from studio import layout
        boxes = layout.scene_boxes(self._scene([[0.35, 0.10, 0.65, 0.25]]), 0, 4)
        lines = explainer.card_events("1630", {"width": 1080, "height": 1920}, 0, 3, boxes=boxes)
        import re as _re
        m = _re.search(r"\\move\((-?\d+),(\d+)", lines[0])
        self.assertTrue(m)
        self.assertGreater(int(m.group(2)), round(1920 * 0.075))  # not left at the top over the head

    def test_old_manuscript_is_not_evidence_for_a_later_story(self):
        from studio import archival
        self.assertTrue(archival.too_old({"author": "Afonso (fl. 1394)", "title": "Carta"}, 1630))
        self.assertFalse(archival.too_old({"title": "Agra Fort 2015.jpg"}, 1630))
        self.assertFalse(archival.too_old({"title": "Letter", "date": "1628"}, 1630))

    def test_local_face_finder_loads(self):
        import numpy as np
        from studio import scene_intel
        out = scene_intel.detect_faces_yunet(np.zeros((1024, 576, 3), dtype=np.uint8))
        self.assertEqual(out, [])
        self.assertTrue(scene_intel.YUNET.is_file())
