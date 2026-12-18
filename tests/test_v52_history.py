"""v5.2 History: calm pace, simple story, rigid 3D cut-out, famous faces, history sounds, careful masks,
new cards/maps/dial/icons, and the YouTube connection kept across new zips."""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from studio import (asset_library as al, audio, effects, explainer, famous_faces, motion, shot_director,
                    simple_story, user_data)


def _words(text, length):
    toks = text.split()
    step = length / max(1, len(toks))
    return [{"word": w, "start": round(i * step, 3), "end": round((i + 1) * step, 3)} for i, w in enumerate(toks)]


class UserFolder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = mock.patch.dict(os.environ, {"LSS_USER_DATA": self.tmp})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_root_and_folder_honour_the_override(self):
        self.assertEqual(user_data.root(), Path(self.tmp))
        f = user_data.folder("faces")
        self.assertTrue(f.is_dir())
        self.assertEqual(f.parent, Path(self.tmp))

    def test_keep_copies_once_and_never_overwrites(self):
        old, new = Path(self.tmp) / "a.txt", Path(self.tmp) / "k" / "a.txt"
        old.write_text("one")
        self.assertEqual(user_data.keep(old, new), new)
        old.write_text("two")
        user_data.keep(old, new)
        self.assertEqual(new.read_text(), "one")


class CalmPace(unittest.TestCase):
    def test_calm_is_the_default_and_pictures_hold(self):
        self.assertEqual(shot_director.pace(None), "calm")
        self.assertEqual(shot_director.shot_count(4.0), 1)
        self.assertGreaterEqual(shot_director.min_shot_for({}), shot_director.CALM_MIN_SHOT)
        self.assertEqual(shot_director.min_shot_for({"shots": {"pace": "fast"}}), 1.1)

    def test_calm_shots_are_never_shorter_than_the_floor(self):
        text = "एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह"
        intel = {"subject": {"label": "king", "box": [0.3, 0.1, 0.7, 0.5]}, "faces": [[0.42, 0.12, 0.58, 0.24]],
                 "focus": []}
        shots = shot_director.plan_shots(9.5, _words(text, 9.5), intel, "zoom_in")
        self.assertLessEqual(len(shots), 3)
        self.assertTrue(all(s["dur"] >= shot_director.CALM_MIN_SHOT - 0.01 for s in shots))

    def test_masked_scenes_get_gentle_reframes_in_calm(self):
        text = "एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह"
        shots = shot_director.masked_punches(6.0, _words(text, 6.0), None)
        self.assertLessEqual(len(shots), 2)
        self.assertTrue(all(s.get("punch", 1.0) <= 1.15 for s in shots))
        self.assertTrue(all(s["dur"] >= shot_director.CALM_MIN_SHOT - 0.01 for s in shots))


class SimpleStory(unittest.TestCase):
    def test_debate_hedges_and_sources_are_flagged(self):
        plan = {"scenes": [{"narration": "कहा जाता है कि राजा ने किला बनवाया।"},
                           {"narration": "माना जाता है कि वह सच है या लोककथा?"},
                           {"narration": "इतिहासकार अपनी किताब में लिखते हैं कि युद्ध हुआ।"}]}
        joined = " ".join(simple_story.problems(plan))
        self.assertIn("argue", joined)
        self.assertIn("hedges", joined)
        self.assertIn("historians", joined)

    def test_a_plain_story_passes(self):
        plan = {"scenes": [{"narration": "1236 में रज़िया दिल्ली की सुल्तान बनी।"},
                           {"narration": "दरबार के अमीर नाराज़ थे।"}]}
        self.assertEqual(simple_story.problems(plan), [])
        self.assertTrue(simple_story.enabled({}))


class FamousFaces(unittest.TestCase):
    def test_names_and_honorifics_are_found(self):
        self.assertEqual(famous_faces.find("छत्रपति शिवाजी महाराज"), "shivaji")
        self.assertEqual(famous_faces.find("रज़िया सुल्तान"), "razia")
        self.assertIn(("shivaji", "छत्रपति शिवाजी महाराज"), famous_faces.spoken("तब छत्रपति शिवाजी महाराज आए"))
        self.assertIsNone(famous_faces.find("एक सैनिक"))

    def test_apply_writes_the_known_look_into_the_prompt(self):
        plan = {"scenes": [{"narration": "शिवाजी महाराज किले पर खड़े थे", "image_prompt": "a king on a fort"}]}
        out = famous_faces.apply(plan, log=lambda *_: 0)
        self.assertIn("Shivaji", json.dumps(out, ensure_ascii=False))


