"""v4.1 Effects director: decides which animated effects a video gets, where and when.

It reads each scene's narration (what is said), image prompt and planner `fx` list (what the
picture shows) and the word timings, then places effects exactly on the spoken word:

  graphics  (fx_graphics.py, drawn as vectors)
     map / route   a place from the gazetteer is named ("दिल्ली से चीन भेजा")
     clock         a clock time is said ("रात नौ बजे", "आधी रात")
     timelapse     a span of hours is said ("बारह घंटे")
     timeline      a year is said ("1345 में")
  weather / atmosphere  (particles.py, transparent overlay for the whole scene)
     rain, storm, lightning, snow, embers, dust, fog, smoke, sunrays, motes

Rules:
  * at least `min_effects` (default 3) and at most a few graphics and weather scenes per video
  * at most one graphic at a time, never during the hook title, never over another explainer card
  * a label shown on screen is always words copied from the narration
  * weather needs the narration or the picture to show it; figurative speech ("बिजली बनकर",
    "आग बबूला") does not count
  * if the story has too few triggers, a quiet atmosphere fitting the picture fills the gap
  * every effect brings its own generated sound (rain bed, thunder, ticking, pin pop ...)

The plan is cached in effects_plan.json next to the video; overlay clips in effects/.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from . import asset_library, explainer, fx_graphics, gazetteer, map_stage, particles

PARCHMENT_LOOKS = {"folk_legend", "mystery_night", "tragedy_emotional"}

FILENAME = "effects_plan.json"
GRAPHICS = ("map", "route", "clock", "timelapse", "timeline", "skydial")
WEATHER = particles.EFFECTS

NUM_WORDS = {"एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5, "छह": 6, "छः": 6, "छ": 6, "सात": 7,
             "आठ": 8, "नौ": 9, "दस": 10, "ग्यारह": 11, "बारह": 12, "चौबीस": 24, "अठारह": 18, "सोलह": 16,
             "बीस": 20, "पंद्रह": 15, "चौदह": 14, "तेरह": 13, "सत्रह": 17, "छत्तीस": 36, "अड़तालीस": 48,
             "बहत्तर": 72}
DAY_PARTS = {"सुबह": "am", "सवेरे": "am", "तड़के": "am", "भोर": "am", "दोपहर": "pm", "शाम": "pm", "रात": "pm",
             "रात्रि": "pm"}
_DEV = str.maketrans("०१२३४५६७८९", "0123456789")

# (effect, words in the narration, words in the English image prompt / planner fx)
WEATHER_RULES = [
    ("storm", r"तूफ़ान|तूफान|झंझावात|आंधी-तूफ़ान|आंधी-तूफान", r"\bstorm|thunderstorm|tempest"),
    ("lightning", r"बिजली\s*(?:गिरी|गिर|कड़क|कड़की|कड़कड़ा|चमक|चमकी|कौंध)|आसमानी बिजली|वज्रपात|गड़गड़ाहट",
     r"lightning|thunderbolt"),
    ("rain", r"बारिश|वर्षा|बरसात|मूसलाधार|बूंदाबांदी|बूँदें|मानसून|बरस(?:ा|ने|ते|ती)", r"\brain|rainy|downpour|monsoon|raining"),
    ("snow", r"बर्फ़बारी|बर्फबारी|हिमपात|बर्फ़|बर्फ", r"\bsnow|blizzard|snowfall"),
    ("dust", r"आंधी|आँधी|रेतीला|रेगिस्तानी|धूल|गर्द|रेत", r"sandstorm|dust storm|dusty|desert wind|dust cloud"),
    ("embers", r"आग\b|आग में|आग की|आग से|लपट|लपटें|धधक|जलती|जलता|जला दिया|जल उठ|जलाकर|मशालें|मशाल|चिता",
     r"\bfire\b|flames|burning|embers|blaze|torches|bonfire|pyre"),
    ("smoke", r"धुआँ|धुंआ|धुएं|धुएँ|बारूद|तोपें|तोप", r"\bsmoke|cannon fire|gunpowder"),
    ("fog", r"कोहरा|कोहरे|धुंध|कुहासा|कुहरा", r"\bfog|\bmist|misty|foggy|haze"),
    ("sunrays", r"सूर्योदय|सूरज की (?:पहली )?किरण|धूप|उगता सूरज|भोर की", r"sunrise|sunbeam|god rays|sun rays|dawn light|rays of light"),
]
FIGURATIVE = re.compile(r"(बिजली\s*(?:बनकर|की तरह|सी)|तूफ़ान\s*(?:खड़ा|मचा|ला दिया|की तरह)|तूफान\s*(?:खड़ा|मचा|की तरह)|"
                        r"आग\s*बबूला|दिल में आग|आग लगा दी .*?(?:मन|दिल)|पेट की आग|धूल चटा|धूल में मिला)")
MOVE = re.compile(r"(से\s.*?(?:तक|की ओर|की तरफ़|की तरफ)|भेजा|भेजे|रवाना|निकल(?:ा|े|ी)|पहुँच|पहुंच|यात्रा|सफ़र|सफर|"
                  r"कूच|चढ़ाई|लौट)")
# v4.3 edit moves (not counted as effects): a quick push-in on a turn of the story, a flashback grade
PUNCH_RE = re.compile(r"(?:^|\s)(लेकिन|मगर|अचानक|तभी|फिर भी|हैरानी|सिर्फ़|सिर्फ|पहली बार|आख़िरकार|आखिरकार)(?=\s|,|$)")
FLASHBACK_RE = re.compile(r"(सदियों पहले|बरसों पहले|सालों पहले|बहुत पहले|बचपन|याद (?:आया|आई|आए|किया|करते)|पुराने दिन)")
SETTLE = 0.4  # a graphic waits until the transition into its scene has finished

YEAR_RE = re.compile(r"(?<!\d)(1[0-9]{3}|[5-9][0-9]{2}|20[0-2][0-9])(?!\d)")

# atmosphere that fits a picture (used only to reach the minimum when the story has few triggers)
ATMOS_FIT = {
    "embers": r"torch|fire|flame|forge|lamp|candle|night battle|burning",
    "dust": r"battle|cavalry|army|desert|march|horses|camels|caravan|road|dust",
    "fog": r"night|mist|forest|river|dawn|ruin|cave|mountain|lonely",
    "smoke": r"cannon|war|ruin|aftermath|camp",
    "sunrays": r"sunlight|morning|window|temple|palace|court|sky|golden light|dawn",
    "motes": r".",
}


def _norm(s: str) -> str:
    return gazetteer.norm(str(s).translate(_DEV))


def _words(scene: dict) -> list[dict]:
    return list((scene.get("audio") or {}).get("words") or [])


def _word_time(words: list[dict], token: str, fallback: float) -> float:
    key = _norm(token)
    if not key:
        return fallback
    for w in words:
        wt = _norm(w.get("text", ""))
        if wt and (wt == key or wt.startswith(key) or key.startswith(wt) and len(wt) >= 3):
            return float(w.get("start", fallback))
    return fallback


def detect_clock(text: str) -> dict | None:
    t = str(text).translate(_DEV)
    toks = t.split()
    for i, tok in enumerate(toks):
        clean = re.sub(r"[,।.!?]", "", tok)
        if clean == "रात" and i > 0 and re.sub(r"[,।.!?]", "", toks[i - 1]) == "आधी":
            return {"hour": 12, "minute": 0, "label": "आधी रात", "anchor": "आधी"}
        if clean != "बजे":
            continue
        j = i - 1
        if j < 0:
            continue
        num = re.sub(r"[,।.!?]", "", toks[j])
        hour = int(num) if num.isdigit() else NUM_WORDS.get(num)
        if not hour or hour > 12:
            continue
        minute = 0
        k = j - 1
        if k >= 0:
            mod = re.sub(r"[,।.!?]", "", toks[k])
            if mod in ("साढ़े", "साढे"):
                minute, k = 30, k - 1
            elif mod == "सवा":
                minute, k = 15, k - 1
            elif mod == "पौने":
                hour, minute, k = (hour - 1) or 12, 45, k - 1
        start = k + 1
        if k >= 0 and re.sub(r"[,।.!?]", "", toks[k]) in DAY_PARTS:
            start = k
        label = " ".join(re.sub(r"[,।.!?]", "", x) for x in toks[start:i + 1])
        return {"hour": hour, "minute": minute, "label": label, "anchor": toks[start]}
    return None


# v5.2: a time of day said without a clock ("भोर होते ही", "आधी रात") -> the sun or the moon on the sky dial
DAYPARTS = [(r"आधी रात|मध्यरात्रि|मध्य रात्रि", 0), (r"भोर|सूर्योदय|पौ फटते|पौ फटी|तड़के", 6), (r"सुबह|सवेरे", 8),
            (r"दोपहर", 13), (r"सूर्यास्त|शाम ढल|सांझ|साँझ|गोधूलि", 18), (r"शाम", 17), (r"रात के अंधेरे|अंधेरी रात|रात", 21)]
BATTLE_WORDS = re.compile(r"युद्ध|लड़ाई|जंग|हमला|हमले|आक्रमण|घेराबंदी|घेर लिया|चढ़ाई|मोर्चा|संग्राम|भिड़ंत|"
                          r"\bbattle\b|\bsiege\b|\battack")


SKY_ERAS = {"ancient", "sultanate", "vijayanagara", "maratha", "mughal", "rajput"}  # before wall clocks


def detect_daypart(text: str) -> dict | None:
    t = FIGURATIVE.sub(" ", str(text))
    for rx, hour in DAYPARTS:
        m = re.search(rf"(?:^|[\s,])((?:{rx})\S*(?:\s+(?:होते|ढलते|हुई|हुए|होने)\S*)?)", t)
        if m:
            phrase = m.group(1).strip(",।.!?")
            if hour == 21 and re.search(r"रातों|रात-दिन|रात दिन|दिन-रात|दिन रात", t):
                continue  # "दिन-रात मेहनत" is not a time of day
            return {"hour": hour, "minute": 0, "label": phrase, "anchor": phrase.split()[0]}
    return None


def detect_hours(text: str) -> dict | None:
    t = str(text).translate(_DEV)
    m = re.search(r"(\d{1,2}|" + "|".join(NUM_WORDS) + r")\s+(घंटे|घंटों|घंटा|घण्टे|पहर)", t)
    if not m:
        return None
    raw = m.group(1)
    n = int(raw) if raw.isdigit() else NUM_WORDS.get(raw, 0)
    hours = n * 3 if m.group(2) == "पहर" else n
    if not 1 <= hours <= 72:
        return None
    return {"hours": hours, "label": f"{raw} {m.group(2)}", "anchor": raw}


def detect_weather(narration: str, prompt: str, fx: list | None) -> list[tuple[str, float, str]]:
    """[(effect, score, anchor word)] best first. Narration counts double; prompt/fx confirm."""
    narr = FIGURATIVE.sub(" ", str(narration))
    pic = (str(prompt) + " " + " ".join(map(str, fx or []))).lower()
    found = []
    for effect, hi_re, en_re in WEATHER_RULES:
        m = re.search(hi_re, narr)
        said = bool(m)
        shown = bool(re.search(en_re, pic))
        if said or shown:
            score = (2.0 if said else 0.0) + (1.5 if shown else 0.0)
            found.append((effect, score, m.group(0).split()[0] if m else ""))
    names = {f[0] for f in found}
    if "storm" in names and not ({"rain", "lightning"} & names) and "dust" in names:
        found = [f for f in found if f[0] != "storm"]  # "आंधी-तूफ़ान" in a desert = dust storm
    if "rain" in names and "lightning" in names:
        found.append(("storm", 4.0, next(f[2] for f in found if f[0] in ("lightning", "rain"))))
    return sorted(found, key=lambda f: -f[1])


def _scene_text(ps: dict) -> str:
    return str(ps.get("narration", ""))


def plan(plan_doc: dict, scenes: list[dict], template: dict | None, *, cfg: dict | None = None,
         beat_plan: dict | None = None, hook_end: float = 3.0, avoid_scenes=()) -> dict:
    """Pure decision step (no rendering). Returns {'items': [...], 'min_ok': bool}."""
    ec = (cfg or {}).get("effects", {})
    min_effects = int(ec.get("min_effects", 3))
    max_graphics = int(ec.get("max_graphics", 3))
    calm = str((cfg or {}).get("shots", {}).get("pace", "calm")).lower() == "calm"
    if calm:  # v5.2: pictures hold longer, so the calmer frames carry one more map/clock/timeline
        max_graphics += int(ec.get("calm_extra_graphics", 1))
    max_weather = int(ec.get("max_weather", 4))
    pscenes = plan_doc.get("scenes", [])
    offsets, t = [], 0.0
    for s in scenes:
        offsets.append(t)
        t += float(s["audio"]["duration"])
    total = t
    big_beats = {"date", "stat", "place", "quote", "versus", "callout", "keyword", "question", "intro", "chapter"}
    beats = (beat_plan or {}).get("beats", {})
    cands = []
    all_years = []
    for i, ps in enumerate(pscenes[:len(scenes)]):
        all_years += [int(y) for y in YEAR_RE.findall(_scene_text(ps).translate(_DEV))]
    for i, ps in enumerate(pscenes[:len(scenes)]):
        text = _scene_text(ps)
        words = _words(scenes[i])
        s0, dur = offsets[i], float(scenes[i]["audio"]["duration"])
        last = i == len(scenes) - 1
        places = gazetteer.find(text)
        if places and not last:
            route = len(places) >= 2 and bool(MOVE.search(text))
            anchor = places[0]["name"]
            year_here = YEAR_RE.findall(text.translate(_DEV))
            if year_here and not route:  # v5.1: "पुणे • 1663", so the year is not lost to the map
                places = [{**places[0], "year": year_here[0]}] + places[1:]
            battle = (not route) and bool(BATTLE_WORDS.search(text)) and ec.get("battle_maps", True)
            cands.append({"type": "route" if route else "map", "scene": i + 1,
                          "score": (3.2 if route else 2.6) + (0.3 if battle else 0.0),
                          "places": places[:2] if route else places[:1], "anchor": anchor,
                          "at": s0 + _word_time(words, anchor, 0.25), **({"battle": True} if battle else {})})
        ck = detect_clock(text)
        if ck and not last:
            cands.append({"type": "clock", "scene": i + 1, "score": 3.0, **ck,
                          "at": s0 + _word_time(words, ck["anchor"], 0.25)})
        if not ck and not last and ec.get("sky_dial", True):
            dp = detect_daypart(text)
            if dp:
                cands.append({"type": "skydial", "scene": i + 1, "score": 2.3, **dp,
                              "at": s0 + _word_time(words, dp["anchor"], 0.25)})
        hr = detect_hours(text)
        if hr and not last:
            cands.append({"type": "timelapse", "scene": i + 1, "score": 2.7, **hr,
                          "at": s0 + _word_time(words, hr["anchor"], 0.25)})
        ys = YEAR_RE.findall(text.translate(_DEV))
        if ys and not last:
            y = int(ys[0])
            cands.append({"type": "timeline", "scene": i + 1, "score": 2.2, "year": y, "label": ys[0],
                          "others": all_years, "anchor": ys[0], "at": s0 + _word_time(words, ys[0], 0.25)})
        if not last or dur > 3.2:
            for ac in asset_library.detect(text, ps.get("image_prompt", "")):
                at = s0 + _word_time(words, ac["anchor"], 0.3)
                cands.append({**ac, "type": "asset", "scene": i + 1, "at": at})
        for effect, sc, anchor in detect_weather(text, ps.get("image_prompt", ""), ps.get("fx")):
            cands.append({"type": effect, "scene": i + 1, "score": sc, "anchor": anchor,
                          "at": s0 + (_word_time(words, anchor, 0.3) if anchor else 0.3)})
    prefer_maps = bool((template or {}).get("prefer_maps"))
    for c in cands:
        if prefer_maps and c["type"] in ("map", "route"):
            c["score"] += 0.8
    max_assets = int(ec.get("max_assets", 5)) + (int(ec.get("calm_extra_assets", 2)) if calm else 0)
    strong = {"date", "stat", "quote", "source", "callout", "versus", "place", "intro", "chapter"}
    strong_beat_scenes = {int(k) for k, v in beats.items() if any(b.get("type") in strong for b in v)}
    face_scenes = {i + 1 for i, ps in enumerate(pscenes[:len(scenes)]) if ps.get("has_main_character")} \
        if ec.get("icons_avoid_people", True) else set()
    chosen, used_graphic_scenes, weather_scenes = [], set(), set()
    busy: list[tuple[float, float]] = []
    fx_busy: list[tuple[float, float]] = []  # particle overlays and screen effects of assets
    seen_kinds: dict[str, int] = {}
    used_assets: set[str] = set()
    for c in sorted(cands, key=lambda c: (-c["score"], c["scene"])):
        i = c["scene"] - 1
        s0, s1 = offsets[i], offsets[i] + float(scenes[i]["audio"]["duration"])
        settle = s0 + (SETTLE if i else 0.1)
        if c["type"] == "asset":
            if c["asset"] in used_assets or len(used_assets) >= max_assets:
                continue
            secs = float(asset_library.ASSETS[c["asset"]]["secs"])
            if c["kind"] == asset_library.ICON:
                if c["scene"] in used_graphic_scenes or c["scene"] in avoid_scenes:
                    continue
                if c["scene"] in strong_beat_scenes or c["scene"] in face_scenes:
                    continue  # v5.1: the date/name card keeps its scene, and icons never sit on a person
                a = max(c["at"] - 0.1, settle, hook_end + 0.15)
                b = min(a + secs, s1 + 0.6 if c["scene"] < len(scenes) else s1 - 0.06, total - 0.3)
                if b - a < 1.6 or any(not (b <= x0 or a >= x1) for x0, x1 in busy):
                    continue
                busy.append((a, b))
                used_graphic_scenes.add(c["scene"])
            else:
                a = max(c["at"] - 0.05, 0.3)
                b = min(a + secs, total - 0.2)
                if b - a < 0.8 or any(not (b <= x0 - 0.5 or a >= x1 + 0.5) for x0, x1 in fx_busy):
                    continue
                fx_busy.append((a, b))
            used_assets.add(c["asset"])
            chosen.append({**c, "start": round(a, 3), "end": round(b, 3)})
            continue
        if c["type"] in GRAPHICS:
            if len(used_graphic_scenes) >= max_graphics or c["scene"] in used_graphic_scenes \
                    or c["scene"] in avoid_scenes:
                continue
            group = {"timelapse": "clock", "route": "map", "skydial": "clock"}.get(c["type"], c["type"])  # one clock face per video
            if group == "map":  # a second map must show somewhere new, not the same pin again
                names = {p["name"] for p in c["places"]}
                if any(names <= {p["name"] for p in ch.get("places", [])} for ch in chosen
                       if ch["type"] in ("map", "route")):
                    continue
            if seen_kinds.get(group, 0) >= (2 if group == "map" else 1):
                continue
            want = {"map": 3.0, "route": 3.6, "clock": 2.7, "timelapse": 2.9, "timeline": 2.7, "skydial": 2.9}[c["type"]]
            if c["type"] == "map" and c.get("battle"):
                want = 3.4
            a = max(c["at"] - 0.1, settle, hook_end + 0.15)
            limit = s1 - 0.06
            nxt_has_beat = any(b.get("type") in big_beats for b in beats.get(str(c["scene"] + 1), []))
            if c["scene"] < len(scenes) and not nxt_has_beat:
                limit = s1 + 0.9  # a card may stay a moment into the next shot
            b = min(a + want, limit, total - 0.3)
            if b - a < 1.8:
                continue
            if any(not (b <= x0 or a >= x1) for x0, x1 in busy):
                continue
            busy.append((a, b))
            used_graphic_scenes.add(c["scene"])
            seen_kinds[group] = seen_kinds.get(group, 0) + 1
            chosen.append({**c, "start": round(a, 3), "end": round(b, 3)})
        else:
            if c["scene"] in weather_scenes or len(weather_scenes) >= max_weather:
                continue
            if c["score"] < 1.5:
                continue
            weather_scenes.add(c["scene"])
            chosen.append({**c, "start": round(s0, 3), "end": round(s1, 3)})
    # reach the minimum with a quiet atmosphere that fits the picture
    if len(chosen) < min_effects and pscenes:
        atmos = list((template or {}).get("atmosphere") or ["motes"])
        order = [0] + sorted(range(1, len(scenes)), key=lambda k: -float(scenes[k]["audio"]["duration"]))
        for i in order:
            if len(chosen) >= min_effects:
                break
            if (i + 1) in weather_scenes or i >= len(pscenes):
                continue
            prompt = str(pscenes[i].get("image_prompt", "")).lower()
            pick = next((a for a in atmos if re.search(ATMOS_FIT.get(a, "."), prompt)), None) or "motes"
            s0, s1 = offsets[i], offsets[i] + float(scenes[i]["audio"]["duration"])
            weather_scenes.add(i + 1)
            chosen.append({"type": pick, "scene": i + 1, "score": 0.5, "anchor": "", "at": s0,
                           "start": round(s0, 3), "end": round(s1, 3), "filler": True})
    if ec.get("old_era_sky_dial", True):  # v5.2: no wall clocks before ~1800: the sky tells the time instead
        try:
            from . import era_look
            key = era_look.era_key(plan_doc)
            inky = key in era_look.OLD_ERAS
            old = key in SKY_ERAS or (not key and bool(all_years) and max(all_years) < 1800)
        except Exception:
            old = inky = False
        for c in chosen:
            if old and c["type"] in ("clock", "timelapse"):
                c["dial"] = "sky"
            if inky and c["type"] in ("map", "route"):
                c["map_style"] = "ink"
    chosen.sort(key=lambda c: c["start"])
    return {"items": chosen, "moves": edit_moves(pscenes, scenes, offsets, total, chosen, cfg),
            "min_ok": len(chosen) >= min_effects, "total": round(total, 3)}


def edit_moves(pscenes: list[dict], scenes: list[dict], offsets: list[float], total: float, chosen: list[dict],
               cfg: dict | None = None) -> list[dict]:
    """v4.3: quick push-ins on the words where the story turns, and one flashback grade.

    They make the picture react to the story the way a human editor cuts on a word. At most
    `max_punches` (4) push-ins, at least 4 s apart, never inside a cannon shake."""
    ec = (cfg or {}).get("effects", {})
    if not ec.get("edit_moves", True):
        return []
    max_p = int(ec.get("max_punches", 4))
    if str((cfg or {}).get("shots", {}).get("pace", "calm")).lower() == "calm":
        max_p = min(max_p, int(ec.get("calm_punches", 2)))  # v5.2: fewer quick push-ins on a calm edit
    blocked = [(float(c["start"]) - 0.6, float(c["end"]) + 0.3) for c in chosen if c.get("asset") == "cannon"]
    moves, last = [], -9.0
    for i, ps in enumerate(pscenes[:len(scenes)]):
        text = _scene_text(ps)
        words = _words(scenes[i])
        s0 = offsets[i]
        dur = float(scenes[i]["audio"]["duration"])
        m = PUNCH_RE.search(text)
        cnt = asset_library.parse_count(text)
        anchor = m.group(1) if m else (cnt["anchor"] if cnt else "")
        if anchor and sum(mv["type"] == "punch" for mv in moves) < max_p:
            at = s0 + _word_time(words, anchor.split()[0], -1)
            if at >= s0 + 0.35 and at - last >= 4.0 and at < total - 0.8 \
                    and not any(x0 <= at <= x1 for x0, x1 in blocked):
                moves.append({"type": "punch", "scene": i + 1, "start": round(at, 3), "end": round(at + 0.7, 3),
                              "anchor": anchor})
                last = at
        fb = FLASHBACK_RE.search(text)
        if fb and not any(mv["type"] == "flashback" for mv in moves) and i:
            a = s0 + 0.05
            moves.append({"type": "flashback", "scene": i + 1, "start": round(a, 3),
                          "end": round(min(s0 + dur, a + 3.6), 3), "anchor": fb.group(1)})
    return moves


def build(folder: Path, plan_doc: dict, scenes: list[dict], template: dict | None, rc: dict, synth: dict, *,
          cfg: dict | None = None, beat_plan: dict | None = None, hook_end: float = 3.0, avoid_scenes=(),
          log=print) -> dict:
    """Decide + render: ASS events, overlay clips, sound cues. Never raises (returns empty on failure)."""
    folder = Path(folder)
    W, H, fps = int(rc.get("width", 1080)), int(rc.get("height", 1920)), int(rc.get("fps", 30))
    sig = hashlib.sha1(json.dumps(["v5.2", [s.get("narration", "") for s in plan_doc.get("scenes", [])],
                                   [round(float(s["audio"]["duration"]), 3) for s in scenes],
                                   (template or {}).get("name"), sorted(avoid_scenes),
                                   (cfg or {}).get("effects", {}), (cfg or {}).get("shots", {}).get("pace")],
                                  ensure_ascii=False, default=str).encode()).hexdigest()[:16]
    cache = folder / FILENAME
    decided = None
    if cache.is_file():
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
            if data.get("sig") == sig:
                decided = data
        except (OSError, ValueError):
            decided = None
    if decided is None:
        decided = {"sig": sig, **plan(plan_doc, scenes, template, cfg=cfg, beat_plan=beat_plan, hook_end=hook_end,
                                       avoid_scenes=set(avoid_scenes))}
        try:
            cache.write_text(json.dumps(decided, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass
    cv = explainer.Canvas(W, H)  # timing dry-run only; the real drawing is placed in graphic_events
    overlays, cues, shown, graphics = [], [], [], []
    fx_dir = folder / "effects"
    sfx_db = float((template or {}).get("sfx_db", -16)) + 16 + 3  # effects sit a little above transitions
    pscenes = plan_doc.get("scenes", [])

    def cue(name, start, gain, dur=None, loop=False, fade=0.05):
        if name in synth:
            c = {"path": synth[name], "start": max(0.0, float(start)), "gain_db": gain + sfx_db, "kind": "effect"}
            if dur:
                c.update({"dur": float(dur), "loop": loop, "fade": fade})
            cues.append(c)

    screen: list[dict] = []
    ecfg = (cfg or {}).get("effects", {})
    sounded: set = set()  # v5.2: (scene, sound family) already given a bed, so nothing plays twice
    try:
        from . import audio as audio_mod
    except Exception:  # pragma: no cover
        audio_mod = None
    stage_on = bool(ecfg.get("map_stage", True)) and map_stage.available()
    for it in decided["items"]:
        kind, a, b = it["type"], float(it["start"]), float(it["end"])
        try:
            if kind == "asset":
                aid = it["asset"]
                for name, off, gain in asset_library.ASSETS[aid]["sounds"]:
                    cue(name, a + off, gain)
                if it["kind"] == asset_library.ICON:
                    graphics.append(it)
                elif it["kind"] == asset_library.OVERLAY:
                    seed = int(hashlib.sha1(f"{folder.name}{it['scene']}{aid}".encode()).hexdigest()[:6], 16)
                    length = round(b - a + 0.2, 2)
                    out = fx_dir / f"scene{it['scene']:02d}_{aid}_{seed % 10000}_{int(length * 100)}.mov"
                    fx_dir.mkdir(exist_ok=True)
                    particles.render(aid, length, out, fps=fps, seed=seed)
                    overlays.append({"path": str(out), "start": a, "end": b, "effect": aid})
                else:
                    screen.append({"type": aid, "start": a, "end": b})
                    if aid == "cannon" and not any(o.get("type") == "smoke" and o.get("scene") == it["scene"]
                                                   for o in decided["items"]):
                        seed = int(hashlib.sha1(f"{folder.name}{it['scene']}smoke".encode()).hexdigest()[:6], 16)
                        length = round(min(3.0, b - a + 1.2), 2)
                        out = fx_dir / f"scene{it['scene']:02d}_cannon_smoke_{seed % 10000}_{int(length * 100)}.mov"
                        fx_dir.mkdir(exist_ok=True)
                        particles.render("smoke", length, out, fps=fps, seed=seed)
                        overlays.append({"path": str(out), "start": a + 0.05, "end": a + 0.05 + length - 0.2,
                                         "effect": "smoke"})
                shown.append({"type": aid, "group": "asset", "kind": it["kind"], "scene": it["scene"], "start": a,
                              "end": b, "label": it.get("label") or it.get("anchor", ""), "filler": False})
                continue
            if kind in ("map", "route") and stage_on:
                try:  # v5.0: a full-screen map with a camera glide, falls back to the inset card
                    look = str(ecfg.get("map_look", "auto"))
                    if look not in ("atlas", "parchment"):
                        from . import era_look
                        look = ("parchment" if (template or {}).get("name") in PARCHMENT_LOOKS
                                or era_look.era_key(plan_doc) in era_look.OLD_ERAS else "atlas")
                    length = round(b - a + 0.2, 2)
                    key = hashlib.sha1(json.dumps([it["places"], kind, length, look, W, H, fps, "v5.0"],
                                                  ensure_ascii=False, default=str).encode()).hexdigest()[:10]
                    out = fx_dir / f"scene{it['scene']:02d}_mapstage_{key}.mp4"
                    fx_dir.mkdir(exist_ok=True)
                    cam = map_stage.render(it["places"], length, out, W=W, H=H, fps=fps, route=(kind == "route"),
                                           look=look)
                    overlays.append({"path": str(out), "start": a, "end": b, "effect": "map_stage"})
                    it["stage"] = {"screen": [[round(x), round(y)] for x, y in cam["screen"]],
                                   "pin_times": [round(a + t, 2) for t in cam["pin_times"]],
                                   "still_from": round(a + cam["move_end"], 2), "look": look}
                    cue("swoosh_low", a + 0.05, -15)
                    cue("paper", a + 0.2, -18)
                    for t_pin in it["stage"]["pin_times"]:
                        cue("pop", t_pin, -13)
                    if it.get("battle") and kind == "map":  # v5.2: drums under the arrows, a clash as swords land
                        t_b = max(it["stage"]["pin_times"][0] + 0.25, it["stage"]["still_from"])
                        if t_b < b - 1.0:
                            cue("war_drums", t_b, -25, dur=min(2.4, b - t_b), loop=True, fade=0.4)
                            cue("sword_clash", t_b + 0.75, -15)
                    if kind == "route":
                        cue("swoosh_low", it["stage"]["pin_times"][0] + 0.1, -17)
                except Exception as exc:
                    log(f"  ! full-screen map skipped, using the small map: {str(exc)[:120]}")
                    it.pop("stage", None)
            if kind in ("map", "route") and not it.get("stage"):
                fx_graphics.map_events(cv, a, b, it["places"], route=(kind == "route"), battle=bool(it.get("battle")),
                                       style=it.get("map_style", ""))
                cue("paper", a, -16)
                if it.get("battle") and kind == "map":
                    cue("war_drums", a + 0.3, -25, dur=min(2.4, b - a - 0.3), loop=True, fade=0.4)
                    cue("sword_clash", a + 1.1, -15)
                else:
                    cue("pop", a + 0.62, -14)
                if kind == "route":
                    cue("swoosh_low", a + 0.5, -16)
                    cue("pop", a + 0.55 + min(1.6, max(0.9, (b - a) * 0.45)) + 0.62, -14)
            elif kind in ("map", "route"):
                pass
            elif kind == "skydial" or (kind in ("clock", "timelapse") and it.get("dial") == "sky"):
                hour, start_h = _sky_hours(it)
                land = fx_graphics.skydial_events(cv, a, b, hour=hour, start_hour=start_h, label=it.get("label", ""))
                cue("cloth_swish", a + 0.3, -22)
                if 4.5 <= hour % 24 <= 9 and "birds" not in str(pscenes[it["scene"] - 1].get("ambience", "")).lower():
                    cue("birds", a + 0.2, -27, dur=min(2.6, b - a), loop=True, fade=0.5)
                cue("bell_soft", land + 0.05, -21)
            elif kind == "clock":
                ticks = fx_graphics.clock_events(cv, a, b, hour=it["hour"], minute=it.get("minute", 0),
                                                 label=it.get("label", ""))
                for tt in ticks:
                    cue("tick", tt, -18)
                cue("chime", ticks[-1] + 0.15 if ticks else a + 1.0, -16)
            elif kind == "timelapse":
                ticks = fx_graphics.clock_events(cv, a, b, spin_hours=it["hours"], label=it.get("label", ""))
                for tt in ticks:
                    cue("tick", tt, -20)
                cue("swoosh_low", a + 0.3, -18)
            elif kind == "timeline":
                land = fx_graphics.timeline_events(cv, a, b, int(it["year"]), it.get("label", ""),
                                                   other_years=it.get("others"))
                cue("swoosh_low", a + 0.5, -17)
                cue("pen", a + 0.35, -20)  # v5.0: a pen drawing the line
                cue("pop", land, -13)
            elif kind in WEATHER:
                seed = int(hashlib.sha1(f"{folder.name}{it['scene']}{kind}".encode()).hexdigest()[:6], 16)
                length = round(b - a + 0.2, 2)
                strikes = None
                if kind in ("storm", "lightning"):
                    first = max(0.25, min(length - 0.6, float(it.get("at", a)) - a + 0.05))
                    strikes = [round(first, 2)] + ([round(min(length - 0.4, first + 1.6), 2)] if length > first + 2.2 else [])
                out = fx_dir / f"scene{it['scene']:02d}_{kind}_{seed % 10000}_{int(length * 100)}.mov"
                fx_dir.mkdir(exist_ok=True)
                particles.render(kind, length, out, fps=fps, seed=seed, strikes=strikes)
                overlays.append({"path": str(out), "start": a, "end": b, "effect": kind})
                amb = str(pscenes[it["scene"] - 1].get("ambience", "")).lower() if it["scene"] - 1 < len(pscenes) else ""
                if kind in ("rain", "storm") and "rain" not in amb:  # v5.2: six rains, picked by the words
                    text = _scene_text(pscenes[it["scene"] - 1]) if it["scene"] - 1 < len(pscenes) else ""
                    rain = audio_mod.rain_variant(kind, text, seed) if audio_mod else "rain_loop"
                    cue(rain if rain in synth else "rain_loop", a, -24, dur=b - a, loop=True, fade=0.4)
                    sounded.add((it["scene"], "rain"))
                if kind in ("storm", "lightning"):
                    for n, s_ in enumerate(strikes or []):
                        name = ("thunder_crack" if kind == "lightning" else "thunder") if n == 0 else "thunder_far"
                        cue(name if name in synth else "thunder", a + s_ + 0.12, -11 if n == 0 else -14)
                if kind in ("dust", "snow") and "wind" not in amb:
                    cue("wind_loop", a, -25, dur=b - a, loop=True, fade=0.5)
                    sounded.add((it["scene"], "wind"))
                if kind == "embers" and "fire" not in amb:
                    cue("fire_loop", a, -26, dur=b - a, loop=True, fade=0.4)
                    sounded.add((it["scene"], "fire"))
                if kind == "fog" and (template or {}).get("name") == "mystery_night":
                    cue("drone_dark", a, -28, dur=b - a, loop=True, fade=0.8)
            else:
                continue
            if kind in GRAPHICS:
                graphics.append(it)  # drawn later, once the camera shots are known (graphic_events)
            shown.append({"type": kind, "scene": it["scene"], "start": a, "end": b,
                          "label": it.get("label") or it.get("anchor") or
                          ", ".join(p.get("name", "") for p in it.get("places", [])),
                          "filler": bool(it.get("filler"))})
        except Exception as exc:  # one effect must never stop the video
            log(f"  ! effect {kind} in scene {it.get('scene')} skipped: {str(exc)[:140]}")
    if ecfg.get("living_sounds", True):  # v5.2: what moves on screen is heard too, quietly, only in its scene
        off = 0.0
        for i, sc in enumerate(scenes, 1):
            dur = float(sc["audio"]["duration"])
            live = set(sc.get("fx_used") or sc.get("fx") or [])
            try:
                from . import living
                live |= set(living.list_masks(folder / "images" / f"scene_{i:02d}.png"))
            except Exception:
                pass
            amb = str(pscenes[i - 1].get("ambience", "")).lower() if i - 1 < len(pscenes) else ""
            text = _scene_text(pscenes[i - 1]) if i - 1 < len(pscenes) else ""
            for fam, names, name, gain in LIVING_SOUNDS:
                if not (live & names) or (i, fam) in sounded or fam in amb:
                    continue
                if fam == "rain":
                    name = audio_mod.rain_variant("rain", text, i) if audio_mod else name
                if name in synth:
                    cue(name, off + 0.05, gain, dur=max(0.6, dur - 0.1), loop=True, fade=0.45)
                    sounded.add((i, fam))
                    if fam in ("fire", "rain"):
                        break  # one bed per scene is enough; a second would muddy the voice
            off += dur
    if ecfg.get("hook_drone", True) and hook_end > 0.5:  # v5.0: a low drone under the hook line
        cue("drone_dark", 0.0, -27, dur=hook_end + 0.6, loop=True, fade=0.5)
    if ecfg.get("evidence_card", True):  # v5.0: the real photo lands like evidence, with a stamp
        off = 0.0
        for i, sc in enumerate(scenes, 1):
            dur = float(sc["audio"]["duration"])
            side = folder / "images" / f"scene_{i:02d}.archival.json"
            a, b = off + 0.45, min(off + dur - 0.15, off + 0.45 + 2.6)
            if side.is_file() and b - a > 1.2 and a > hook_end and i not in set(avoid_scenes):
                text = _scene_text(pscenes[i - 1]) if i - 1 < len(pscenes) else ""
                years = YEAR_RE.findall(text.translate(_DEV))
                graphics.append({"type": "evidence", "scene": i, "start": round(a, 2), "end": round(b, 2),
                                 "year": years[0] if years else ""})
                cue("paper", a, -18)
                cue("stamp", a + 0.32, -10)
                shown.append({"type": "evidence", "scene": i, "start": a, "end": b, "label": "real photo",
                              "filler": False})
                break  # one per video, like the photo itself
            off += dur
    for mv in decided.get("moves") or []:
        screen.append({"type": mv["type"], "start": float(mv["start"]), "end": float(mv["end"])})
        if mv["type"] == "punch":
            cue("punch", float(mv["start"]) - 0.02, -24)
        elif mv["type"] == "flashback":
            cue("rewind", float(mv["start"]), -16)
    graphic_scenes = {s["scene"] for s in shown if s["type"] in GRAPHICS or s.get("kind") == asset_library.ICON}
    if ecfg.get("card_sounds", True) and beat_plan:  # v5.2: each top card lands with a quiet period sound
        off = 0.0
        for i, sc in enumerate(scenes, 1):
            dur = float(sc["audio"]["duration"])
            if i not in graphic_scenes:
                words = [{**w, "start": float(w["start"]) + off, "end": float(w["end"]) + off}
                         for w in (sc["audio"].get("words") or [])]
                for bt in (beat_plan.get("beats") or {}).get(str(i), []):
                    key = "versus_battle" if bt.get("type") == "versus" and bt.get("style") == "battle" else bt.get("type")
                    win = explainer._beat_window(bt, words, off, off + dur, hook_end)
                    if win:
                        for name, dt, gain in CARD_SOUNDS.get(key, ()):
                            cue(name, win[0] + dt, gain)
            off += dur
    log(f"  effects: {len(shown)} ({', '.join(s['type'] for s in shown) or 'none'})"
        + (f"; edit moves: {len(decided.get('moves') or [])}" if decided.get("moves") else ""))
    return {"ass": [], "graphics": graphics, "overlays": overlays, "cues": cues, "shown": shown, "screen": screen,
            "moves": decided.get("moves") or [],
            "graphic_scenes": sorted(graphic_scenes), "min_ok": len(shown) >= int((cfg or {}).get("effects", {}).get("min_effects", 3))}


# v5.2: the sound each top card makes as it lands (period sounds, well under the voice)
CARD_SOUNDS = {
    "intro": [("cloth_swish", 0.0, -21), ("bell_soft", 0.45, -24)],
    "chapter": [("page_turn", 0.05, -19), ("drum_low", 0.25, -24)],
    "versus_battle": [("sword_clash", 0.32, -16)],
    "versus": [("drum_low", 0.3, -22)],
    "date": [("quill", 0.1, -24)],
    "stat": [("drum_low", 0.1, -25)],
    "place": [("pin_thud", 0.25, -21)],
    "quote": [("page_turn", 0.0, -24)],
}


def _sky_hours(it: dict) -> tuple[float, float | None]:
    """(hour the sun/moon settles at, hour it starts from) for a sky dial item."""
    if it.get("type") == "timelapse":
        hrs = float(it.get("hours", 6))
        return (6 + min(hrs, 12)) % 24, 6.0
    return float(it.get("hour", 12)) % 24 + float(it.get("minute", 0)) / 60, None


# v5.2: living effects on the picture -> a quiet bed in that scene (family, effects, sound, dB)
LIVING_SOUNDS = [
    ("fire", {"fire", "embers"}, "fire_loop", -27),
    ("lamp", {"flicker", "light"}, "fire_small", -30),
    ("rain", {"rain"}, "rain_loop", -26),
    ("water", {"water"}, "water_lap", -28),
    ("wind", {"dust", "smoke", "fog", "clouds", "flag", "foliage"}, "wind_soft", -31),
]


def trim_beats(beat_plan: dict | None, graphic_scenes: list[int]) -> dict | None:
    """A map/clock/timeline replaces the explainer's own card in that scene; small top tags stay."""
    if not beat_plan or not graphic_scenes:
        return beat_plan
    beats = {k: [b for b in v if int(k) not in graphic_scenes or b.get("type") in ("source", "legend")]
             for k, v in (beat_plan.get("beats") or {}).items()}
    return {**beat_plan, "beats": {k: v for k, v in beats.items() if v}}


