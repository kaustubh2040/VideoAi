"""v3.9: YouTube-ready layer: ad safety, channel variety, retention structure, readiness report."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio import youtube_ready as yr  # noqa: E402


def _plan(**kw):
    base = {
        "title": "लाचित ने मुग़लों को पानी में कैसे हराया",
        "hook": "एक बीमार सेनापति ने मुग़लों की सबसे बड़ी नौसेना रोक दी",
        "hook_overlay": "बीमार सेनापति, बड़ी जीत",
        "takeaway": "असली ताक़त ज़मीन को जानने में थी",
        "title_options": ["लाचित ने मुग़लों को पानी में कैसे हराया", "सरायघाट: नदी जिसने साम्राज्य रोका",
                          "एक बीमार सेनापति की सबसे बड़ी जीत"],
        "retention": {"open_loop_scene": 2, "rehook_scene": 5, "loop_ending": True},
        "music_mood": "epic",
        "scenes": [
            {"narration": "एक बीमार सेनापति ने मुग़लों की सबसे बड़ी नौसेना रोक दी", "shot": "close-up",
             "image_prompt": "close-up of an Ahom general on a wooden boat at dawn, torch light"},
            {"narration": "पर सवाल ये है, कैसे?", "shot": "wide",
             "image_prompt": "wide aerial view of the Brahmaputra river with many wooden boats"},
            {"narration": "असली ताक़त ज़मीन को जानने में थी", "shot": "medium",
             "image_prompt": "medium shot of soldiers studying the river bank, morning mist"},
            {"narration": "और इसी नदी पर इतिहास बदल गया... क्या आप ये कहानी जानते थे?", "shot": "wide",
             "image_prompt": "wide shot of the river at sunset with boats returning"},
        ],
    }
    base.update(kw)
    return base


class AdSafety(unittest.TestCase):
    def test_clean_plan_has_no_problems(self):
        self.assertEqual(yr.ad_safety_problems(_plan()), [])

    def test_gore_in_image_prompt_is_flagged(self):
        p = _plan()
        p["scenes"][1]["image_prompt"] = "battlefield covered in blood and severed heads, corpses everywhere"
        probs = " | ".join(yr.ad_safety_problems(p))
        self.assertIn("scene 2", probs)
        self.assertIn("blood", probs)

    def test_factual_death_narration_is_allowed(self):
        p = _plan()
        p["scenes"][2]["narration"] = "वह इसी युद्ध में मारा गया और उसकी मौत ने सबको बदल दिया"
        self.assertEqual(yr.ad_safety_problems(p), [])

    def test_graphic_hindi_narration_is_flagged(self):
        p = _plan()
        p["scenes"][2]["narration"] = "मैदान खून से लथपथ लाशों से भर गया"
        self.assertTrue(yr.ad_safety_problems(p))

    def test_word_boundaries(self):
        p = _plan()
        p["scenes"][0]["image_prompt"] = "a royal bloodline portrait in a palace hall, soft candle light"
        self.assertEqual(yr.ad_safety_problems(p), [])

    def test_profanity_in_title_is_flagged(self):
        self.assertTrue(yr.ad_safety_problems(_plan(title="What the fuck happened at Panipat")))


class Variety(unittest.TestCase):
    def test_empty_history_has_no_problems(self):
        self.assertEqual(yr.variety_problems(_plan(), yr.channel_patterns([])), [])

    def test_repeated_opening_is_flagged(self):
        hist = [{"hook": "एक बीमार सेनापति ने सब बदल दिया", "title": "x", "first_shot": "wide", "music_mood": "calm"}]
        probs = yr.variety_problems(_plan(), yr.channel_patterns(hist))
        self.assertTrue(any("opening" in p for p in probs))

    def test_same_first_shot_and_mood_three_times_is_flagged(self):
        hist = [{"hook": f"अलग शुरुआत {i}", "title": f"t{i}", "first_shot": "close-up", "music_mood": "epic"}
                for i in range(3)]
        probs = yr.variety_problems(_plan(), yr.channel_patterns(hist))
        self.assertTrue(any("first shot" in p for p in probs))

    def test_hindi_vowel_signs_survive(self):
        self.assertEqual(yr._opening("सेनापति ने, मुग़लों को! रोका"), "सेनापति ने मुग़लों")

    def test_avoid_block_lists_recent_openings(self):
        hist = [{"hook": "सिंहगड की रात एक गोह", "title": "सिंहगड की रात", "first_shot": "wide", "music_mood": "tense"}]
        block = yr.avoid_block(yr.channel_patterns(hist))
        self.assertIn("सिंहगड की रात", block)
        self.assertEqual(yr.avoid_block(yr.channel_patterns([])), "")


class Structure(unittest.TestCase):
    def test_complete_plan_passes(self):
        self.assertEqual(yr.structure_problems(_plan()), [])

    def test_missing_takeaway_and_titles(self):
        probs = " | ".join(yr.structure_problems(_plan(takeaway="", title_options=[])))
        self.assertIn("takeaway", probs)
        self.assertIn("title options", probs)

    def test_takeaway_need_not_be_spoken(self):
        # v4.9: a moral the story never built up broke the Red Fort video; the takeaway may live in the description
        probs = yr.structure_problems(_plan(takeaway="यह लाइन कहीं बोली नहीं गई है बिल्कुल"))
        self.assertFalse(any("spoken" in p for p in probs))


class Readiness(unittest.TestCase):
    CFG = {"quality": {"min_seconds": 25, "max_seconds": 50}, "youtube": {"contains_synthetic_media": True}}

    def test_bare_old_plan_does_not_crash(self):
        rep = yr.readiness({"title": "t", "scenes": [{"narration": "a"}]}, {"description": ""}, self.CFG)
        self.assertIn("score", rep)
        self.assertLess(rep["score"], 100)

    def test_good_plan_scores_high(self):
        meta = {"title": _plan()["title"],
                "description": "x\nSources:\n- a: https://a\nVisuals are AI-generated illustrations, not archival footage.\n#shorts #history",
                "qa": {"duration": 41, "passed": True, "checks": []}}
        plan = _plan(_review={"ad_safety": "full", "retention": 8, "value": 8},
                     _fact_check={"verdicts": [{"claim": "c", "status": "supported"}]})
        rep = yr.readiness(plan, meta, self.CFG)
        self.assertGreaterEqual(rep["score"], 85, rep)
        self.assertEqual(len(rep["title_options"]), 3)

    def test_report_files(self):
        d = Path(tempfile.mkdtemp())
        try:
            rep = yr.readiness(_plan(), {"title": "t", "description": ""}, self.CFG)
            path = yr.write_report(d, rep)
            self.assertTrue(path.is_file())
            self.assertIn("score", path.read_text(encoding="utf-8").lower())
            self.assertEqual(len((d / "upload" / "title_options.txt").read_text(encoding="utf-8").splitlines()), 3)
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()


class PlannerIntegration(unittest.TestCase):
    def _cfg(self):
        return {"channel": {"language": "Hindi", "niche": "n", "audience": "a", "visual_style": "v"},
                "images": {"scenes": 4}, "llm": {"gemini_search_grounding": False},
                "quality": {"target_seconds": 40, "min_plan_score": 7.5, "max_revisions": 2, "fact_check": False}}

    def test_validate_flags_gore_structure_and_variety(self):
        from studio import planner
        p = _plan(takeaway="")
        p["scenes"][1]["image_prompt"] = "a battlefield full of corpses and blood at dusk, wide view"
        hist = yr.channel_patterns([{"hook": p["hook"], "title": "x", "first_shot": "", "music_mood": ""}])
        issues = " | ".join(planner.validate(p, 4, hist))
        self.assertIn("AD-SAFETY", issues)
        self.assertIn("takeaway", issues)
        self.assertIn("ORIGINALITY", issues)

    def test_normalize_keeps_new_fields(self):
        from studio import planner
        p = planner.normalize_plan({**_plan(), "title_options": "एक, दो"}, 4)
        self.assertEqual(p["title_options"], ["एक, दो"])
        self.assertIsInstance(p["retention"], dict)
        bare = planner.normalize_plan({"scenes": [{"narration": "a b c"}]}, 1)
        self.assertEqual(bare["takeaway"], "")
        self.assertEqual(bare["title_options"], [])
        self.assertEqual(bare["retention"], {})

    def test_limited_ad_safety_forces_a_revision(self):
        from studio import llm, planner
        calls = {"critic": 0, "write": 0}

        def fake(cfg, system, user, want_json=True, search=False, log=print, role="write"):
            if "film script editor" in system.lower():  # v4.9 read-aloud pass, not a rewrite of the plan
                return {"lines": None}, [], "x"
            if "critic" in system.lower():
                calls["critic"] += 1
                rating = "limited" if calls["critic"] == 1 else "full"
                return {"score": 9, "accuracy_risk": "low", "ad_safety": rating, "problems": [], "fixes": []}, [], "x"
            calls["write"] += 1
            return json.loads(json.dumps(_plan())), [], "x"
        orig, orig_hist = llm.generate, planner.load_history
        llm.generate, planner.load_history = fake, lambda: []
        try:
            data = planner.build_plan(self._cfg(), {"topic": "t", "format": "f"}, log=lambda *_: None)
        finally:
            llm.generate, planner.load_history = orig, orig_hist
        self.assertEqual(calls["critic"], 2)
        self.assertEqual(calls["write"], 2)  # first draft + one revision
        self.assertEqual(data["_review"]["ad_safety"], "full")
        self.assertEqual(data["_variety"], [])

    def test_tighten_keeps_takeaway_in_step(self):
        from studio import llm, planner
        p = _plan()
        new_lines = [s["narration"] for s in p["scenes"]]
        new_lines[2] = "असली ताक़त ज़मीन जानने में"
        orig = llm.generate
        llm.generate = lambda *a, **k: ({"lines": new_lines}, [], "x")
        try:
            out = planner.tighten({"channel": {"language": "Hindi"}}, p, 5, log=lambda *_: None)
        finally:
            llm.generate = orig
        self.assertEqual(out["takeaway"], "असली ताक़त ज़मीन जानने में")


class RenderAndPackage(unittest.TestCase):
    def test_style_prompt_forbids_gore(self):
        from studio import pipeline
        cfg = {"channel": {"visual_style": "film still"}}
        text = pipeline._style_prompt(cfg, {}, {"narration": "n", "image_prompt": "a battle at dawn"})
        self.assertIn("No blood", text)

    def test_vision_prompt_checks_violence(self):
        src = (ROOT / "studio" / "images.py").read_text(encoding="utf-8")
        self.assertIn("youtube_ready.IMAGE_CHECK", src)

    def test_qa_ad_safety_check_blocks_gore(self):
        from studio import quality
        p = _plan()
        p["scenes"][0]["narration"] = "मैदान खून से लथपथ था"
        c = quality.ad_safety_check(p)
        self.assertFalse(c["ok"])
        self.assertTrue(c["blocking"])
        ok = quality.ad_safety_check(_plan(_review={"ad_safety": "limited"}))
        self.assertTrue(ok["ok"] is False and ok["blocking"] is False)
        self.assertTrue(quality.ad_safety_check(_plan())["ok"])

    def test_export_writes_readiness_and_title_options(self):
        from studio import pipeline
        d = Path(tempfile.mkdtemp())
        try:
            cfg = {"quality": {"min_seconds": 25, "max_seconds": 50}, "youtube": {}, "render": {}}
            meta = {"title": "t", "description": "d"}
            pipeline.export_upload_package(cfg, d, _plan(), meta)
            self.assertTrue((d / "upload" / "READINESS.md").is_file())
            self.assertIn("score", meta.get("readiness", {}))
            self.assertEqual(meta["title_options"], _plan()["title_options"])
        finally:
            shutil.rmtree(d, ignore_errors=True)


class QuotaAndFalseAlarms(unittest.TestCase):
    def test_factual_title_and_bandaged_soldier_pass(self):
        p = _plan(title="Why Sambhaji Maharaj was executed")
        p["scenes"][0]["image_prompt"] = "a wounded Maratha soldier with a cloth bandage resting by a fort wall"
        self.assertEqual(yr.ad_safety_problems(p), [])

    def test_structure_notes_alone_do_not_cost_a_revision(self):
        from studio import llm, planner
        calls = {"write": 0}

        def fake(cfg, system, user, want_json=True, search=False, log=print, role="write"):
            if "film script editor" in system.lower():  # v4.9 read-aloud pass, not a rewrite of the plan
                return {"lines": None}, [], "x"
            if "critic" in system.lower():
                return {"score": 9, "accuracy_risk": "low", "ad_safety": "full", "problems": [], "fixes": []}, [], "x"
            calls["write"] += 1
            return json.loads(json.dumps(_plan(takeaway=""))), [], "x"
        orig, orig_hist = llm.generate, planner.load_history
        llm.generate, planner.load_history = fake, lambda: []
        try:
            planner.build_plan(PlannerIntegration._cfg(None), {"topic": "t", "format": "f"}, log=lambda *_: None)
        finally:
            llm.generate, planner.load_history = orig, orig_hist
        self.assertEqual(calls["write"], 1)