class HistorySounds(unittest.TestCase):
    def test_kit_has_rain_variants_and_no_meme_sounds(self):
        rains = [k for k in audio.HISTORY_SYNTH if k.startswith("rain_")]
        self.assertGreaterEqual(len(rains), 5)
        kit = audio.history_kit({"audio": {"sound_kit": "history"}})
        self.assertNotIn("buzz", kit)
        self.assertEqual(kit["pop"], kit["pin_thud"])

    def test_rain_follows_the_words(self):
        self.assertEqual(audio.rain_variant("rain", "छप्पर पर बारिश"), "rain_roof")
        self.assertEqual(audio.rain_variant("storm", "मूसलाधार बारिश"), "rain_heavy")
        self.assertIn(audio.rain_variant("rain", "", seed=7), audio.RAIN["rain"])

    def test_planner_notes_map_to_synth_sounds(self):
        self.assertEqual(audio.synth_for("horses galloping"), "horse_gallop")
        self.assertEqual(audio.synth_for("temple diya lamp", "ambience"), "fire_small")
        self.assertIsNone(audio.synth_for("horses", "ambience"))


class CarefulMasks(unittest.TestCase):
    def _flame_picture(self):
        img = np.full((640, 360, 3), 30, np.uint8)
        yy, xx = np.mgrid[0:640, 0:360]
        flame = ((xx - 270) ** 2 / 18 ** 2 + (yy - 470) ** 2 / 40 ** 2) <= 1
        core = ((xx - 270) ** 2 / 8 ** 2 + (yy - 480) ** 2 / 18 ** 2) <= 1
        img[flame] = (40, 140, 255)
        img[core] = (150, 230, 255)
        img[80:200, 100:220] = (40, 120, 230)  # a warm face-coloured area
        return img

    def test_fire_stays_out_of_faces_and_outside_boxes(self):
        img = self._flame_picture()
        faces = [[100 / 360, 80 / 640, 220 / 360, 200 / 640]]
        m = motion.fire_mask(img, boxes=[[0.65, 0.65, 0.85, 0.85]], faces=faces)
        self.assertEqual(float(m[80:200, 100:220].max()), 0.0)
        self.assertEqual(float(m[:, :180].max()), 0.0)

    def test_no_eyes_on_a_blank_face(self):
        img = np.full((640, 360, 3), 128, np.uint8)
        self.assertEqual(motion.find_eyes(img, [[0.3, 0.1, 0.7, 0.4]]), [])


class Cards(unittest.TestCase):
    def _beats(self, line, index=3):
        return explainer.rule_beats({"narration": line}, index, 8, card_ok=False)

    def test_chapter_battle_and_intro_rules(self):
        types = {b["type"] for b in self._beats("तीन साल बाद सब बदल गया")}
        self.assertIn("chapter", types)
        battle = [b for b in self._beats("मराठों और मुगलों के बीच युद्ध हुआ") if b["type"] == "versus"]
        self.assertTrue(battle and battle[0].get("style") == "battle")
        intro = [b for b in self._beats("छत्रपति शिवाजी महाराज ने फैसला किया") if b["type"] == "intro"]
        self.assertTrue(intro and intro[0].get("person") == "shivaji")

    def test_a_person_gets_one_name_plate(self):
        lines = ["सन 1659 की बात है", "छत्रपति शिवाजी महाराज ने फैसला किया", "फिर शिवाजी महाराज आगे बढ़े",
                 "शिवाजी महाराज ने किला जीता"]
        plan = {"scenes": [{"narration": l, "info_card": ""} for l in lines]}
        data = explainer.plan_beats({"explainer": {"max_beats": 8}}, plan, None, use_ai=False, log=lambda *_: 0)
        intros = [b for v in data["beats"].values() for b in v if b["type"] == "intro"]
        self.assertLessEqual(len(intros), 1)

    def test_cards_never_use_letter_spacing(self):
        # letter spacing (\\fsp) breaks the shaping of Hindi letters into dotted circles
        import inspect
        from studio import fx_graphics
        for mod in (explainer, fx_graphics, effects, al):
            self.assertNotIn("\\fsp", inspect.getsource(mod), mod.__name__)

    def test_daypart_skips_figurative_day_and_night(self):
        self.assertIsNotNone(effects.detect_daypart("उस रात किले में सन्नाटा था"))
        self.assertIsNone(effects.detect_daypart("उसने दिन-रात मेहनत की"))

    def test_fort_and_lamp_icons(self):
        self.assertEqual(len(al.ASSETS), 22)
        names = [d["asset"] if isinstance(d, dict) else d for d in al.detect("शिवाजी ने किले पर रात में दीया जलाया")]
        self.assertIn("fort", names)
        self.assertIn("diya", names)


