"""v4.0: evidence checks (no invented specifics), one real photo, same face, QA override, YouTube connection."""
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio import youtube_ready as yr  # noqa: E402

# Research notes like the ones Gemini returns (English), about Krishnadevaraya's routine (Domingo Paes, c. 1520)
NOTES = """Key verified facts:
- Domingo Paes, a Portuguese traveller, visited Vijayanagara around 1520 and described Krishnadevaraya's day.
- According to Paes, before dawn the king drank about three-quarters of a pint of gingelly (sesame) oil and
  rubbed it over his body.
- He exercised with heavy earthenware weights and a sword until he had sweated out all the oil, then wrestled.
- He rode a horse around the plain until sunrise, then bathed and prayed.
- Krishnadevaraya wrote the Telugu poem Amuktamalyada.
- Portuguese arquebusiers helped him take the fortress of Raichur in 1520.
Disputed or legendary:
- Tenali Rama is known mostly from later folk tales; his place at the court is traditional.
"""

# The script of the video uploaded for review (v3.9 output), shortened to its factual lines
BAD = {"scenes": [
    {"narration": "कृष्णदेवराय रोज़ सुबह एक लाख की सेना संभालते थे।"},
    {"narration": "वहीं तेनाली राम जैसे दिग्गज कवि बुद्धि परखते।"},
    {"narration": "दोपहर दो करोड़ टका का शाही खजाना गिना जाता।"},
    {"narration": "रात नौ बजे वैदिक मंत्रों के साथ दिन थमता।"},
]}

GOOD = {"scenes": [
    {"narration": "पुर्तगाली यात्री डोमिंगो पेस के मुताबिक, राजा रोज़ सुबह तिल का तेल पीते थे।",
     "evidence": "before dawn the king drank about three-quarters of a pint of gingelly (sesame) oil"},
    {"narration": "फिर कुश्ती, तलवार और घुड़सवारी।", "evidence": ""},
    {"narration": "किस्सों वाले तेनाली राम भी इसी दरबार के बताए जाते हैं।"},
    {"narration": "1520 में रायचूर का किला जीता गया।",
     "evidence": "Portuguese arquebusiers helped him take the fortress of Raichur in 1520."},
]}


class Evidence(unittest.TestCase):
    def test_uploaded_video_script_is_caught(self):
        probs = yr.evidence_problems(BAD, NOTES) + yr.folklore_problems(BAD)
        text = " ".join(probs)
        self.assertIn("scene 1", text)  # रोज़ सुबह + एक लाख, no note
        self.assertIn("scene 3", text)  # दो करोड़ टका
        self.assertIn("scene 4", text)  # नौ बजे
        self.assertIn("never says who recorded it", text)  # a routine with no eyewitness named
        self.assertTrue(any(p.startswith("LEGEND: scene 2") for p in probs))
        self.assertTrue(all(not yr.is_soft(p) for p in probs))  # they cost a revision: accuracy first

    def test_sourced_script_passes(self):
        self.assertEqual(yr.evidence_problems(GOOD, NOTES), [])
        self.assertEqual(yr.folklore_problems(GOOD), [])
        self.assertTrue(yr.source_named(GOOD))

    def test_number_not_in_notes(self):
        p = {"scenes": [{"narration": "1530 में किला जीता गया।",
                         "evidence": "Portuguese arquebusiers helped him take the fortress of Raichur in 1520."}]}
        self.assertTrue(any("1530" in x for x in yr.evidence_problems(p, NOTES)))

    def test_devanagari_digits_and_nukta(self):
        self.assertIn("1520", yr._numbers("१५२० में"))
        self.assertIn("रोज सुबह", yr.specifics("वे रोज़ सुबह उठते"))

    def test_no_notes_no_evidence_check(self):
        self.assertEqual(yr.evidence_problems(BAD, ""), [])

    def test_plain_story_lines_need_no_evidence(self):
        p = {"scenes": [{"narration": "पर असली कमाल शाम ढलने पर शुरू होता।"}]}
        self.assertEqual(yr.evidence_problems(p, NOTES), [])

    def test_validate_uses_notes(self):
        from studio import planner
        probs = planner.validate({**BAD, "title": "t"}, 4, notes=NOTES)
        self.assertTrue(any(p.startswith("EVIDENCE:") for p in probs))

    def test_readiness_has_evidence_check_and_weights_sum_to_100(self):
        r = yr.readiness({**BAD, "_research": {"notes": NOTES}}, {}, {})
        self.assertEqual(sum(c["weight"] for c in r["checks"]), 100)
        ev = [c for c in r["checks"] if c["check"].startswith("Every number")][0]
        self.assertFalse(ev["ok"])

    def test_writer_and_checker_prompts(self):
        self.assertIn("evidence", yr.WRITER_RULES)
        self.assertIn("Gothic", yr.PERIOD_GUARD)
        self.assertIn("eyes", yr.IMAGE_CHECK)
        from studio import planner
        self.assertIn("daily habit", planner.FACT_SYS)
        self.assertIn("first-hand account", (ROOT / "studio" / "planner.py").read_text(encoding="utf-8"))


