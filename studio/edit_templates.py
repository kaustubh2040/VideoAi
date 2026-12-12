"""v4.1 Edit templates: a different editing "look and feel" for each kind of story.

YouTube's policy on inauthentic (mass-produced, repetitive) content is about videos that feel
made from one template. So every video gets:

  * a template chosen from the topic and mood (battle, royal court, mystery, journey ...),
  * never the same template as the last two videos when another one fits,
  * and inside the template, its own random mix of transitions, colour grade, caption colour
    and atmosphere, seeded by the video id (rebuilding the same video gives the same edit).

The template only changes how the video is edited. It never adds a word, fact or claim.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from pathlib import Path

# transition weights use the names in transitions.STYLES
TEMPLATES: dict[str, dict] = {
    "epic_battle": {
        "label": "Epic battle",
        "keywords": ("युद्ध", "लड़ाई", "सेना", "हमला", "तोप", "तलवार", "विजय", "हार", "घेराबंदी", "सैनिक", "किला",
                     "battle", "war", "siege", "army", "attack", "fort", "sword", "cannon"),
        "moods": ("epic", "tense", "dramatic", "energetic"),
        "transitions": {"whip_left": 18, "whip_right": 18, "zoom_through": 16, "flash": 10, "cut": 26,
                        "push_up": 7, "dip_black": 5},
        "grade": "eq=contrast=1.08:saturation=1.06:gamma=0.98,colorbalance=rs=0.03:bs=-0.03:rh=0.04:bh=-0.04",
        "vignette": 0.35, "grain": 6,
        "highlight": ("&H0000A5FF", "&H0030C8FF", "&H003C8CFF"),
        "atmosphere": ("embers", "dust"),
        "sfx_db": -13,
    },
    "royal_court": {
        "label": "Royal court",
        "keywords": ("राजा", "रानी", "सम्राट", "सुल्तान", "बादशाह", "दरबार", "महल", "ताज", "खज़ाना", "खजाना",
                     "राजसी", "शाही", "king", "queen", "emperor", "court", "palace", "crown", "treasure"),
        "moods": ("inspiring", "calm", "epic"),
        "transitions": {"smooth_left": 18, "dissolve": 18, "light_leak": 18, "push_up": 14, "cut": 20,
                        "zoom_through": 12},
        "grade": "eq=contrast=1.04:saturation=1.10:gamma=1.01,colorbalance=rm=0.04:gm=0.02:bm=-0.05",
        "vignette": 0.25, "grain": 3,
        "highlight": ("&H0030C8FF", "&H0047D4FF", "&H0000D7FF"),
        "atmosphere": ("sunrays", "motes"),
        "sfx_db": -16,
    },
    "mystery_night": {
        "label": "Mystery",
        "keywords": ("रहस्य", "रहस्यमय", "गायब", "अनसुलझा", "भूत", "शाप", "रात", "अंधेरा", "गुप्त", "खज़ाना",
                     "mystery", "secret", "vanished", "curse", "unsolved", "night", "hidden"),
        "moods": ("mystery", "tense"),
        "transitions": {"dip_black": 22, "blur_dissolve": 22, "dissolve": 18, "cut": 22, "flash": 6,
                        "zoom_through": 10},
        "grade": "eq=contrast=1.06:saturation=0.86:gamma=0.97,colorbalance=rs=-0.04:bs=0.05:rh=-0.02:bh=0.03",
        "vignette": 0.55, "grain": 8,
        "highlight": ("&H00FFE08A", "&H00F0F0F0", "&H00FFC864"),
        "atmosphere": ("fog", "motes"),
        "sfx_db": -16,
    },
    "journey_explorer": {
        "label": "Journey",
        "keywords": ("यात्रा", "यात्री", "सफ़र", "सफर", "समुद्र", "जहाज़", "जहाज", "रास्ता", "पहुँचा", "पहुंचा",
                     "व्यापार", "कारवां", "travel", "journey", "voyage", "ship", "route", "trade", "explorer"),
        "moods": ("inspiring", "epic", "calm"),
        "transitions": {"push_left": 20, "smooth_left": 18, "zoom_through": 14, "whip_left": 12, "cut": 22,
                        "light_leak": 8, "dissolve": 6},
        "grade": "eq=contrast=1.05:saturation=1.12:gamma=1.0,colorbalance=rm=0.02:bm=0.02",
        "vignette": 0.2, "grain": 3,
        "highlight": ("&H0000E5FF", "&H0030C8FF", "&H0066FFCC"),
        "atmosphere": ("dust", "sunrays"),
        "sfx_db": -15,
        "prefer_maps": True,
    },
    "tragedy_emotional": {
        "label": "Emotional",
        "keywords": ("मृत्यु", "मौत", "बलिदान", "शहीद", "आंसू", "दुख", "अकाल", "विदा", "अंत", "वीरगति",
                     "death", "sacrifice", "tragedy", "famine", "grief", "last"),
        "moods": ("emotional", "somber"),
        "transitions": {"dissolve": 30, "dip_black": 22, "blur_dissolve": 20, "cut": 20, "light_leak": 8},
        "grade": "eq=contrast=1.03:saturation=0.82:gamma=1.02,colorbalance=rm=0.03:gm=0.01:bm=-0.03",
        "vignette": 0.45, "grain": 7,
        "highlight": ("&H0080C8FF", "&H00B4DCFF", "&H0060B0FF"),
        "atmosphere": ("motes", "fog"),
        "sfx_db": -18,
    },
    "intrigue_politics": {
        "label": "Intrigue",
        "keywords": ("साज़िश", "साजिश", "धोखा", "विश्वासघात", "बगावत", "विद्रोह", "षड्यंत्र", "जासूस", "कैद",
                     "conspiracy", "betrayal", "rebellion", "spy", "prison", "plot"),
        "moods": ("tense", "mystery", "dramatic"),
        "transitions": {"cut": 34, "zoom_through": 18, "whip_right": 14, "dip_black": 16, "flash": 8,
                        "blur_dissolve": 10},
        "grade": "eq=contrast=1.10:saturation=0.92:gamma=0.97,colorbalance=rs=-0.02:bs=0.04:rh=0.03",
        "vignette": 0.45, "grain": 6,
        "highlight": ("&H003C3CFF", "&H0030C8FF", "&H00FFFFFF"),
        "atmosphere": ("smoke", "motes"),
        "sfx_db": -15,
    },
    "folk_legend": {
        "label": "Folk tale",
        "keywords": ("कहानी", "लोककथा", "किस्सा", "कहा जाता", "मान्यता", "चतुर", "बुद्धि", "तेनाली", "बीरबल",
                     "legend", "folk", "tale", "wit", "story"),
        "moods": ("calm", "inspiring", "curious"),
        "transitions": {"light_leak": 22, "smooth_left": 20, "dissolve": 20, "zoom_through": 12, "cut": 18,
                        "push_up": 8},
        "grade": "eq=contrast=1.02:saturation=1.08:gamma=1.03,colorbalance=rm=0.05:gm=0.02:bm=-0.06",
        "vignette": 0.4, "grain": 5,
        "highlight": ("&H0047D4FF", "&H0000D7FF", "&H0099FFFF"),
        "atmosphere": ("motes", "sunrays"),
        "sfx_db": -17,
    },
    "builders_discovery": {
        "label": "Builders and discoveries",
        "keywords": ("मंदिर", "निर्माण", "बनवाया", "वास्तु", "खोज", "आविष्कार", "विज्ञान", "गणित", "वेधशाला",
                     "temple", "built", "architecture", "discovery", "invention", "science", "observatory"),
        "moods": ("inspiring", "curious", "calm"),
        "transitions": {"zoom_through": 22, "push_up": 18, "cut": 26, "smooth_left": 16, "flash": 8,
                        "light_leak": 10},
        "grade": "eq=contrast=1.05:saturation=1.05:gamma=1.01",
        "vignette": 0.2, "grain": 2,
        "highlight": ("&H0000E5FF", "&H0066FFCC", "&H0030C8FF"),
        "atmosphere": ("sunrays", "motes"),
        "sfx_db": -16,
    },
}

FILENAME = "edit_template.json"


def _text(plan: dict, topic: dict | None = None) -> str:
    parts = [str((topic or {}).get("topic", "")), str(plan.get("title", "")), str(plan.get("hook_overlay", ""))]
    parts += [str(s.get("narration", "")) for s in plan.get("scenes", [])]
    return " ".join(parts).lower()


def score(plan: dict, topic: dict | None = None) -> dict[str, float]:
    text = _text(plan, topic)
    mood = str(plan.get("music_mood", "")).lower()
    deliveries = [str(s.get("delivery", "")).lower() for s in plan.get("scenes", [])]
    out = {}
    for name, t in TEMPLATES.items():
        s = sum(text.count(k.lower()) for k in t["keywords"]) * 1.0
        s += 3.0 if mood in t["moods"] else 0.0
        s += 0.4 * sum(d in t["moods"] for d in deliveries)
        out[name] = s
    return out


def recent_templates(output_dir: Path, exclude: str = "", n: int = 2) -> list[str]:
    """Templates of the newest finished videos, newest first (reads their meta.json)."""
    found = []
    try:
        folders = sorted((p for p in Path(output_dir).iterdir() if p.is_dir() and p.name != exclude),
                         key=lambda p: p.name, reverse=True)
    except OSError:
        return []
    for f in folders:
        try:
            meta = json.loads((f / "meta.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        t = (meta.get("edit_template") or {}).get("name")
        if t:
            found.append(t)
        if len(found) >= n:
            break
    return found


def choose(plan: dict, vid: str, *, topic: dict | None = None, recent: list[str] | None = None,
           forced: str = "") -> dict:
    """Pick the template and this video's own variation of it. Deterministic per video id."""
    rng = random.Random(int(hashlib.sha1(str(vid).encode()).hexdigest()[:12], 16))
    if forced in TEMPLATES:
        name = forced
    else:
        scores = score(plan, topic)
        ranked = sorted(scores, key=lambda k: (-scores[k], k))
        best = scores[ranked[0]]
        # any template within 35% of the best fits the story; prefer one not used recently
        fitting = [k for k in ranked if scores[k] >= best * 0.65 and scores[k] > 0] or ranked[:3]
        recent = list(recent or [])
        fresh = [k for k in fitting if k not in recent]
        if not fresh:
            # never the same style twice in a row: widen to the next fitting styles
            fresh = [k for k in ranked if scores[k] > 0 and k not in recent][:2] or \
                    [k for k in ranked if k not in recent[-1:]][:2]
        pool = fresh or fitting
        name = pool[0] if len(pool) == 1 else rng.choice(pool[:3])
    t = TEMPLATES[name]
    weights = dict(t["transitions"])
    # per-video variation: each weight moves by up to +-35 %, so two battle videos still differ
    weights = {k: max(1.0, v * rng.uniform(0.65, 1.35)) for k, v in weights.items()}
    return {"name": name, "label": t["label"], "seed": rng.randrange(1, 10 ** 6),
            "transitions": weights,
            "grade": t["grade"], "vignette": round(t["vignette"] * rng.uniform(0.8, 1.2), 2),
            "grain": t["grain"], "highlight": rng.choice(t["highlight"]),
            "atmosphere": list(t["atmosphere"]), "sfx_db": t["sfx_db"],
            "prefer_maps": bool(t.get("prefer_maps"))}


def get_or_create(folder: Path, plan: dict, *, topic: dict | None = None, output_dir: Path | None = None,
                  forced: str = "") -> dict:
    p = Path(folder) / FILENAME
    if p.is_file() and not forced:
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if data.get("name") in TEMPLATES:
                return data
        except (OSError, ValueError):
            pass
    recent = recent_templates(output_dir or Path(folder).parent, exclude=Path(folder).name)
    data = choose(plan, Path(folder).name, topic=topic, recent=recent, forced=forced)
    try:
        p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    return data


def grade_filter(template: dict | None) -> str:
    """Colour grade + vignette + fine film grain for the final pass ('' = none)."""
    if not template:
        return ""
    parts = []
    g = str(template.get("grade", "")).strip()
    if g and re.fullmatch(r"[a-z0-9=:,._\-]+", g):
        parts.append(g)
    v = float(template.get("vignette", 0) or 0)
    if v > 0:
        parts.append(f"vignette=angle={min(0.9, 0.25 + v):.2f}")
    n = int(template.get("grain", 0) or 0)
    if n > 0:
        parts.append(f"noise=alls={min(12, n)}:allf=t")
    return ",".join(parts)
