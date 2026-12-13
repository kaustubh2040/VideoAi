"""v3.7: shorter scripts, hook rules, strict grounded fact-check, trends, music fallback, config tool."""
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio import planner, trends  # noqa: E402


class WritingRules(unittest.TestCase):
    def test_word_budget_40s(self):
        cfg = {"quality": {"target_seconds": 40}, "channel": {"language": "Hindi"}}
        self.assertEqual(planner.word_budget(cfg), "85-100")

    def test_generic_hook_statue_and_length_flagged(self):
        plan = {"title": "t", "hook": "क्या आप जानते हैं कि", "_word_cap": 10, "scenes": [
            {"narration": "क्या आप जानते हैं " * 4, "image_prompt": "close-up of an admiral on a ship deck at dawn"},
            {"narration": "एक दो तीन", "has_main_character": True,
             "image_prompt": "stone statue of the admiral with marigold garland"}]}
        issues = " | ".join(planner.validate(plan, 2))
        self.assertIn("generic opening", issues)
        self.assertIn("statue", issues)
        self.assertIn("words", issues)

    def test_temple_statue_without_hero_is_allowed(self):
        plan = {"title": "t", "hook": "1600 साल से जंग नहीं", "scenes": [
            {"narration": "1600 साल से इस स्तंभ पर जंग नहीं लगी", "image_prompt": "temple statue carvings in Konark at sunrise, wide"}] * 2}
        self.assertFalse([i for i in planner.validate(plan, 2) if "statue" in i])

    def test_ungrounded_fact_check_is_not_verified(self):
        from studio import llm
        orig = llm.generate
        llm.generate = lambda *a, **k: ({"verdicts": [{"claim": "x", "status": "supported"}]}, [], "groq:x")
        try:
            fc = planner.fact_check({"channel": {"language": "Hindi"}, "llm": {}, "quality": {"wikipedia_fallback": False}},
                                    {"scenes": [{"narration": "a", "info_card": "1667 • असम"}], "hook_overlay": "h"},
                                    log=lambda *_: None)
        finally:
            llm.generate = orig
        self.assertTrue(fc["skipped"])

    def test_trends_off_returns_date_only(self):
        block = trends.prompt_block({"trends": {"enabled": False}}, log=lambda *_: None)
        self.assertIn("Today's date", block)
        self.assertNotIn("Trending searches", block)


class ConfigTool(unittest.TestCase):
    def test_add_missing_then_preset(self):
        d = Path(tempfile.mkdtemp())
        try:
            shutil.copy(ROOT / "configure.py", d / "configure.py")
            shutil.copy(ROOT / "config.example.toml", d / "config.toml")
            text = (d / "config.toml").read_text(encoding="utf-8").replace("[trends]", "[trends_old]")
            (d / "config.toml").write_text(text, encoding="utf-8")
            subprocess.run([sys.executable, "configure.py", "--add-missing"], cwd=d, check=True, capture_output=True)
            subprocess.run([sys.executable, "configure.py", "--preset", "rahasya"], cwd=d, check=True, capture_output=True)
            cfg = tomllib.loads((d / "config.toml").read_text(encoding="utf-8"))
            self.assertTrue(cfg["trends"]["enabled"])
            self.assertIn("mysteries", cfg["channel"]["niche"])
            self.assertEqual(len(cfg["channel"]["formats"]), 7)
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
