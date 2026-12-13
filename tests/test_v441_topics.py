"""v4.4.1: the one-click run must always find a new topic, or explain clearly why not."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from studio import llm, planner, topic_bank


def cfg(niche="Untold stories from Indian history"):
    return {"channel": {"niche": niche, "formats": ["mystery reveal", "myth-buster", "versus"]},
            "trends": {"enabled": False}, "llm": {"order": ["gemini"]}}


class TopicPicking(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "topics.txt").write_text("# comment\nतानाजी मालुसरे और सिंहगड की रात\n", encoding="utf-8")
        self.hist = root / "history.json"
        self.used = [{"id": "a", "topic": "तानाजी मालुसरे और सिंहगड की रात", "format": "versus"}]
        self.hist.write_text(json.dumps(self.used, ensure_ascii=False), encoding="utf-8")
        self.patches = [mock.patch.object(planner, "ROOT", root), mock.patch.object(planner, "HISTORY", self.hist)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_bare_list_of_ideas_is_read(self):
        answer = llm.fix_shape([{"topic": "रानी अब्बक्का की कहानी", "angle": "a"}, {"topic": "दूसरा", "angle": "b"}])
        self.assertEqual(planner._ideas(answer)[0]["topic"], "रानी अब्बक्का की कहानी")

    def test_other_shapes(self):
        self.assertEqual(planner._ideas({"topics": ["क", "ख"]})[1]["topic"], "ख")
        self.assertEqual(planner._ideas({"topic": "एक", "keywords": ["x", "y", "z"]})[0]["topic"], "एक")
        self.assertEqual(planner._ideas({"ideas": [{"title": "शीर्षक"}]})[0]["topic"], "शीर्षक")
        self.assertEqual(planner._ideas({"note": "nothing"}), [])

    def test_hindi_words_stay_whole(self):
        self.assertEqual(planner._norm("तानाजी मालुसरे!"), "तानाजी मालुसरे")
        self.assertTrue(planner._similar("तानाजी मालुसरे और सिंहगड की रात", "तानाजी मालुसरे और सिंहगड की एक रात"))
        self.assertFalse(planner._similar("तानाजी मालुसरे और सिंहगड", "रानी दुर्गावती और गोंडवाना"))

    def test_used_up_file_then_ai_idea(self):
        with mock.patch.object(llm, "generate", return_value=({"ideas": [{"topic": "नया विषय: हम्पी"}]}, [], "gemini")):
            t = planner.pick_topic(cfg(), log=lambda *a: None)
        self.assertEqual(t["topic"], "नया विषय: हम्पी")

    def test_repeats_then_second_try(self):
        answers = iter([({"ideas": [{"topic": "तानाजी मालुसरे और सिंहगड की रात"}]}, [], "lite"),
                        ({"ideas": [{"topic": "रानी अब्बक्का और पुर्तगाली"}]}, [], "flash")])
        with mock.patch.object(llm, "generate", side_effect=lambda *a, **k: next(answers)) as gen:
            t = planner.pick_topic(cfg(), log=lambda *a: None)
        self.assertEqual(t["topic"], "रानी अब्बक्का और पुर्तगाली")
        self.assertEqual(gen.call_args_list[1].kwargs["role"], "write")
        self.assertIn("तानाजी", gen.call_args_list[1].args[2])  # the rejected idea is listed to avoid

    def test_ai_down_uses_reserve(self):
        with mock.patch.object(llm, "generate", side_effect=llm.LLMError("busy")):
            t = planner.pick_topic(cfg(), log=lambda *a: None)
        self.assertEqual(t["source"], "reserve")
        self.assertIn(t["topic"], topic_bank.HISTORY)

    def test_no_reserve_explains(self):
        with mock.patch.object(llm, "generate", side_effect=llm.LLMError("busy")):
            with self.assertRaises(planner.NoTopic) as e:
                planner.pick_topic(cfg("What India is searching today"), log=lambda *a: None)
        self.assertIn("all 1 topics in topics.txt are used", str(e.exception))
        self.assertIn("Nothing was prepared", str(e.exception))

    def test_stock(self):
        s = planner.topic_stock(cfg())
        self.assertEqual((s["file_total"], s["file_left"]), (1, 0))
        self.assertEqual(s["reserve_left"], len(topic_bank.HISTORY))

    def test_reserve_has_no_duplicates(self):
        bank = topic_bank.HISTORY
        for i, a in enumerate(bank):
            for b in bank[i + 1:]:
                self.assertFalse(planner._similar(a, b), (a, b))


if __name__ == "__main__":
    unittest.main()
