"""v5.1 fixes from the full test of the Shaista Khan video: map stage bug, icons, double text, hook header,
year on the map, 16 pictures, smaller final file, card dates and the real place."""
from __future__ import annotations

import sys
from pathlib import Path

from studio import asset_library as al
from studio import effects, explainer, fx_graphics, map_stage, planner, render

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import configure  # noqa: E402

LINES = ["एक आम के बीज ने बदल दी किस्मत।", "साल 1663 में पुणे में शाहिस्ता खान का डेरा भारी पहरे में था।",
         "लकड़ी की दोहरी बाड़ थी।", "क्या कोई इसे भेद सकता था?", "मुख्य जासूस बहीरजी नायक अंदर गए।",
         "एक साधारण व्यापारी का वेश बनाकर वे अंदर घुस गए।", "उस रात सेना ने धावा बोल दिया।"]


def W(text, t0=0.0):
    return [{"text": x, "start": t0 + i * 0.3, "end": t0 + i * 0.3 + 0.25} for i, x in enumerate(text.split())]


def _scenes(lines, dur=4.0):
    return [{"audio": {"duration": dur, "words": W(t)}} for t in lines]


def test_full_screen_map_runs_and_carries_the_spoken_year(tmp_path, monkeypatch):
    seen = {}

    def fake_render(places, length, out, **kw):
        seen["look"], seen["places"] = kw.get("look"), places
        return {"screen": [(540, 900)], "pin_times": [0.6], "move_end": 1.2}

    monkeypatch.setattr(map_stage, "available", lambda: True)
    monkeypatch.setattr(map_stage, "render", fake_render)
    logs = []
    plan_doc = {"period": "1663", "people": ["Shaista Khan"], "scenes": [{"narration": t} for t in LINES]}
    cfg = {"effects": {"map_stage": True, "map_look": "auto"}}
    fx = effects.build(tmp_path, plan_doc, _scenes(LINES), None, {"width": 1080, "height": 1920, "fps": 30}, {},
                       cfg=cfg, hook_end=3.0, log=logs.append)
    assert not any("full-screen map skipped" in x for x in logs), logs  # v5.0 passed the function `plan`
    assert seen.get("look") in ("atlas", "parchment")
    maps = [g for g in fx["graphics"] if g["type"] == "map"]
    assert maps and maps[0]["places"][0].get("year") == "1663" and maps[0].get("stage")
    assert fx_graphics.place_label(maps[0]["places"][0]) == f"{maps[0]['places'][0]['name']} • 1663"


def test_icons_skip_people_and_strong_cards_and_wrong_meanings():
    found = [c["asset"] for c in al.detect("एक साधारण व्यापारी का वेश बनाकर वे अंदर घुस गए।")]
    assert "scales" not in found  # a trader is not a pair of scales
    assert "army" not in [c["asset"] for c in al.detect("उस रात सेना ने धावा बोल दिया।")]
    assert "scales" in [c["asset"] for c in al.detect("न्याय की बात हुई")]
    lines = ["सोचिए।", "फिर एक बड़ा रहस्य खुला।", "और जासूस अंदर पहुँचा।", "फिर यह हुआ।"]
    pdoc = {"scenes": [{"narration": t} for t in lines]}
    free = effects.plan(pdoc, _scenes(lines), None, cfg={"effects": {}}, hook_end=3.0)
    icon_scenes = {c["scene"] for c in free["items"] if c["type"] == "asset" and c["kind"] == al.ICON}
    assert icon_scenes  # the magnifier can show when nothing else wants the scene
    beats = {"beats": {str(s): [{"type": "callout", "text": "x"}] for s in range(1, len(lines) + 1)}}
    with_cards = effects.plan(pdoc, _scenes(lines), None, cfg={"effects": {}}, beat_plan=beats, hook_end=3.0)
    assert not [c for c in with_cards["items"] if c["type"] == "asset" and c["kind"] == al.ICON]
    people = {"scenes": [{"narration": t, "has_main_character": True} for t in lines]}
    on_people = effects.plan(people, _scenes(lines), None, cfg={"effects": {}}, hook_end=3.0)
    assert not [c for c in on_people["items"] if c["type"] == "asset" and c["kind"] == al.ICON]