class PlanShape(unittest.TestCase):
    def test_one_archival_scene_at_most(self):
        from studio import planner
        raw = {"title": "t", "scenes": [
            {"narration": "a b c", "visual": "archival", "archival_query": "Vittala Temple Hampi"},
            {"narration": "d e f", "visual": "archival", "archival_query": "Hampi bazaar"},
            {"narration": "g h i", "visual": "archival"},
            {"narration": "j k l", "visual": "painting"}]}
        out = planner.normalize_plan(raw, 4)
        kinds = [s["visual"] for s in out["scenes"]]
        self.assertEqual(kinds.count("archival"), 1)
        self.assertEqual(kinds[0], "archival")
        self.assertIsInstance(out["title_en"], str)
        self.assertEqual(out["scenes"][1]["evidence"], "")


class RealPhoto(unittest.TestCase):
    def test_licences(self):
        from studio import archival
        for ok in ("Public domain", "CC0", "CC BY 4.0", "CC BY 2.0", "PD-old"):
            self.assertTrue(archival.license_ok(ok), ok)
        for bad in ("CC BY-SA 4.0", "CC BY-NC 2.0", "CC BY-ND 3.0", "GFDL", "", "All rights reserved"):
            self.assertFalse(archival.license_ok(bad), bad)

    def _results(self):
        return [
            {"title": "Hampi temple sharealike.jpg", "license": "CC BY-SA 4.0", "mime": "image/jpeg",
             "width": 3000, "height": 2000, "description": "Vittala Temple Hampi", "url": "u1", "author": "x",
             "page": "p1"},
            {"title": "Random beach.jpg", "license": "CC0", "mime": "image/jpeg", "width": 3000, "height": 2000,
             "description": "sea", "url": "u2", "author": "y", "page": "p2"},
            {"title": "Stone chariot, Vittala Temple, Hampi.jpg", "license": "CC BY 4.0", "mime": "image/jpeg",
             "width": 4000, "height": 3000, "description": "", "url": "u3", "author": "Jane Doe", "page": "p3"},
        ]

    def test_pick_skips_share_alike_and_unrelated(self):
        from studio import archival
        got = archival.pick(self._results(), "Vittala Temple stone chariot Hampi")
        self.assertEqual(got["url"], "u3")
        self.assertIsNone(archival.pick(self._results()[:2], "Vittala Temple stone chariot Hampi"))

    def test_compose_and_find_image(self):
        from PIL import Image
        from studio import archival
        buf = io.BytesIO()
        Image.new("RGB", (1600, 1000), (120, 90, 60)).save(buf, "JPEG")
        d = Path(tempfile.mkdtemp())
        try:
            fake = mock.Mock(content=buf.getvalue())
            fake.raise_for_status = lambda: None
            with mock.patch.object(archival, "search", return_value=self._results()), \
                    mock.patch.object(archival.requests, "get", return_value=fake):
                used = set()
                item = archival.find_image("Vittala Temple stone chariot Hampi", d / "s.png", 896, 1600, used,
                                           log=lambda *_: None)
            self.assertEqual(Image.open(d / "s.png").size, (896, 1600))
            self.assertIn("Jane Doe", item["credit"])
            self.assertIn("CC BY 4.0", item["credit"])
            self.assertIn(item["title"], used)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_network_failure_never_stops_a_video(self):
        from studio import archival
        with mock.patch.object(archival, "search", side_effect=OSError("offline")):
            self.assertIsNone(archival.find_image("x y", Path("/nonexistent/x.png"), 10, 10, log=lambda *_: None))

    def test_credit_in_description(self):
        from studio import pipeline
        cfg = {"channel": {"language": "Hindi"}}
        plan = {"title": "t", "hook": "h", "description": "d", "title_en": "English title",
                "description_en": "One line."}
        meta = pipeline.build_meta(cfg, plan, [], None, photo_credits=[
            {"credit": "Stone chariot by Jane Doe, CC BY 4.0, via Wikimedia Commons", "page": "https://commons.x/p3"}])
        self.assertIn("Real photo: Stone chariot by Jane Doe", meta["description"])
        self.assertIn("AI-generated", meta["description"])  # the rest is still disclosed
        self.assertEqual(meta["title_en"], "English title")


