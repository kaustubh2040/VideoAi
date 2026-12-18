"""v3.8: Auto pipeline building blocks - captions, shot director, explainer, scene intel, tightening."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from studio import explainer, planner, render, scene_intel, shot_director
from studio.pipeline import RunLock

LINES = [
    "क्या ब्रिटिश सेना रानी लक्ष्मीबाई को कभी जिंदा या मुर्दा पकड़ पाई थी?",
    "जून 1858 में, ग्वालियर के मैदान में अंग्रेजों की विशाल सेना ने उन्हें घेर लिया।",
    "दोनों तरफ से चलीं नंगी तलवारों की खौफनाक टक्कर से मैदान थर्रा उठा।",
    "ब्रिटिश कमांडर जनरल ह्यू रोज उनका शव हासिल करने के लिए आगे बढ़ा।",
    "ब्रिटिश रिपोर्टों के अनुसार, रानी का संकल्प था कि अंग्रेज उनका शरीर छू न सकें।",
    "कहा जाता है, वफादार साथियों ने पास ही गंगादास की कुटिया में चिता सजाई।",
    "खुद जनरल रोज ने लिखा—'विद्रोहियों में वह सबसे चतुर और सबसे वीर नेता थीं'!",
    "क्या अंग्रेजों की यह अधूरी जीत... वास्तव में उनकी सबसे बड़ी नैतिक हार नहीं थी?",
]


def words_for(line, t0=0.0, step=0.4):
    return [{"text": w, "start": t0 + i * step, "end": t0 + i * step + step - 0.05} for i, w in enumerate(line.split())]


class CaptionTests(unittest.TestCase):
    def test_no_caption_starts_with_a_postposition(self):
        for line in LINES:
            chunks = render.chunk_words(words_for(line))
            self.assertEqual(" ".join(w["text"] for c in chunks for w in c), line)
            for c in chunks[1:]:
                self.assertNotIn(render._plain(c[0]["text"]), {"में", "की", "से", "को", "ने", "का", "के"}, line)
            self.assertTrue(all(len(c) <= 5 for c in chunks))


class ShotDirectorTests(unittest.TestCase):
    intel = {"subject": {"label": "rani", "box": [0.3, 0.1, 0.7, 0.5]}, "faces": [[0.42, 0.12, 0.58, 0.24]],
             "focus": [{"label": "sword", "box": [0.6, 0.4, 0.8, 0.7]}]}

    def test_shots_cover_scene_and_cut_on_words(self):
        w = words_for(LINES[1])
        length = w[-1]["end"] + 0.2
        shots = shot_director.plan_shots(length, w, self.intel, "zoom_in")
        self.assertGreaterEqual(len(shots), 2)
        self.assertAlmostEqual(sum(s["dur"] for s in shots), length, places=3)
        starts = {round(x["start"], 4) for x in w}
        for s in shots[1:]:
            self.assertIn(round(s["start"], 4), starts)
            self.assertGreaterEqual(s["dur"], 1.09)  # v4.3: shots of 1.1 s or more
        for s in shots:
            if s["crop"]:
                size = s["crop"][2] - s["crop"][0]
                self.assertGreaterEqual(size, 0.52 - 1e-6)  # never softer than 1.9x zoom
                self.assertTrue(0 <= s["crop"][0] and s["crop"][2] <= 1 and s["crop"][3] <= 1)

    def test_short_or_masked_scene_stays_one_shot(self):
        self.assertEqual(len(shot_director.plan_shots(2.0, words_for("एक दो तीन चार"), self.intel)), 1)
        # v5.0: a masked scene keeps one render (no crop of the source) but is cut with punch-ins
        masked = shot_director.plan_shots(6.0, words_for(LINES[1]), self.intel, masked=True)
        self.assertGreaterEqual(len(masked), 2)
        self.assertTrue(all(s["crop"] is None for s in masked))
        self.assertEqual(masked[0]["label"], "full")
        self.assertTrue(all(s.get("punch", 1) > 1 for s in masked[1:]))
        live = shot_director.plan_shots(6.0, words_for(LINES[1]), self.intel, masked=True,
                                        cfg={"shots": {"pace": "live"}})
        self.assertEqual(len(live), 1)
        # v4.3: a picture with no scene facts still gets a gentle reframe cut instead of one long hold
        no_intel = shot_director.plan_shots(6.0, words_for(LINES[1]), None)
        self.assertGreaterEqual(len(no_intel), 2)
        for s in no_intel:
            if s["crop"]:
                self.assertGreaterEqual(s["crop"][2] - s["crop"][0], 0.69)

    def test_map_box_into_crop(self):
        self.assertEqual(shot_director.map_box([0.4, 0.4, 0.6, 0.6], [0.25, 0.25, 0.75, 0.75]),
                         [0.30000000000000004, 0.30000000000000004, 0.7, 0.7])
        self.assertIsNone(shot_director.map_box([0.0, 0.0, 0.1, 0.1], [0.5, 0.5, 1.0, 1.0]))


class ExplainerTests(unittest.TestCase):
    def plan(self, explain=None):
        scenes = [{"narration": l, "info_card": ""} for l in LINES]
        if explain:
            for i, e in explain.items():
                scenes[i - 1]["explain"] = e
        return {"scenes": scenes}

    def test_rules_find_dates_names_quotes_sources_and_legends(self):
        data = explainer.plan_beats({"explainer": {"max_beats": 8}}, self.plan(), None, use_ai=False, log=lambda *_: 0)
        kinds = {k: [b["type"] for b in v] for k, v in data["beats"].items()}
        self.assertNotIn("1", kinds)  # the hook owns scene 1
        self.assertIn("date", kinds["2"])
        first = data["beats"]["4"][0]  # v5.2: a titled name's first appearance is a name plate (title above)
        self.assertIn((first["text"], first.get("sub", "")), [("जनरल ह्यू रोज", ""), ("ह्यू रोज", "जनरल")])
        self.assertIn("source", kinds["5"])
        self.assertIn("legend", kinds["6"])
        self.assertEqual(kinds["7"][0], "quote")

    def test_model_cannot_put_new_facts_on_screen(self):
        bad = {2: {"type": "date", "text": "जून 1857", "anchor": "जून"},
               4: {"type": "callout", "text": "लॉर्ड कैनिंग", "anchor": "जनरल"}}
        data = explainer.plan_beats({}, self.plan(bad), None, use_ai=False, log=lambda *_: 0)
        shown = " ".join(b["text"] for v in data["beats"].values() for b in v)
        self.assertNotIn("1857", shown)
        self.assertNotIn("कैनिंग", shown)
        self.assertEqual(data["rejected_ungrounded"], 2)

    def test_written_beats_win_over_rules(self):
        good = {8: {"type": "versus", "text": "अधूरी जीत | नैतिक हार", "anchor": "अधूरी"}}
        data = explainer.plan_beats({}, self.plan(good), None, use_ai=False, log=lambda *_: 0)
        self.assertEqual(data["beats"]["8"][0]["type"], "versus")

    def test_events_render_with_libass(self):
        data = explainer.plan_beats({}, self.plan(), None, use_ai=False, log=lambda *_: 0)
        scenes, t = [], 0.0
        for l in LINES:
            w = words_for(l)
            scenes.append({"kind": "image", "audio": {"duration": w[-1]["end"] + .3, "words": w},
                           "intel": {"faces": [[0.4, 0.1, 0.6, 0.22]], "subject": {"box": [0.3, 0.1, 0.7, 0.6]},
                                     "text_zone": "top"},
                           "shots": [{"start": 0, "dur": w[-1]["end"] + .3, "crop": None}]})
        rc = {"width": 540, "height": 960, "caption_font": "Noto Sans Devanagari", "hook_seconds": 3.0}
        styles, lines, used = explainer.events(data, scenes, rc, hook_end=3.0)
        self.assertTrue(used and lines)
        for ln in lines:
            self.assertTrue(ln.startswith("Dialogue: "))
            self.assertEqual(ln.count("{"), ln.count("}"))
        with tempfile.TemporaryDirectory() as d:
            ass = Path(d) / "x.ass"
            all_words = []
            t0 = 0
            for sc in scenes:
                all_words += [{**w, "start": w["start"] + t0, "end": w["end"] + t0} for w in sc["audio"]["words"]]
                t0 += sc["audio"]["duration"]
            render.write_ass(all_words, "हुक टेक्स्ट", ass, rc, t0, scenes=scenes, beat_plan=data)
            out = Path(d) / "f.png"
            p = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=gray:s=540x960:d={t0:.2f}",
                                "-vf", f"ass={ass.name}", "-ss", "4.0", "-frames:v", "1", "-y", out.name],
                               cwd=d, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertTrue(out.is_file())


class SceneIntelTests(unittest.TestCase):
    def test_parse_ai_validates_boxes_and_effects(self):
        raw = {"subject": {"label": "rani", "box_2d": [100, 300, 600, 700]},
               "focus": [{"label": "sword", "box_2d": [400, 600, 700, 800]}, {"label": "all", "box_2d": [0, 0, 1000, 1000]}],
               "faces": [[120, 420, 240, 580]],
               "motion": [{"effect": "fire", "box_2d": [700, 100, 900, 300]}, {"effect": "person", "box_2d": [0, 0, 500, 500]}],
               "text_zone": "bottom"}
        out = scene_intel.parse_ai(raw, {"faces": [], "focus": [], "motion": []})
        self.assertEqual(out["subject"]["box"], [0.3, 0.1, 0.7, 0.6])
        self.assertEqual(len(out["focus"]), 1)
        self.assertEqual([m["effect"] for m in out["motion"]], ["fire"])
        self.assertEqual(out["text_zone"], "top")  # bottom belongs to captions
        self.assertEqual(out["source"], "gemini-vision")

    def test_local_analysis_and_cache_without_key(self):
        with tempfile.TemporaryDirectory() as d:
            img = Path(d) / "images" / "scene_01.png"
            img.parent.mkdir()
            arr = np.zeros((1600, 896, 3), np.uint8)
            arr[600:1000, 300:600] = (40, 120, 230)
            Image.fromarray(arr).save(img)
            with mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
                res = scene_intel.analyze({"llm": {}, "channel": {}}, img, {"narration": "x"})
            self.assertEqual(res["source"], "local")
            self.assertTrue(scene_intel.cache_path(img).is_file())
            x0, y0, x1, y1 = res["subject"]["box"]
            self.assertTrue(x0 < 0.5 < x1)

    def test_ai_fire_box_becomes_a_mask_on_warm_pixels_only(self):
        bgr = np.full((512, 288, 3), 60, np.uint8)
        bgr[300:420, 100:180] = (40, 140, 255)  # flame-coloured block
        mask = scene_intel.region_mask(bgr, "fire", [0.25, 0.5, 0.75, 0.9], [])
        self.assertIsNotNone(mask)
        self.assertGreater(mask[300:420, 100:180].mean(), 100)
        self.assertEqual(mask[:200].max(), 0)


class TightenTests(unittest.TestCase):
    cfg = {"channel": {"language": "Hindi"}, "llm": {"order": ["gemini"]}}
    data = {"scenes": [{"narration": "जून 1858 में ग्वालियर के विशाल मैदान में भारी लड़ाई हुई थी।"},
                       {"narration": "रानी अंग्रेजों पर बिजली बनकर बहुत तेजी से टूटीं।"}]}

    def test_rejects_new_numbers(self):
        with mock.patch.object(planner.llm, "generate", return_value=({"lines": ["जून 1857 में लड़ाई हुई।", "रानी टूटीं।"]}, [], "x")):
            self.assertIs(planner.tighten(self.cfg, self.data, 8, log=lambda *_: 0), self.data)

    def test_accepts_shorter_script(self):
        with mock.patch.object(planner.llm, "generate", return_value=({"lines": ["जून 1858 में ग्वालियर में लड़ाई हुई।", "रानी बिजली बनकर टूटीं।"]}, [], "x")):
            out = planner.tighten(self.cfg, self.data, 12, log=lambda *_: 0)
        self.assertLess(planner.word_count(out), planner.word_count(self.data))
        self.assertIn("_tightened", out)


class LockTests(unittest.TestCase):
    def test_run_lock_is_reentrant(self):
        with RunLock():
            with RunLock():
                self.assertTrue(RunLock.path.exists())
            self.assertTrue(RunLock.path.exists())  # inner exit must not release the outer lock
        self.assertFalse(RunLock.path.exists())


if __name__ == "__main__":
    unittest.main()
