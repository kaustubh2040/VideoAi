"""Offline stand-ins so you can test rendering with no keys: set order = ["mock"]."""
import json
import random

from PIL import Image, ImageDraw


def llm(system, user, want_json):
    if "fact-checker" in system.lower():
        return {"verdicts": [{"claim": "mock claim", "status": "supported", "framed_as_legend_in_narration": False}]}
    if "critic" in system.lower():
        return {"score": 8.5, "hook": 9, "clarity": 8, "accuracy_risk": "low", "originality": 8,
                "retention": 8, "value": 8, "ad_safety": "full", "problems": [], "fixes": []}
    if "topic" in system.lower() and "ideas" in user.lower():
        return {"ideas": [{"topic": "The Iron Pillar of Delhi that never rusts", "angle": "science mystery"}]}
    if not want_json:
        return "Research notes (mock): verified facts would appear here."
    scenes = []
    lines = ["A pillar has stood in Delhi for sixteen hundred years.", "It has faced rain, heat and invaders.",
             "Yet it has barely rusted.", "Scientists studied it for decades.",
             "The secret was phosphorus in the iron.", "It formed a thin protective skin called misawite.",
             "Ancient smiths did this without modern chemistry.", "So who were these forgotten metallurgists?"]
    for i, n in enumerate(lines):
        scenes.append({"narration": n, "visual": "ai", "image_prompt": f"scene {i + 1}: {n}",
                       "stock_query": "", "motion": random.choice(["zoom_in", "zoom_out", "pan_left", "pan_up"]),
                       "has_main_character": i in (2, 3), "delivery": ["curious", "tense", "dramatic", "reveal"][i % 4],
                       "ambience": "wind" if i < 4 else "", "sfx": "sword" if i == 2 else "",
                       "fx": [["dust"], ["fire", "embers"], ["fog"], ["smoke"], [], ["rain"], ["flicker"], ["water"]][i],
                       "info_card": "402 CE • Delhi" if i == 1 else "",
                       "evidence": "The Iron Pillar of Delhi dates to about 402 CE" if i == 1 else ""})
    return {"title": "This 1600-year-old pillar refuses to rust", "hook": lines[0],
            "title_options": ["This 1600-year-old pillar refuses to rust", "Why Delhi's iron pillar never rusts",
                              "The forgotten smiths behind a rust-proof pillar"],
            "takeaway": lines[6], "title_en": "This 1600-year-old pillar refuses to rust",
            "description_en": "How ancient Indian smiths made iron that does not rust.", "retention": {"open_loop_scene": 3, "rehook_scene": 5, "loop_ending": False},
            "description": "How did ancient Indian smiths make iron that does not rust?",
            "tags": ["history", "india", "science"], "hashtags": ["#history", "#shorts"],
            "character_sheet": "a weathered blacksmith in his 50s", "music_mood": "mystery",
            "hook_overlay": "1600 years, zero rust?", "pinned_comment": "What other ancient tech amazes you?", "scenes": scenes, "claims_to_verify": [], "sources": []}


def image(prompt, out, w, h):
    rnd = random.Random(prompt)
    c1 = tuple(rnd.randint(20, 200) for _ in range(3))
    c2 = tuple(rnd.randint(20, 200) for _ in range(3))
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(c1, c2)))
    for _ in range(40):
        x, y, r = rnd.randint(0, w), rnd.randint(0, h), rnd.randint(10, 120)
        d.ellipse([x - r, y - r, x + r, y + r], outline=(255, 255, 255), width=3)
    d.text((40, 40), prompt[:60], fill=(255, 255, 255))
    im.save(out, "PNG")