class SameFace(unittest.TestCase):
    def test_character_seed_is_stable(self):
        from studio import pipeline
        a = pipeline.character_seed({"character_sheet": "a king in his 40s, thick moustache"})
        self.assertEqual(a, pipeline.character_seed({"character_sheet": "a king in his 40s, thick moustache"}))
        self.assertIsNone(pipeline.character_seed({}))

    def test_first_try_uses_the_seed(self):
        from PIL import Image
        from studio import images
        seen = []

        def fake(cfg, prompt, w, h, seed, ref):
            seen.append(seed)
            b = io.BytesIO()
            Image.new("RGB", (w, h), (len(seen) * 40, 50, 50)).save(b, "PNG")
            return b.getvalue()

        d = Path(tempfile.mkdtemp())
        try:
            cfg = {"images": {"order": ["fake"], "width": 64, "height": 112, "vision_check": False}}
            with mock.patch.dict(images.PROVIDERS, {"fake": fake}):
                images.generate(cfg, "p", d / "a.png", seed=12345, log=lambda *_: None)
            self.assertEqual(seen[0], 12345)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_period_guard_in_every_prompt(self):
        from studio import pipeline
        text = pipeline._style_prompt({"channel": {"visual_style": "s"}}, {}, {"narration": "n", "image_prompt": "court"})
        self.assertIn("Gothic", text)


class Overlays(unittest.TestCase):
    def test_eyewitness_gets_a_source_tag(self):
        from studio import explainer
        beats = explainer.rule_beats({"narration": "पुर्तगाली यात्री डोमिंगो पेस ने लिखा कि राजा तेल पीते थे।"},
                                     3, 10, card_ok=False)
        self.assertEqual(beats[0]["type"], "source")
        self.assertEqual(beats[0]["text"], "डोमिंगो पेस")

    def test_question_has_a_panel_behind_it(self):
        from studio import explainer
        cv = explainer.Canvas(1080, 1920)
        explainer.render_beat(cv, {"type": "question", "text": "सबसे संपूर्ण सम्राट?"}, 1.0, 3.0,
                              zone="top", avoid=[], target_box=None)
        self.assertTrue(any("XPanel" in line for line in cv.lines))


class YouTubeConnection(unittest.TestCase):
    def setUp(self):
        from studio import youtube
        self.d = Path(tempfile.mkdtemp())
        self.patches = [mock.patch.object(youtube, "SETTINGS", self.d / "s.json"),
                        mock.patch.object(youtube, "CLIENT", self.d / "client_secret.json"),
                        mock.patch.object(youtube, "TOKEN", self.d / "token.json")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.d, ignore_errors=True)

    def test_settings_dashboard_overrides_config(self):
        from studio import youtube
        cfg = {"youtube": {"enabled": False, "category_id": "27"}}
        self.assertFalse(youtube.settings(cfg)["enabled"])
        youtube.save_settings({"enabled": True, "playlist_title": "इतिहास", "not_a_setting": 1})
        s = youtube.settings(cfg)
        self.assertTrue(s["enabled"])
        self.assertEqual(s["playlist_title"], "इतिहास")
        self.assertNotIn("not_a_setting", s)

    def test_client_secret_must_be_desktop_app(self):
        from studio import youtube
        with self.assertRaises(ValueError):
            youtube.save_client_secret(json.dumps({"web": {"client_id": "a", "client_secret": "b"}}).encode())
        with self.assertRaises(ValueError):
            youtube.save_client_secret(b"not json")
        youtube.save_client_secret(json.dumps({"installed": {"client_id": "a", "client_secret": "b"}}).encode())
        self.assertTrue(youtube.CLIENT.exists())

    def test_body_schedule_now_private_and_english(self):
        from studio import youtube
        meta = {"title": "राजा की सुबह", "description": "d", "tags": ["इतिहास", "#history"] + ["x" * 60] * 20,
                "language_code": "hi", "title_en": "The king's morning", "description_en": "One line."}
        b = youtube.build_body(meta, {}, publish_at="2026-12-13T19:30:00+05:30", mode="schedule")
        self.assertEqual(b["status"]["privacyStatus"], "private")
        self.assertEqual(b["status"]["publishAt"], "2026-12-13T19:30:00+05:30")
        self.assertTrue(b["status"]["containsSyntheticMedia"])
        self.assertFalse(b["status"]["selfDeclaredMadeForKids"])
        self.assertEqual(b["snippet"]["defaultAudioLanguage"], "hi")
        self.assertEqual(b["localizations"]["en"]["title"], "The king's morning")
        self.assertLessEqual(sum(len(t) + 2 for t in b["snippet"]["tags"]), 480)
        self.assertIn("history", b["snippet"]["tags"])
        now = youtube.build_body(meta, {}, mode="public_now")
        self.assertEqual(now["status"]["privacyStatus"], "public")
        self.assertNotIn("publishAt", now["status"])
        youtube.save_settings({"english_localization": False})
        self.assertNotIn("localizations", youtube.build_body(meta, {}, mode="private"))

    def test_status_without_token_never_raises(self):
        from studio import youtube
        st = youtube.status()
        self.assertFalse(st["connected"])

    def test_after_upload_without_manage_scope_asks_to_reconnect(self):
        from studio import youtube
        youtube.save_settings({"playlist_title": "Series"})
        with mock.patch.object(youtube, "granted_scopes", return_value={youtube.SCOPE_UPLOAD}):
            done = youtube.after_upload("vid", {"pinned_comment": "q?"}, {}, log=lambda *_: None)
        self.assertEqual(done["pending"], ["reconnect"])

    def test_after_upload_comment_failure_is_kept_for_later(self):
        from studio import youtube
        youtube.save_settings({"playlist_title": "Series"})
        with mock.patch.object(youtube, "granted_scopes", return_value=set(youtube.SCOPES)), \
                mock.patch.object(youtube, "ensure_playlist", return_value="PL1"), \
                mock.patch.object(youtube, "add_to_playlist") as add, \
                mock.patch.object(youtube, "post_comment", side_effect=RuntimeError("private video")):
            done = youtube.after_upload("vid", {"pinned_comment": "q?"}, {}, log=lambda *_: None)
        add.assert_called_once_with("PL1", "vid")
        self.assertEqual(done["playlist_id"], "PL1")
        self.assertEqual(done["pending"], ["comment"])