def test_icon_that_would_cover_a_face_is_left_out(monkeypatch):
    from studio import layout
    monkeypatch.setattr(layout, "face_cover", lambda *a, **k: 0.5)
    it = {"type": "asset", "asset": "magnifier", "kind": al.ICON, "label": "जासूस", "scene": 2,
          "start": 4.0, "end": 6.4}
    logs = []
    lines = effects.graphic_events({"graphics": [it]}, _scenes(LINES[:3]), {"width": 1080, "height": 1920},
                                   log=logs.append)
    assert it.get("dropped") == "face" and not it["covers_face"] and not lines
    assert any("cover a face" in x for x in logs)


def test_keyword_popups_that_repeat_the_caption_are_off_by_default():
    plan = {"scenes": [{"narration": t} for t in ["सोचिए यह कैसे हुआ।", "फिर सबसे ऊंचे आम के पेड़ पर कपड़ा बांधा।",
                                                    "यही था संकेत।"]]}
    off = explainer.plan_beats({"explainer": {"ai_director": False}}, plan, None, use_ai=False, log=lambda *_: None)
    assert not [b for v in off["beats"].values() for b in v if b["type"] == "keyword"]
    on = explainer.plan_beats({"explainer": {"ai_director": False, "keyword_popups": True}}, plan, None,
                              use_ai=False, log=lambda *_: None)
    assert [b for v in on["beats"].values() for b in v if b["type"] == "keyword"]


def test_final_file_gets_a_bit_rate_ceiling(monkeypatch):
    monkeypatch.setattr(render, "nvenc_ok", lambda: False)
    final = render.encoder(True, 18, 16)
    assert final[final.index("-maxrate") + 1] == "16M" and final[final.index("-bufsize") + 1] == "32M"
    assert "-maxrate" not in render.encoder(False, 18, 16) and "-maxrate" not in render.encoder(True, 18, 0)
    monkeypatch.setattr(render, "nvenc_ok", lambda: True)
    assert "-maxrate" in render.encoder(True, 18, 16)


def test_sixteen_pictures_and_old_default_is_bumped_but_a_chosen_value_stays():
    text = (ROOT / "config.example.toml").read_text(encoding="utf-8")
    assert "\nscenes = 16" in text and "\nmax_mbps = 16" in text
    lines = ["[script]", "target_seconds = 55", "scenes = 12                # old comment", "", "[images]",
             "scenes = 12"]
    changed = configure.bump_defaults(lines)
    assert lines[2].startswith("scenes = 16") and "# old comment" in lines[2] and lines[5] == "scenes = 12"
    assert changed == ["[script] scenes = 16"]
    mine = ["[script]", "scenes = 14"]
    assert not configure.bump_defaults(mine) and mine[1] == "scenes = 14"


def test_card_dates_are_checked_and_weak_cards_and_real_place_are_locked():
    data = {"scenes": [{"narration": "साल 1663 में पुणे में।", "info_card": "1663 • 5 मार्च"},
                       {"narration": "फिर रात हुई।"}]}
    probs = planner.date_problems(data, "On the night of 5 April 1663 at Lal Mahal, Pune.")
    assert probs and "scene 1" in probs[0]
    assert not planner.date_problems({"scenes": [{"narration": "x", "info_card": "1663 • 5 अप्रैल"}]},
                                     "On the night of 5 April 1663 at Lal Mahal, Pune.")
    out = {"scenes": [{"narration": "a", "info_card": "1663 • 5 मार्च"}, {"narration": "b", "info_card": "पुणे"}]}
    res = {"cards": ["", "पुणे"], "settings": ["Lal Mahal, a brick mansion in Pune", "<script>http://x"]}
    planner._lock_cards_and_settings(out, res, ["1663 • 5 मार्च", "पुणे"], log=lambda *_: None)
    assert out["scenes"][0]["info_card"] == "" and out["scenes"][1]["info_card"] == "पुणे"
    assert out["scenes"][0]["setting"].startswith("Lal Mahal") and "setting" not in out["scenes"][1]
    from studio import pipeline
    cfg = {"channel": {"visual_style": "cinematic"}, "images": {"era_look": False}}
    prompt = pipeline._style_prompt(cfg, {"scenes": out["scenes"]}, {**out["scenes"][0], "image_prompt": "a spy"})
    assert "Location (checked): Lal Mahal, a brick mansion in Pune" in prompt