def graphic_events(fx: dict | None, scenes: list[dict], rc: dict, log=print) -> list[str]:
    """v4.2: draw the maps, clocks and timelines in the emptiest part of the picture.

    Runs after the camera shots are planned, so faces and the subject are known on screen for the
    exact seconds each graphic is visible. A graphic that would still sit on a face gets smaller and
    moves to the emptiest corner; if even that covers a face it is drawn smaller still, never larger."""
    from . import layout
    items = list((fx or {}).get("graphics") or [])
    if not items:
        return []
    W, H = int(rc.get("width", 1080)), int(rc.get("height", 1920))
    cv = explainer.Canvas(W, H)
    z = cv.z
    for it in items:
        kind, a, b = it["type"], float(it["start"]), float(it["end"])
        boxes = layout.timeline_boxes(scenes, a, b)
        try:
            if kind in ("map", "route") and it.get("stage"):
                stage_labels(cv, it, b)
                it["placed"] = [0, 0, W, H]
                it["covers_face"] = False
            elif kind == "skydial" or (kind in ("clock", "timelapse") and it.get("dial") == "sky"):
                label = it.get("label", "")
                w, h = fx_graphics.skydial_box(cv, label)
                R = round(fx_graphics.SKY_R * z)
                for scale in (1.0, 0.85, 0.72):
                    ws, hs = round(w * scale), round(h * scale)
                    x, y, cost = layout.best_spot(W, H, ws, hs, boxes)
                    if layout.face_cover(x, y, ws, hs, W, H, boxes) < 0.04:
                        break
                Rs = round(R * scale)
                hour, start_h = _sky_hours(it)
                fx_graphics.skydial_events(cv, a, b, hour=hour, start_hour=start_h, label=label,
                                           centre=(x + ws // 2, y + round(10 * z) + Rs + round(40 * z * scale)), radius=Rs)
                it["placed"] = [x, y, ws, hs]
            elif kind in ("map", "route"):
                size = fx_graphics.map_size(W)
                for scale in (1.0, 0.85, 0.72):
                    s_ = round(size * scale)
                    x, y, cost = layout.best_spot(W, H, s_, s_ + round(40 * z), boxes)
                    if layout.face_cover(x, y, s_, s_, W, H, boxes) < 0.04:
                        break
                fx_graphics.map_events(cv, a, b, it["places"], route=(kind == "route"), pos=(x, y), size=s_,
                                       battle=bool(it.get("battle")), style=it.get("map_style", ""))
                it["placed"] = [x, y, s_, s_]
            elif kind in ("clock", "timelapse"):
                label = it.get("label", "")
                w, h = fx_graphics.clock_box(cv, label)
                R = round(fx_graphics.CLOCK_R * z)
                for scale in (1.0, 0.85, 0.72):
                    ws, hs = round(w * scale), round(h * scale)
                    x, y, cost = layout.best_spot(W, H, ws, hs, boxes)
                    if layout.face_cover(x, y, ws, hs, W, H, boxes) < 0.04:
                        break
                Rs = round(R * scale)
                centre = (x + ws // 2, y + round(10 * z) + Rs)
                if kind == "clock":
                    fx_graphics.clock_events(cv, a, b, hour=it["hour"], minute=it.get("minute", 0), label=label,
                                             centre=centre, radius=Rs)
                else:
                    fx_graphics.clock_events(cv, a, b, spin_hours=it["hours"], label=label, centre=centre, radius=Rs)
                it["placed"] = [x, y, ws, hs]
            elif kind == "asset":
                w, h = asset_library.box(cv, it)
                for scale in (1.0, 0.85, 0.72):
                    ws, hs = round(w * scale), round(h * scale)
                    x, y, cost = layout.best_spot(W, H, ws, hs, boxes)
                    if layout.face_cover(x, y, ws, hs, W, H, boxes) < 0.04:
                        break
                if layout.face_cover(x, y, ws, hs, W, H, boxes) >= 0.04:
                    it["dropped"] = "face"  # v5.1: an icon is optional; a face is not something to cover
                    it["covers_face"] = False
                    log(f"  icon '{it.get('asset')}' in scene {it.get('scene')} left out: it would cover a face")
                    continue
                asset_library.draw(cv, it, a, b, x, y, scale)
                it["placed"] = [x, y, ws, hs]
                it["covers_face"] = False
            elif kind == "evidence":
                evidence_stamp(cv, it, b)
                it["placed"] = [round(W * 0.47), round(H * 0.5), round(W * 0.46), round(H * 0.12)]
                it["covers_face"] = False
            elif kind == "timeline":
                above, below = round(fx_graphics.TIMELINE_ABOVE * z), round(fx_graphics.TIMELINE_BELOW * z)
                x, y, cost = layout.best_spot(W, H, W - round(120 * z), above + below, boxes, centre_only=True)
                fx_graphics.timeline_events(cv, a, b, int(it["year"]), it.get("label", ""),
                                            other_years=it.get("others"), line_y=y + above)
                it["placed"] = [x, y, W - round(120 * z), above + below]
            if it.get("placed") and "covers_face" not in it:
                px, py, pw, ph = it["placed"]
                it["covers_face"] = layout.face_cover(px, py, pw, ph, W, H, boxes) >= 0.04
        except Exception as exc:  # one graphic must never stop the video
            log(f"  ! {kind} graphic skipped: {str(exc)[:140]}")
    return cv.lines


def stage_labels(cv, it: dict, b: float) -> None:
    """v5.0: place names on the full-screen map, written as spoken, once the camera has stopped."""
    st = it["stage"]
    z = cv.z
    if it.get("battle") and it.get("type") == "map" and st["screen"]:  # v5.2: arrows and swords on the place
        px, py = st["screen"][0]
        t_b = max(st["pin_times"][0] + 0.25, st["still_from"]) if st["pin_times"] else st["still_from"]
        if t_b < b - 1.0:
            fx_graphics.battle_marks(cv, t_b, b, px, py, z * 1.15)
    for k, (p, (px, py)) in enumerate(zip(it["places"], st["screen"])):
        label = explainer._safe(fx_graphics.place_label(p), 30)
        if not label:
            continue
        t0 = max(st["pin_times"][min(k, len(st["pin_times"]) - 1)] + 0.25, st["still_from"])
        if t0 >= b - 0.4:
            continue
        fs = round(76 * z)
        tw = explainer.text_width(label, fs) + 48 * z
        th = fs * 1.4
        lx = max(40 * z, min(cv.W - 40 * z - tw, px - tw / 2))
        ly = py + 46 * z if py < cv.H * 0.62 else py - 46 * z - th
        cv.panel(t0, b, round(lx), round(ly), round(tw), round(th), alpha="&H28&", accent=False, slide=0)
        cv.text(t0, b, lx + 24 * z, ly + fs * 0.12, label, "XText", extra=rf"\fs{fs}")


def evidence_stamp(cv, it: dict, b: float) -> None:
    """v5.0: a red 'real photo' stamp slams onto the archival photo, with the year if one is spoken."""
    z, W, H = cv.z, cv.W, cv.H
    a = float(it["start"])
    label = "असली तस्वीर"
    fs = round(68 * z)
    tw, th = explainer.text_width(label, fs) + 64 * z, fs * 1.55
    cx, cy = round(W * 0.70), round(H * 0.56)
    slam = r"\fscx190\fscy190\t(0,150,\fscx100\fscy100)\fad(0,250)"
    cv.ev(30, a + .3, b, "XPanel", rf"\an5\pos({cx},{cy})\frz9\p1\bord{max(3, round(7 * z))}\3c{fx_graphics.RED}"
          rf"\1a&HFF&\shad0{slam}", explainer.rrect(tw, th, 16 * z) + r"{\p0}")
    cv.ev(31, a + .3, b, "XText", rf"\an5\pos({cx},{cy})\frz9\fs{fs}\1c{fx_graphics.RED}\3c&H00F0F0F0&"
          rf"\bord{max(1, round(2 * z))}\shad0{slam}", label)
    year = str(it.get("year") or "")
    if year:
        fy = round(60 * z)
        cv.ev(31, a + .65, b, "XText", rf"\an5\pos({cx},{round(cy + th * 0.5 + fy * 0.9)})\frz9\fs{fy}"
              rf"\1c{explainer.GOLD}\bord{max(2, round(4 * z))}\3c&H00140C08&\fad(150,250)", year)