class YouTubeKept(unittest.TestCase):
    def setUp(self):
        from studio import youtube
        self.yt = youtube
        self.tmp = Path(tempfile.mkdtemp())
        self.app = self.tmp / "app"
        (self.app / "data").mkdir(parents=True)
        self.patches = [mock.patch.dict(os.environ, {"LSS_USER_DATA": str(self.tmp / "user")}),
                        mock.patch.object(youtube, "ROOT", self.app),
                        mock.patch.object(youtube, "TOKEN", self.app / "data" / "youtube_token.json"),
                        mock.patch.object(youtube, "SETTINGS", self.app / "data" / "youtube_settings.json"),
                        mock.patch.object(youtube, "CLIENT", self.app / "client_secret.json")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_a_new_download_gets_the_connection_back(self):
        yt = self.yt
        yt.TOKEN.write_text('{"refresh_token": "x"}')
        yt._keep(yt.TOKEN)
        kept = self.tmp / "user" / "youtube" / "data__youtube_token.json"
        self.assertTrue(kept.is_file())
        yt.TOKEN.unlink()  # a fresh zip
        yt._sync(yt.TOKEN)
        self.assertEqual(yt.TOKEN.read_text(), '{"refresh_token": "x"}')

    def test_restore_never_overwrites_and_disconnect_forgets(self):
        yt = self.yt
        yt.TOKEN.write_text("old")
        yt._keep(yt.TOKEN)
        yt.TOKEN.write_text("new")
        self.assertFalse(yt._restore(yt.TOKEN))
        self.assertEqual(yt.TOKEN.read_text(), "new")
        yt._forget(yt.TOKEN)
        yt.TOKEN.unlink()
        yt._sync(yt.TOKEN)
        self.assertFalse(yt.TOKEN.exists())

    def test_settings_and_client_secret_are_kept(self):
        yt = self.yt
        yt.save_settings({"enabled": True})
        self.assertTrue((self.tmp / "user" / "youtube" / "data__youtube_settings.json").is_file())
        yt.save_client_secret(json.dumps({"installed": {"client_id": "a", "client_secret": "b"}}).encode())
        self.assertTrue((self.tmp / "user" / "youtube" / "client_secret.json").is_file())
        yt.CLIENT.unlink()
        yt.SETTINGS.unlink()
        self.assertEqual(sorted(yt.restore_all()), ["client_secret.json", "data/youtube_settings.json"])
        self.assertTrue(yt.CLIENT.exists() and yt.SETTINGS.exists())


class BootstrapKeepsYouTube(unittest.TestCase):
    def test_start_up_restores_from_the_user_folder(self):
        import studio_bootstrap as sb
        tmp = Path(tempfile.mkdtemp())
        try:
            app, user = tmp / "app", tmp / "user"
            (user / "youtube").mkdir(parents=True)
            (user / "youtube" / "data__youtube_token.json").write_text("tok")
            (app / "data").mkdir(parents=True)
            (app / "client_secret.json").write_text("cs")
            with mock.patch.dict(os.environ, {"LSS_USER_DATA": str(user)}), \
                    mock.patch.object(sb, "ROOT", app), mock.patch.object(sb, "legacy_projects", lambda: []), \
                    mock.patch.object(sb, "message", lambda *_: None):
                sb.restore_youtube()
            self.assertEqual((app / "data" / "youtube_token.json").read_text(), "tok")
            self.assertEqual((user / "youtube" / "client_secret.json").read_text(), "cs")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class ConfigUpgrade(unittest.TestCase):
    def test_old_fast_default_moves_to_calm_once(self):
        import configure
        old = ['[shots]', 'pace = "fast"                 # v5.0: a new framing about every 2 s',
               'max_hold = 3.2               # v5.0: the quality report warns when one framing stays longer']
        lines = list(old)
        configure.bump_defaults(lines)
        self.assertTrue(lines[1].startswith('pace = "calm"') and "v5.2" in lines[1])
        self.assertTrue(lines[2].startswith("max_hold = 6.5"))
        lines[1] = lines[1].replace('"calm"', '"fast"')  # chosen by hand after the upgrade
        configure.bump_defaults(lines)
        self.assertTrue(lines[1].startswith('pace = "fast"'))


if __name__ == "__main__":
    unittest.main()
