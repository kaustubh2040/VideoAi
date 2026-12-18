"""v4.3: story-first script checks, 20 reusable assets, live editing and the edit score."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from studio import (asset_library as al, audio, effects, explainer, particles, quality,  # noqa: E402
                    shot_director, youtube_ready)
from test_v41_edit_effects import _scene  # noqa: E402

HAS_FFMPEG = shutil.which("ffmpeg") is not None

# one natural line per asset
TRIGGERS = {
    "counter": "दरबार में बीस लाख रुपये खर्च हुए",
    "calendar": "15 अगस्त को फ़ैसला हुआ",
    "hourglass": "उसने सालों तक इंतज़ार किया",
    "scales": "दोनों के बीच बड़ा सौदा हुआ",
    "scroll": "बादशाह ने एक फ़रमान जारी किया",
    "seal": "आख़िर में संधि हुई",
    "crown": "उसी दिन अकबर बादशाह बने",
    "ship": "एक जहाज़ बंदरगाह पर रुका",
    "army": "सीमा पर सेना खड़ी थी",
    "magnifier": "किसी को सबूत नहीं मिला",
    "bars": "उसे कैद कर लिया गया",
    "quill": "इतिहासकार ने यह सब लिखा",
    "bell": "शाम को मंदिर में आरती होती थी",
    "stamp": "यह कहानी एक मिथक है",
    "coins": "महल में सोने के सिक्के भरे थे",
    "petals": "पूरे शहर में जश्न मना",
    "arrows": "दुश्मन पर तीरों की बौछार हुई",
    "slash": "दोनों में तलवार चली",
    "cannon": "किले पर तोप दागी गई",
    "heartbeat": "हर तरफ़ डर फैल गया",
}


class ScriptClarity(unittest.TestCase):
    def plan(self, *lines):
        return {"scenes": [{"narration": l} for l in lines]}

    def test_fact_list_is_flagged_and_story_passes(self):
        facts = self.plan("1618 में सुबह पाँच बजे दरबार खुलता था", "बीस लाख रुपये, बारह हाथी",
                          "दस किलो केसर, चार घोड़े और पाँच टन चावल", "पर असली कहानी यहाँ से शुरू होती है")
        probs = youtube_ready.clarity_problems(facts)
        self.assertGreaterEqual(youtube_ready.count_figures(facts), 6)
        self.assertTrue(any(p.startswith("STORY:") for p in probs))
        self.assertTrue(any("असली कहानी" in p or "twist" in p.lower() for p in probs))
        story = self.plan("1618 में एक पुर्तगाली दूत आगरा पहुँचा", "वह बादशाह से एक वादा लेना चाहता था",
                          "लेकिन दरबार के अपने नियम थे", "आख़िर उसे वह मिला, पर देर से")
        self.assertEqual([p for p in youtube_ready.clarity_problems(story) if p.startswith("STORY:")], [])


class AssetLibrary(unittest.TestCase):
    def test_twenty_generic_assets(self):
        self.assertEqual(len(al.ASSETS), 22)
        kinds = [a["kind"] for a in al.ASSETS.values()]
        self.assertEqual((kinds.count(al.ICON), kinds.count(al.OVERLAY), kinds.count(al.SCREEN)), (16, 4, 2))
        for name in ("coins", "petals", "arrows", "slash"):
            self.assertIn(name, particles.EFFECTS)

    def test_every_asset_has_a_trigger_line(self):
        for asset, line in TRIGGERS.items():
            with self.subTest(asset=asset):
                found = [c["asset"] for c in al.detect(line)]
                if asset in al.ALONE_OFF:  # v5.1: shown only through the counter, never as a bare icon
                    self.assertNotIn(asset, found, line)
                    continue
                self.assertIn(asset, found, line)
                for c in al.detect(line):
                    self.assertTrue(not c["label"] or all(w in line for w in c["label"].split()),
                                    f"label must be copied from the line: {c['label']}")

    def test_figurative_and_plain_lines_trigger_nothing(self):
        for line in ("वह सोने चला गया", "उसके दिल में डर नहीं था", "वह एक साधारण आदमी था", "1618 में"):
            self.assertEqual(al.detect(line), [], line)

    def test_counter_shows_the_spoken_number(self):
        c = al.parse_count("दरबार में बीस लाख रुपये खर्च हुए")
        self.assertEqual((c["value"], c["scale"], c["noun"]), (20, "लाख", "रुपये"))
        self.assertEqual(al.counter_text(c), "20 लाख")
        self.assertIsNone(al.parse_count("1618 में दो लोग आए"))

    def test_sounds_exist_in_the_synth_kit(self):
        names = set(audio.EXTRA_SYNTH) | set(audio.HISTORY_SYNTH) | {"whoosh", "hit", "riser"}
        for asset, spec in al.ASSETS.items():
            for name, _, _ in spec["sounds"]:
                self.assertIn(name, names, f"{asset} uses missing sound {name}")

    @unittest.skipUnless(HAS_FFMPEG, "ffmpeg missing")
    def test_icons_draw_and_render_with_libass(self):
        W, H = 1080, 1920
        cv = explainer.Canvas(W, H)
        t = 0.0
        for asset, line in TRIGGERS.items():
            if al.ASSETS[asset]["kind"] != al.ICON or asset in al.ALONE_OFF:
                continue
            item = next(c for c in al.detect(line) if c["asset"] == asset)
            w, h = al.box(cv, item)
            self.assertTrue(0 < w <= W and 0 < h <= H * 0.5)
            before = len(cv.lines)
            al.draw(cv, item, t, t + 2.0, 60, 300, 0.85)
            self.assertGreater(len(cv.lines), before)
            t += 2.0
        with tempfile.TemporaryDirectory() as d:
            ass = Path(d) / "a.ass"
            head = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "", "[V4+ Styles]",
                    "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
                    "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
                    "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding"]
            head += explainer.styles("Arial", H)
            head += ["", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
            ass.write_text("\n".join(head + cv.lines) + "\n", encoding="utf-8")
            r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=gray:s={W}x{H}:d={t}:r=5",
                                "-vf", "ass=a.ass", "-f", "null", "-"], cwd=d, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr[-400:])

    def test_word_overlays_have_visible_particles(self):
        for name in al.ASSETS:
            if al.ASSETS[name]["kind"] != al.OVERLAY:
                continue
            frames = list(particles.frames(name, 1.0, fps=10, seed=3))
            alpha = max(float(f[..., 3].max()) for f in frames)
            self.assertGreater(alpha, 100, name)

    @unittest.skipUnless(HAS_FFMPEG, "ffmpeg missing")
    def test_screen_filter_runs(self):
        items = [{"type": "punch", "start": 0.4, "end": 1.1}, {"type": "cannon", "start": 1.2, "end": 2.6},
                 {"type": "heartbeat", "start": 0.2, "end": 1.5}, {"type": "flashback", "start": 1.0, "end": 2.5}]
        f = al.screen_filter(items, 360, 640)
        self.assertIn("crop=360:640", f)
        r = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=360x640:d=3:r=10",
                            "-vf", f, "-f", "null", "-"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-400:])
        self.assertEqual(al.screen_filter([], 360, 640), "")


class EffectsDirector(unittest.TestCase):
    LINES = ["1618 में एक पुर्तगाली दूत आगरा पहुँचा", "दरबार में बीस लाख रुपये का सोना था",
             "लेकिन दूत को डर था कि कोई साज़िश हो रही है", "सदियों पहले किले पर तोप का धमाका हुआ था",
             "आख़िरकार दोनों के बीच संधि हुई", "और शहर में जश्न मना"]

    def test_assets_land_on_their_words_once_each(self):
        plan = {"scenes": [{"narration": l, "image_prompt": "court"} for l in self.LINES]}
        scenes = [_scene(l, 4.0) for l in self.LINES]
        fast = effects.plan(plan, scenes, {"atmosphere": ["motes"]}, cfg={"shots": {"pace": "fast"}}, hook_end=3.0)
        self.assertLessEqual(len([i for i in fast["items"] if i["type"] == "asset"]), 5)
        # v5.2 default calm pace: pictures hold longer, so up to two more icons fill the time
        res = effects.plan(plan, scenes, {"atmosphere": ["motes"]}, hook_end=3.0)
        assets = [i for i in res["items"] if i["type"] == "asset"]
        names = [i["asset"] for i in assets]
        self.assertGreaterEqual(len(assets), 3)
        self.assertLessEqual(len(assets), 7)
        self.assertEqual(len(names), len(set(names)))
        self.assertIn("counter", names)
        for it in assets:
            s0 = (it["scene"] - 1) * 4.0
            if it["kind"] == al.ICON:
                self.assertGreaterEqual(it["start"], s0 + effects.SETTLE - 1e-6)  # after the transition
                self.assertGreaterEqual(it["start"], 3.0)
        icons = sorted((i["start"], i["end"]) for i in res["items"]
                       if i["type"] in effects.GRAPHICS or i.get("kind") == al.ICON)
        for (a0, b0), (a1, b1) in zip(icons, icons[1:]):
            self.assertLessEqual(b0, a1)
        kinds = [m["type"] for m in res["moves"]]
        self.assertIn("flashback", kinds)
        self.assertIn("punch", kinds)
        punches = [m["start"] for m in res["moves"] if m["type"] == "punch"]
        for p0, p1 in zip(punches, punches[1:]):
            self.assertGreaterEqual(p1 - p0, 4.0)


class LiveEdit(unittest.TestCase):
    def test_shot_count_follows_scene_length(self):
        live = {"shots": {"pace": "live"}}
        self.assertEqual(shot_director.shot_count(2.0, live), 1)
        self.assertEqual(shot_director.shot_count(3.0, live), 2)
        self.assertEqual(shot_director.shot_count(5.0, live), 3)
        self.assertEqual(shot_director.shot_count(6.5, live), 4)
        # v5.0 "fast": a new framing about every 2 seconds
        fast = {"shots": {"pace": "fast"}}
        self.assertEqual(shot_director.shot_count(1.8, fast), 1)
        self.assertEqual(shot_director.shot_count(3.0, fast), 2)
        self.assertEqual(shot_director.shot_count(5.0, fast), 3)
        self.assertEqual(shot_director.shot_count(6.5, fast), 4)
        self.assertEqual(shot_director.shot_count(9.0, fast), 6)
        # v5.2 default "calm": a picture holds about 3-6 seconds
        self.assertEqual(shot_director.shot_count(3.0), 1)
        self.assertEqual(shot_director.shot_count(5.6), 2)
        self.assertEqual(shot_director.shot_count(9.0), 3)
        self.assertEqual(shot_director.shot_count(5.0, {"shots": {"pace": "classic"}}), 2)

    def test_sharpness_guard_skips_blurry_close_ups(self):
        import numpy as np
        from PIL import Image, ImageFilter
        rng = np.random.default_rng(1)
        img = (rng.random((640, 360)) * 255).astype("uint8")
        im = Image.fromarray(img).convert("RGB")
        top = im.crop((0, 0, 360, 320)).filter(ImageFilter.GaussianBlur(12))
        im.paste(top, (0, 0))
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.png"
            im.save(p)
            sharp = shot_director.sharpness_check(p)
            self.assertFalse(sharp([0.1, 0.05, 0.6, 0.45]))
            self.assertTrue(sharp([0.2, 0.55, 0.8, 0.95]))
            intel = {"subject": {"label": "bokeh", "box": [0.2, 0.05, 0.5, 0.3]}, "faces": [], "focus": []}
            words = _scene("एक दो तीन चार पाँच छह सात आठ नौ दस", 5.0)["audio"]["words"]
            shots = shot_director.plan_shots(5.0, words, intel, "zoom_in", sharp=sharp)
            for s in shots:
                if s["crop"]:
                    self.assertTrue(sharp(s["crop"]))

    def test_close_ups_vary_their_camera_move(self):
        intel = {"subject": {"label": "king", "box": [0.3, 0.1, 0.7, 0.5]}, "faces": [[0.42, 0.12, 0.58, 0.24]],
                 "focus": [{"label": "sword", "box": [0.6, 0.4, 0.8, 0.7]}]}
        words = _scene("एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह", 6.5)["audio"]["words"]
        shots = shot_director.plan_shots(6.5, words, intel, "zoom_in", cfg={"shots": {"pace": "fast"}})
        self.assertGreaterEqual(len(shots), 3)
        moves = [s["motion"] for s in shots]
        for m0, m1 in zip(moves, moves[1:]):
            self.assertNotEqual(m0, m1)

    def test_title_word_must_be_a_name(self):
        beats = explainer.rule_beats({"narration": "सम्राट अपने चित्रकारों को बुलाते थे"}, 2, 5, card_ok=False)
        self.assertFalse([b for b in beats if b["type"] == "callout"])
        beats = explainer.rule_beats({"narration": "तब सम्राट जहाँगीर ने कहा"}, 2, 5, card_ok=False)
        self.assertEqual([b["text"] for b in beats if b["type"] == "callout"], ["सम्राट जहाँगीर"])


class EditScore(unittest.TestCase):
    def test_slideshow_scores_low_and_live_edit_scores_high(self):
        slide = [{"seconds": 6.0, "motion": "zoom_in"} for _ in range(8)]
        low = quality.edit_score(slide, {"shown": [{"type": "motes"}]}, ["cut"] * 7)
        live_meta = [{"shots": [{"seconds": 2.0, "motion": m} for m in ("zoom_in", "drift_left", "zoom_out")]}
                     for _ in range(8)]
        live_meta[0]["shots"][0]["motion"] = "pan_down"
        fx = {"shown": [{"type": "map"}, {"type": "counter", "group": "asset"}, {"type": "coins", "group": "asset"},
                        {"type": "seal", "group": "asset"}, {"type": "rain"}],
              "moves": [{"type": "punch"}, {"type": "flashback"}], "cues": [{}] * 12}
        high = quality.edit_score(live_meta, fx, ["dissolve", "whip", "cut"])
        self.assertLess(low["score"], 5)
        self.assertGreaterEqual(high["score"], 8)
        covered = quality.edit_score(live_meta, {**fx, "graphics": [{"covers_face": True}]}, ["dissolve", "whip"])
        self.assertLess(covered["score"], high["score"])


if __name__ == "__main__":
    unittest.main()