class ApproveAndUpload(unittest.TestCase):
    def setUp(self):
        from studio import pipeline, youtube
        self.d = Path(tempfile.mkdtemp())
        self.patches = [mock.patch.object(pipeline, "OUTPUT", self.d),
                        mock.patch.object(youtube, "SETTINGS", self.d / "s.json"),
                        mock.patch.object(pipeline.planner, "record", lambda *a, **k: None)]
        for p in self.patches:
            p.start()
        self.vid = "20261212_160000_test"
        (self.d / self.vid).mkdir()
        (self.d / self.vid / "final_video.mp4").write_bytes(b"x")
        self.meta = {"id": self.vid, "title": "t", "description": "d", "status": "failed_qa",
                     "pinned_comment": "q?",
                     "qa": {"passed": False, "checks": [{"check": "duration", "ok": False, "blocking": True,
                                                          "detail": "23s"}]}}
        pipeline.save_meta(self.d / self.vid, self.meta)

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.d, ignore_errors=True)

    def test_failed_qa_needs_confirmation_then_approves(self):
        from studio import pipeline
        with self.assertRaises(RuntimeError):
            pipeline.approve({"youtube": {}}, self.vid)
        pipeline.approve({"youtube": {}}, self.vid, override_qa=True)
        _, meta = pipeline.load_meta(self.vid)
        self.assertEqual(meta["status"], "approved")
        self.assertIn("duration", meta["qa_override"]["problems"][0])

    def test_upload_with_connected_channel(self):
        from studio import pipeline, youtube
        youtube.save_settings({"enabled": True, "publish_mode": "public_now"})
        with mock.patch.object(youtube, "upload", return_value="abc123") as up, \
                mock.patch.object(youtube, "after_upload",
                                  return_value={"playlist_id": "PL1", "comment_id": None, "pending": ["comment"]}):
            yt = pipeline.approve({"youtube": {}, "schedule": {}}, self.vid, override_qa=True)
        self.assertEqual(yt, "abc123")
        self.assertEqual(up.call_args.kwargs["mode"], "public_now")
        self.assertIsNone(up.call_args.kwargs["publish_at"])
        _, meta = pipeline.load_meta(self.vid)
        self.assertEqual(meta["youtube_id"], "abc123")
        self.assertEqual(meta["upload_pending"], ["comment"])
        with self.assertRaises(RuntimeError):  # never uploads the same video twice
            pipeline.upload_video({"youtube": {}}, self.vid)


if __name__ == "__main__":
    unittest.main()
