"""Provenance, timing, no invented claims, FFmpeg regression tests."""
import json
import tempfile
import unittest
from pathlib import Path
from studio import visual_director as vd, render, quality


def story(verified=True):
    data = {"scenes": [
        {"info_card": "", "narration":"opening"},
        {"info_card": "1857 ई. • झाँसी", "narration":"history"},
        {"info_card": "", "narration":"bridge"},
        {"info_card": "1858 ई. • ग्वालियर", "narration":"history"},
        {"info_card": "", "narration":"bridge"},
        {"info_card": "10,000+ छात्र • 2,000+ शिक्षक", "narration":"statistics"},
        {"info_card": "", "narration":"end"}],
        "_fact_check": {"verdicts": [{"status": "supported", "claim": "sample"}]},
        "_research": {"grounded": True, "sources": [{"url": "https://example.edu/sample"}]}}
    if not verified:
        data["_fact_check"]["skipped"] = True
    return data


class VisualDirector36(unittest.TestCase):
    def test_source_gate_and_unknown_claims(self):
        self.assertEqual(vd.propose(story(False))["aids"], [])
        s = story(); s["_fact_check"]["verdicts"] = [{"status":"uncertain"}]
        self.assertEqual(vd.propose(s)["aids"], [])
        s = story(); s["_research"]["grounded"] = False
        self.assertEqual(vd.propose(s)["aids"], [])

    def test_use_existing_verified_dates_and_numbers(self):
        d=vd.propose(story())
        self.assertEqual(d["timeline_years"],["1857","1858"])
        self.assertEqual([x["scene"] for x in d["aids"]],[2,4,6])
        self.assertEqual([x["kind"] for x in d["aids"]],["timeline","timeline","comparison"])
        self.assertEqual(vd._comparison_parts("10,000+ छात्र • 2,000+ शिक्षक"),
                         [("10,000+", "छात्र"), ("2,000+", "शिक्षक")])

    def test_reject_injection_and_stale_facts(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t); plan=story(); d=vd.propose(plan)
            d["aids"][0]["text"]="{\\p1}FAKE!"
            vd.save(p,d)
            a=vd.get_or_create(p,plan)
            self.assertFalse(a["aids"][0]["enabled"])
            self.assertNotIn("{", a["aids"][0]["text"])

    def test_manual_route_is_not_geographic_inference(self):
        d=vd.propose(story())
        d["aids"]=[{"scene":2,"kind":"route","text":"क्रम","stops":["झाँसी","कालपी","ग्वालियर"],"enabled":True}]
        a=vd.validate(d,7)
        self.assertEqual(len(a["aids"][0]["stops"]),3)
        d["aids"][0]["stops"]=["अकेला"]
        with self.assertRaises(ValueError):vd.validate(d,7)

    def test_render_events_and_captions_not_duplicated(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            from PIL import Image
            shots=[]
            for i,scene in enumerate(story()["scenes"],1):
                p=folder/f"scene_{i:02d}.png"
                Image.new("RGB",(216,384),(65,95,105)).save(p)
                shots.append({"kind":"image","src":p,"audio":{"duration":3.0,
                    "words":[{"text":"भारत", "start":0.2,"end":0.8}]},"card":scene["info_card"]})
            d=vd.propose(story())
            rc={"width":216,"height":384,"fps":12,"caption_font":"Lohit Devanagari",
                "caption_size":22,"hook_seconds":2.0}
            ass=folder/"caption.ass"
            words=[{"text":"भारत","start":0.2,"end":0.8}]
            render.write_ass(words,"इतिहास",ass,rc,21.0,cards=[{"scene":2,"text":"1857 ई. • झाँसी","start":3.2,"end":5.0}],
                             scenes=shots,visual_plan=d)
            txt=ass.read_text(encoding="utf-8")
            self.assertIn("Style: VYear",txt)
            self.assertIn("Style: VNumber",txt)
            self.assertIn("झाँसी",txt)
            self.assertIn("ग्वालियर",txt)
            self.assertIn("10,000+",txt)
            self.assertIn("छात्र",txt)
            self.assertEqual(txt.count("1857 ई. • झाँसी"),0,"Original card must not overlap Visual Director")
            self.assertIn("भारत",txt)

if __name__=='__main__':unittest.main()
