"""The kids story writer: a 10-beat script in simple Hindi, a kind critic, and rewrites that keep the best version.

Structure (researched: Blue's Clues-style pauses help 3-8 year olds; YouTube kids quality principles):
  1 hook (<= 8 words, a surprise or question)   2 meet the hero    3 the want or problem
  4 first try, a funny fail                      5 a question to the child, with a pause
  6 a twist or a helper                          7 the solution     8 celebration
  9 the lesson (सीख), said kindly in one line   10 goodbye question that loops back to the start
"""
from __future__ import annotations

import json
import re

from . import safety
from .assets import COUNT_ITEMS, guess_item

BEATS = ["hook", "meet", "problem", "try", "ask", "twist", "solve", "celebrate", "moral", "goodbye"]
# v4.8: a pure story (no quiz, no preaching). "turn" = the moment things get worse; "heart" = how the hero feels now
STORY_BEATS = ["hook", "meet", "problem", "try", "turn", "twist", "solve", "celebrate", "heart", "goodbye"]
ALL_BEATS = list(dict.fromkeys(BEATS + STORY_BEATS))
ACTIONS = ["idle", "hop", "jump", "walk_in", "walk_out", "run", "shake", "nod", "spin", "sleep", "bounce", "hide",
           "peek", "wobble", "dance", "wave", "think", "fly", "fall", "cheer"]
MOODS = ["happy", "curious", "excited", "funny", "surprised", "sad", "calm", "sleepy", "brave", "proud"]
INTERACTIONS = {
    "guess": "ask the child to guess what happens next; reveal after the pause",
    "count": "ask the child to count things on screen (2 to 6); reveal the number",
    "repeat": "ask the child to say a short magic line together (3 to 5 words)",
    "choose": "ask the child to choose between two options (A or B); reveal the kind/smart one",
    "find": "ask the child to find a character or object on screen; circle it after the pause",
    "sound": "ask the child to make an animal or nature sound together",
}
VOICE_PRESETS = ["narrator", "child", "small_animal", "big_animal", "elder", "hero", "mother", "funny"]
KINDS = ["animal", "bird", "child", "adult", "object", "creature"]
SIZES = ["small", "medium", "big"]
POSITIONS = ["left", "center", "right"]

AGE = {
    "3-5": "Ages 3-5: very simple words, 5-8 words per line, repetition, sounds, colours and counting.",
    "4-8": "Ages 4-8: simple everyday Hindi, 6-11 words per line, one funny moment, one clear lesson.",
    "7-12": "Ages 7-12: lively Hindi, up to 12 words per line, a clever twist or riddle, a smart lesson.",
}


BAND_PACE = {"3-5": 0.84, "4-8": 1.0, "7-12": 1.1}  # toddlers hear slower speech, older kids a bit faster


SPINE = ["want", "obstacle", "choice", "result", "lesson"]
# small Hindi words that join scenes by cause ("so") or by contrast ("but")
LINKS = ["इसलिए", "तो", "लेकिन", "पर", "क्योंकि", "तभी", "जब", "फिर भी", "मगर", "ताकि", "वरना", "अगर"]
AGAIN = ["फिर से", "दोबारा"]
LOSS = ["खो", "गुम", "टूट", "फीक", "बुझ", "गंद", "भूल", "छिन", "नहीं रह", "उदास", "गिर", "बिगड़", "ख़राब", "खराब",
        "रो", "सूख", "मुरझा", "छूट", "बंद", "दर्द", "चला गया", "चली गई", "उड़ गय", "भाग गय", "नहीं मिल"]
# when the lesson names a virtue, the hero's twist or solve line must show it (words that are evidence of it)
VIRTUES = {
    ("सब्र", "धैर्य", "धीरज", "इंतज़ार", "इंतजार"): ("इंतज़ार", "इंतजार", "रुक", "धीरे", "धैर्य", "सब्र", "धीरज", "ठहर", "बैठ"),
    ("मिलकर", "साथ", "दोस्त", "टीम", "मदद"): ("मिल", "साथ", "मदद", "दोस्त", "सब", "दोनों", "हाथ"),
    ("वादा", "वादे", "निभा"): ("वादा", "वादे", "निभा", "सच", "बुलाया", "पकाई"),
    ("सच बोल", "सच बता", "ईमानदार", "झूठ"): ("सच", "बताया", "बताती", "बताता", "माफ़", "माफ", "मान"),
    ("बाँट", "बांट", "शेयर"): ("बाँट", "बांट", "दिया", "दी", "दिए", "आधा", "साथ"),
    ("सोच", "समझ", "दिमाग", "हार मत"): ("सोच", "तरकीब", "आइडिया", "उपाय", "समझ", "डाल", "कोशिश"),
    ("साफ़", "साफ", "ब्रश", "हाथ धो", "नहा"): ("ब्रश", "धो", "साफ़", "साफ", "नहा", "मंज"),
    ("बचा", "पानी", "पेड़", "प्रकृति"): ("बचा", "बंद", "लगाया", "लगाए", "बोया", "भरा", "संभाल"),
    ("सोना", "सोने", "नींद", "आराम"): ("सो", "नींद", "आराम", "लेट", "बिस्तर", "आँखें", "बंद"),
    ("छोटा", "बड़ा"): ("नन्हा", "छोटा", "छोटे", "कुतर", "मदद", "बचा"),
}


def _has(text: str, words) -> bool:
    return any(w in text for w in words)


def logic_problems(story: dict) -> list[str]:
    """Story checks a child would notice: scenes that do not follow, a lesson the story never showed,
    something coming back "again" that was never lost. No AI call."""
    probs = []
    scenes = story.get("scenes") or []
    if len(scenes) < 5:
        return probs
    lines = [str(s.get("line") or "") for s in scenes]
    body = [str(s.get("line") or "") for s in scenes if s.get("beat") in ("meet", "problem", "try", "twist", "solve")]
    pad = lambda t: f" {re.sub(r'[,.!?।]', ' ', t)} "
    if sum(any(f" {w} " in pad(t) for w in LINKS) for t in body) < 2:
        probs.append("link the scenes by cause: use 'इसलिए/तो' (so) and 'लेकिन/पर' (but) in at least two of the "
                     "meet, problem, try, twist and solve lines, so each scene follows from the one before")
    for k, t in enumerate(lines):
        if _has(t, AGAIN) and k > 0 and not _has(" ".join(lines[:k]), LOSS):
            probs.append(f"scene {k + 1} says 'फिर से/दोबारा' (again), but no earlier line shows it was lost or went "
                         "wrong; show the loss first or drop 'again'")
    moral = (story.get("moral") or "") + " " + " ".join(t for t in lines if "सीख" in t)
    shown = " ".join(str(s.get("line") or "") + " " + str((s.get("interaction") or {}).get("reveal") or "")
                     for s in scenes if s.get("beat") in ("try", "turn", "twist", "solve", "celebrate", "heart"))
    for names, evidence in VIRTUES.items():
        if _has(moral, names) and not _has(shown, evidence):
            probs.append(f"the lesson talks about '{names[0]}' but the hero never does it; in the twist or solve "
                         f"scene, let the hero's own choice show it (for example: {', '.join(evidence[:3])})")
            break
    for k, sc in enumerate(scenes):
        it = sc.get("interaction") or {}
        if it.get("type") == "guess":
            ans = [w for w in _words(re.sub(r"[!?।,.]", " ", it.get("answer") or ""))
                   if len(w) > 2 and w not in ("हाँ", "नहीं", "बिल्कुल", "सही", "शाबाश", "वाह")]
            asked = f"{sc.get('line') or ''} {it.get('prompt') or ''}"
            if ans and all(w in asked for w in ans):
                probs.append(f"scene {k + 1} gives the answer away: '{it.get('answer')}' is already in the question; "
                             "ask without saying it")
    last = lines[-1].strip()
    if re.search(r"[?？]", last) and re.search(r"[?？][^?？]*(बाय|फिर मिलेंगे|टाटा)", last):
        probs.append("the goodbye line must end on the question; move 'फिर मिलेंगे/बाय' before it or drop it")
    sp = story.get("spine") or {}
    if sp and any(not sp.get(k) for k in SPINE):
        probs.append("fill every part of the spine: " + ", ".join(k for k in SPINE if not sp.get(k)))
    return probs


def quiz_on(cfg: dict) -> bool:
    return bool(cfg.get("story", {}).get("quiz", False))


def lesson_line_on(cfg: dict) -> bool:
    return bool(cfg.get("story", {}).get("lesson_line", False))


def beats(cfg: dict) -> list[str]:
    if quiz_on(cfg):
        return BEATS if lesson_line_on(cfg) else [b if b != "moral" else "heart" for b in BEATS]
    return STORY_BEATS if not lesson_line_on(cfg) else [b if b != "heart" else "moral" for b in STORY_BEATS]


def apply_settings(story: dict, cfg: dict) -> dict:
    """With the quiz off, no scene stops to ask the child anything; with the lesson line off, a "सीख:" line
    becomes a warm "heart" line (the words stay, the label goes)."""
    for s in story.get("scenes") or []:
        if not quiz_on(cfg):
            s["interaction"] = None
            if s.get("beat") == "ask":
                s["beat"] = "turn"
        if not lesson_line_on(cfg) and (s.get("beat") == "moral" or "सीख" in (s.get("line") or "")):
            s["beat"] = "heart"
            s["line"] = re.sub(r"^\s*सीख\s*[:：-]?\s*", "", s.get("line") or "").strip()
    return story


def _shape(cfg: dict) -> str:
    st = cfg.get("story", {})
    bs = beats(cfg)
    desc = {
        "hook": "at most 8 words: a surprise, a sound or a sharp question that shows the stake, what the hero wants "
                "or what is about to go wrong, so the viewer must know what happens (no \"नमस्ते बच्चों\" opening)",
        "meet": "introduce the hero with a name kids remember (गोलू खरगोश, चिंकी चिड़िया, मोनू बंदर) and one detail "
                "that makes them lovable",
        "problem": "what the hero wants or what went wrong, with a clear reason it matters today",
        "try": "the first try fails in a FUNNY way (never painful)",
        "ask": "talk to the child directly and ask them (an \"interaction\", see below). The line ends with the question",
        "turn": "things get worse or a surprise appears (a storm, a missing piece, time running out); the viewer "
                "holds their breath. Gentle suspense, never truly scary",
        "twist": "a helper, a smart idea, or a surprise the viewer did not see coming but that makes sense",
        "solve": "the problem is solved by the hero's OWN brave, clever or kind choice",
        "celebrate": "joy, dancing, a happy sound",
        "moral": "one short line starting with \"सीख:\" that says the lesson kindly (no lecturing)",
        "heart": "one warm line that shows how the hero feels or what they now understand, through a feeling or an "
                 "action, never with the word \"सीख\" and never as a lecture",
        "goodbye": "a cheerful question to the child that links back to the hook so the story loops. It ends on the "
                   "question, with no \"बाय\" or \"फिर मिलेंगे\" after it",
    }
    n = int(st.get("scenes", 10))
    extra = n - len(bs)
    more = (f" You have {extra} more scene{'s' if extra > 1 else ''} than beats: give the extra scenes to try, turn "
            "or twist (the exciting middle), with the same beat name." if extra > 0 else "")
    return (f"STORY SHAPE: exactly {n} scenes, one spoken line each, in this order of beats: {', '.join(bs)}.{more}\n"
            + "\n".join(f"- {b}: {desc[b]}." for b in bs))


def wps(cfg: dict) -> float:
    """Spoken words per second for this age band (the voices are slowed or sped up to match)."""
    base = float(cfg.get("story", {}).get("words_per_second", 1.9))
    return round(base * BAND_PACE.get(cfg.get("channel", {}).get("age_band", "4-8"), 1.0), 2)


def _asset_ids() -> list[str]:
    from .assets import CATALOG
    return sorted(CATALOG)


def system_prompt(cfg: dict) -> str:
    ch, story = cfg.get("channel", {}), cfg.get("story", {})
    band = ch.get("age_band", "4-8")
    quiz = quiz_on(cfg)
    inter = (f"""interaction: null, except in the "ask" scene (and optionally one more), where it is
 {{{{"type": {'|'.join(INTERACTIONS)}, "prompt": "short Hindi question shown on screen",
   "options": ["A", "B"] (only for choose), "answer": "short Hindi answer shown after the pause",
   "reveal": "one short Hindi line spoken after the pause", "count": number 2-6 (only for count),
   "item": what is counted, one of {'|'.join(COUNT_ITEMS)} (only for count; it is drawn on screen),
   "target": character id (only for find)}}}}.
 Types: {json.dumps(INTERACTIONS, ensure_ascii=False)}""" if quiz else
             "interaction: always null (this channel tells pure stories: no quiz, no questions that stop the story, "
             "no study content).")
    return f"""You are a much-loved Hindi storyteller and animation writer, as good as the best animated film writers,
for a Hindi YouTube Shorts channel for kids aged 3 to 12 (watching with parents). You write ONE short animated
story as JSON. It must be 100% ORIGINAL (no famous cartoon, film or book characters or plots), so gripping that a
child watches to the very last second, and so well made that a 22-year-old watching with them enjoys it too:
real stakes, a surprise they do not see coming, a clever turn, a warm and satisfying ending.

LANGUAGE: simple, warm, spoken Hindi (Devanagari), exactly as a real storyteller talks out loud, with feeling,
sound words (धप्प, छपाक, सर्र) and short sentences that are easy to say. Never textbook Hindi. No hard Sanskrit or Urdu words, no English except common words kids use (टीचर, बॉल, स्कूल).
{AGE.get(band, AGE['4-8'])}

FIRST PLAN THE SPINE (return it as "spine"): want (what the hero wants), obstacle (what stops them),
choice (what the hero decides or does, which shows the lesson), result (what changes because of that choice),
lesson (the same lesson as the moral). Then write the scenes from the spine.

LINKED STORY (most important): every scene must follow from the one before it, joined by "so" or "but", never
by "and then". Use simple linking words a child hears: इसलिए, तो, लेकिन, पर, क्योंकि, तभी, जब.
- The hero solves the problem through THEIR OWN choice, and that choice is the lesson in action. If the lesson
  is patience, the hero must wait; if it is sharing, the hero must share. Never preach a lesson the story did
  not show.
- Never say "फिर से" or "दोबारा" (again) about something unless an earlier line showed it being lost first.
- A wrong choice has a small, gentle cost that the child can see (a funny fall, a missed treat), never pain.
- Never show or say the answer to the child's question before the pause.
- One idea per line. Use the hero's name, not "वह", when a new scene starts.

{_shape(cfg)}
About {story.get('target_seconds', 55)} seconds when read slowly: {round(story.get('target_seconds', 55) * wps(cfg))} words in total.

CHARACTERS: 1 to 3 characters (plus the narrator). If the story turns on one object (a pot, a kite, a cloud),
add it to the cast too with kind "object" and put it on stage when it matters; objects never speak. Reuse a character from the CAST LIBRARY when it fits, with
the same id, name and look, so the channel has friends kids recognise. Each new character needs:
 id (latin, lowercase), name (Hindi), kind ({'|'.join(KINDS)}), size ({'|'.join(SIZES)}),
 voice ({'|'.join(VOICE_PRESETS)}), look (ENGLISH: species, colours, one clothing item or accessory; cute,
 friendly, round shapes; no text; e.g. "a small fluffy white bunny with pink ears and a tiny red scarf").
PLACES: 2 or 3 places with id and look (ENGLISH, bright and cheerful, e.g. "a sunny green forest clearing with
mushrooms and flowers"). Move to a new place when the story moves (the try, the twist or the celebration), so
the picture changes with the story; change place at most twice.

EVERY SCENE:
 place (a place id), speaker ("narrator" or a character id), line (Hindi), mood ({'|'.join(MOODS)}),
 on_stage: list of characters visible, each {{"id", "pos": left|center|right, "action": one of
 {'|'.join(ACTIONS)}, "face": left|right}} (the speaker must be on stage unless the narrator speaks),
 fx: 0 to 2 effect ids from this list that match the moment: {', '.join(_asset_ids())},
 {inter}

KIDS QUALITY RULES (YouTube kids & family quality principles):
- Show kindness, curiosity, sharing, honesty, courage, healthy habits, respect for nature and family.
- Gentle suspense is good; never truly scary, violent, sad endings, death, monsters, weapons, dangerous acts a child could copy, rude names,
  bullying, unhealthy food as a daily habit, ads, brands, "subscribe", or famous cartoon characters.
- Not "deceptively educational": facts must be true and simple. Not sensational or bizarre.
- A clear story kids can follow, with feelings, a funny moment, and a happy ending.
- Use a fresh, vivid setting (a snowy mountain, a desert night, a river village, a busy city station, the sea
  floor, space, another country) and make the places look different from each other.

ALSO RETURN: title (Hindi, <= 60 characters, catchy, no clickbait, may end with 1 emoji), title_en,
description (Hindi, 2-3 lines, mention the lesson; no links), tags (8-12, Hindi and English), moral (the lesson in one line, for the description),
end_question (same as the goodbye line's question), age_band, format.
Answer ONLY the JSON object with keys: title, title_en, description, tags, format, age_band, moral,
end_question, spine, cast, places, scenes."""


def user_prompt(idea: dict, cast_library: list[dict], cfg: dict, feedback: list[str] | None = None,
                previous: dict | None = None) -> str:
    lib = [{k: c.get(k) for k in ("id", "name", "kind", "size", "voice", "look")} for c in cast_library][:12]
    parts = [f"STORY IDEA: {idea['topic']}", f"FORMAT: {idea.get('format')} ({_fmt(idea.get('format'))})"]
    if idea.get("source") and idea["source"] not in ("original", "your list"):
        parts.append(f"This is a public-domain story ({idea['source']}); retell it freshly in your own words.")
    if idea.get("note"):
        parts.append(f"GENTLE RETELLING NOTE: {idea['note']}")
    parts.append(f"CAST LIBRARY (reuse when it fits): {json.dumps(lib, ensure_ascii=False)}")
    if feedback:
        parts.append("FIX THESE PROBLEMS in the new version (keep what was good):\n- " + "\n- ".join(feedback[:14]))
    if previous:
        parts.append("PREVIOUS VERSION:\n" + json.dumps(previous, ensure_ascii=False)[:9000])
    return "\n\n".join(parts)


def _fmt(f):
    from .topics import FORMATS
    return FORMATS.get(f or "", "")


def _words(text: str) -> list[str]:
    return [w for w in re.split(r"\s+", str(text or "").strip()) if re.search(r"[\wऀ-ॿ]", w)]


def spoken_words(story: dict) -> int:
    n = 0
    for s in story.get("scenes") or []:
        n += len(_words(s.get("line")))
        it = s.get("interaction") or {}
        n += len(_words(it.get("reveal")))
    return n


def normalise(story: dict) -> dict:
    """Make the AI's answer safe to render: fill gaps, clamp values, drop unknown ids."""
    story = dict(story or {})
    assets = set(_asset_ids())
    cast = []
    for c in story.get("cast") or []:
        if not isinstance(c, dict) or not c.get("id"):
            continue
        cid = re.sub(r"[^a-z0-9_]", "", str(c["id"]).lower())[:24] or f"c{len(cast)}"
        cast.append({"id": cid, "name": str(c.get("name") or cid), "kind": c.get("kind") if c.get("kind") in KINDS else "animal",
                     "size": c.get("size") if c.get("size") in SIZES else "medium",
                     "voice": c.get("voice") if c.get("voice") in VOICE_PRESETS else "child",
                     "look": str(c.get("look") or "")[:300]})
    story["cast"] = cast[:4]
    ids = {c["id"] for c in cast}
    places = []
    for p in story.get("places") or []:
        if isinstance(p, dict) and p.get("id"):
            pid = re.sub(r"[^a-z0-9_]", "", str(p["id"]).lower())[:24] or f"p{len(places)}"
            places.append({"id": pid, "look": str(p.get("look") or pid)[:300]})
    story["places"] = places or [{"id": "garden", "look": "a sunny garden with flowers"}]
    pids = [p["id"] for p in story["places"]]
    scenes = []
    for k, s in enumerate(story.get("scenes") or []):
        if not isinstance(s, dict):
            continue
        place = s.get("place") if s.get("place") in pids else (scenes[-1]["place"] if scenes else pids[0])
        speaker = s.get("speaker") if s.get("speaker") in ids else "narrator"
        stage = []
        for o in s.get("on_stage") or []:
            if isinstance(o, dict) and o.get("id") in ids and o["id"] not in {x["id"] for x in stage}:
                stage.append({"id": o["id"], "pos": o.get("pos") if o.get("pos") in POSITIONS else "center",
                              "action": o.get("action") if o.get("action") in ACTIONS else "idle",
                              "face": "left" if o.get("face") == "left" else "right"})
        if speaker != "narrator" and speaker not in {x["id"] for x in stage}:
            stage.append({"id": speaker, "pos": "center", "action": "idle", "face": "right"})
        stage = _spread(stage[:3])
        it = s.get("interaction") if isinstance(s.get("interaction"), dict) else None
        if it:
            t = it.get("type") if it.get("type") in INTERACTIONS else "guess"
            it = {"type": t, "prompt": str(it.get("prompt") or "")[:80], "answer": str(it.get("answer") or "")[:60],
                  "reveal": str(it.get("reveal") or "")[:160],
                  "options": [str(o)[:30] for o in (it.get("options") or [])][:2] if t == "choose" else [],
                  "count": max(1, min(9, int(it.get("count") or 3))) if t == "count" else 0,
                  "target": it.get("target") if it.get("target") in ids else ""}
            if t == "count":
                raw = str(s["interaction"].get("item") or "").lower()
                it["item"] = raw if raw in COUNT_ITEMS else guess_item(it["prompt"], str(s.get("line") or ""))
        if it and it["type"] == "find" and it["target"] and it["target"] not in {x["id"] for x in stage}:
            stage = _spread((stage + [{"id": it["target"], "pos": "right", "action": "peek", "face": "left"}])[-3:])
        scenes.append({"beat": s.get("beat") if s.get("beat") in ALL_BEATS else (BEATS[k] if k < len(BEATS) else "solve"),
                       "place": place, "speaker": speaker, "line": str(s.get("line") or "").strip(),
                       "mood": s.get("mood") if s.get("mood") in MOODS else "happy", "on_stage": stage,
                       "fx": [f for f in (s.get("fx") or []) if f in assets][:2], "interaction": it})
    story["scenes"] = scenes
    story["tags"] = [str(t) for t in (story.get("tags") or [])][:14]
    for k in ("title", "title_en", "description", "moral", "end_question"):
        story[k] = str(story.get(k) or "").strip()
    sp = story.get("spine") if isinstance(story.get("spine"), dict) else {}
    story["spine"] = {k: str(sp.get(k) or "").strip()[:200] for k in SPINE} if sp else {}
    if story.get("practice"):
        story["practice"] = True
    return story


def _spread(stage: list[dict]) -> list[dict]:
    """Two characters on the same spot would overlap: spread them left/centre/right."""
    if len(stage) == 2 and stage[0]["pos"] == stage[1]["pos"]:
        stage[0]["pos"], stage[1]["pos"] = "left", "right"
    if len(stage) == 3:
        for o, p in zip(stage, POSITIONS):
            o["pos"] = p
    if len(stage) == 2:  # face each other when they talk
        a, b = sorted(stage, key=lambda o: POSITIONS.index(o["pos"]))
        a["face"], b["face"] = "right", "left"
    return stage


def validate(story: dict, cfg: dict) -> list[str]:
    """Rule checks, no AI call. Every problem is phrased as a fix the writer can make."""
    probs = []
    st, band = cfg.get("story", {}), cfg.get("channel", {}).get("age_band", "4-8")
    max_words = {"3-5": 9, "4-8": 12, "7-12": 14}.get(band, 12)
    scenes = story.get("scenes") or []
    want = int(st.get("scenes", 10))
    practice = bool(story.get("practice"))  # hand-written practice stories keep their own length
    if not practice and not (want - 1 <= len(scenes) <= want + 2):
        probs.append(f"write exactly {want} scenes (now {len(scenes)})")
    if not story.get("cast"):
        probs.append("add 1 to 3 characters in 'cast'")
    for c in story.get("cast") or []:
        if len(c.get("look", "")) < 15:
            probs.append(f"give character '{c['id']}' a clear English 'look' (species, colours, one accessory)")
    pace = wps(cfg)
    words = spoken_words(story)
    secs = words / pace
    if not practice and secs < float(st.get("min_seconds", 35)):
        probs.append(f"story too short ({words} words, about {secs:.0f}s); add warmth and detail to reach "
                     f"{round(float(st.get('target_seconds', 55)) * pace)} words")
    if not practice and secs > float(st.get("max_seconds", 80)):
        probs.append(f"story too long ({words} words, about {secs:.0f}s); cut to about "
                     f"{round(float(st.get('target_seconds', 55)) * pace)} words")
    for k, s in enumerate(scenes, 1):
        n = len(_words(s.get("line")))
        if n == 0:
            probs.append(f"scene {k} has no spoken line")
        elif n > max_words + 2:
            probs.append(f"scene {k} line has {n} words; keep it to {max_words} or fewer for young kids")
        if not re.search(r"[ऀ-ॿ]", s.get("line", "")):
            probs.append(f"scene {k} line must be in Hindi (Devanagari)")
    if scenes:
        if len(_words(scenes[0].get("line"))) > 9:
            probs.append("the hook (scene 1) must be 8 words or fewer")
        if quiz_on(cfg) and not any(s.get("interaction") for s in scenes):
            probs.append("add an interaction in the 'ask' scene (guess, count, repeat, choose, find or sound)")
        if lesson_line_on(cfg) and not any("सीख" in (s.get("line") or "") for s in scenes) and not story.get("moral"):
            probs.append("add the lesson: one short line starting with 'सीख:'")
        if not lesson_line_on(cfg) and any("सीख" in (s.get("line") or "") for s in scenes):
            probs.append("do not say 'सीख:'; let the hero's feeling or action in the 'heart' scene show the lesson")
        if not quiz_on(cfg) and not any(s.get("beat") in ("turn", "twist") for s in scenes):
            probs.append("add a 'turn' scene in the middle where things get worse or a surprise appears")
        if not re.search(r"[?？]", scenes[-1].get("line", "")):
            probs.append("end with a cheerful question to the child (the goodbye line ends with ?)")
    for s in scenes:
        it = s.get("interaction")
        if it and not it.get("prompt"):
            probs.append("every interaction needs a short on-screen 'prompt'")
        if it and it.get("type") == "choose" and len(it.get("options") or []) != 2:
            probs.append("a 'choose' interaction needs exactly two options")
    if len(story.get("title", "")) > 70:
        probs.append("shorten the title to 60 characters")
    if len({s.get("place") for s in scenes}) > 3:
        probs.append("use at most 3 places")
    return probs + logic_problems(story) + safety.all_problems(story)


CRITIC_SYS = """You are a strict, kind children's media editor and critic for a YouTube kids channel (ages 3-12).
Score the story with YouTube's kids & family quality principles: HIGH quality = age-appropriate, kindness,
curiosity, creativity, play, real-world life skills, diversity; LOW quality = heavily promotional, encouraging
negative behaviour, deceptively educational, hard to follow, sensational or bizarre, mass-produced feeling.
Also judge: is the hook catchy in 3 seconds? Is the Hindi simple and natural to say aloud? Is there a funny
moment? Does the interaction invite the child to answer? Is the lesson shown through the story, not preached?
Is it a happy, satisfying ending? Is every fact true?
LOGIC: read it as a 5-year-old would. Does every scene follow from the one before ("so" or "but", not "and
then")? Does the hero's own choice solve the problem, and is that choice the lesson? Is anything said to happen
"again" that never happened first? Is there a gap a child would ask about ("but why did...?")?
Answer JSON: {"score": 0-10, "hook": 0-10, "simple_hindi": 0-10, "fun": 0-10, "kindness": 0-10,
"interaction": 0-10, "follow": 0-10, "logic": 0-10, "lesson_shown": 0-10,
"retell": "the story in one simple Hindi sentence, as a 5-year-old would retell it",
"gaps": ["a question a child would ask because the story skipped something"],
"problems": ["specific problem with the scene number"], "fixes": ["specific fix"]}
The overall score can be no higher than the lower of logic and lesson_shown plus 1."""


def critique(cfg: dict, story: dict, log=print) -> dict:
    from .. import llm
    slim = {k: story.get(k) for k in ("title", "moral", "end_question", "spine")}
    slim["scenes"] = [{"beat": s["beat"], "speaker": s["speaker"], "line": s["line"],
                       "interaction": s.get("interaction")} for s in story.get("scenes", [])]
    try:
        data, _, label = llm.generate(cfg, CRITIC_SYS, json.dumps(slim, ensure_ascii=False), want_json=True,
                                      log=log, role="check")
        score = float(data.get("score", 0) or 0)
        caps = [float(data[k]) for k in ("logic", "lesson_shown") if isinstance(data.get(k), (int, float))]
        if caps:  # a story that does not hang together cannot score high, however cute it is
            score = min(score, min(caps) + 1)
        gaps = [f"a child would ask: {g}" for g in (data.get("gaps") or []) if str(g).strip()][:3]
        return {"score": max(0.0, min(10.0, score)),
                "problems": ([str(p) for p in data.get("problems") or []] + gaps)[:10],
                "fixes": [str(p) for p in data.get("fixes") or []][:8], "by": label,
                "retell": str(data.get("retell") or "")[:200],
                "parts": {k: data.get(k) for k in ("hook", "simple_hindi", "fun", "kindness", "interaction", "follow",
                                                    "logic", "lesson_shown")}}
    except Exception as e:  # noqa: BLE001
        log(f"  ! kids critic unavailable ({str(e)[:120]}); rule checks only")
        return {"score": None, "problems": [], "fixes": [], "by": "rules only", "parts": {}}


def _rank(rule_probs: list[str], crit: dict) -> tuple:
    safety_n = sum(p.startswith("SAFETY") for p in rule_probs)
    return (-safety_n, -len(rule_probs), crit.get("score") if crit.get("score") is not None else 7.0)


def write(cfg: dict, idea: dict, cast_library: list[dict], log=print) -> dict:
    """Write, check, and rewrite up to max_revisions times. Returns the best version with its checks."""
    from .. import llm
    if "mock" in cfg.get("llm", {}).get("order", []):
        story = apply_settings(normalise(mock_story(idea, cast_library)), cfg)
        story["practice"] = True
        return {**story, "checks": {"rules": validate(story, cfg), "critic": {"score": 8.6, "by": "mock"},
                                    "rounds": 1}}
    sys_p = system_prompt(cfg)
    rounds = int(cfg.get("story", {}).get("max_revisions", 2)) + 1
    best, best_key, feedback, prev = None, None, None, None
    for r in range(rounds):
        log(f"Writing the kids story (version {r + 1})...")
        data, _, label = llm.generate(cfg, sys_p, user_prompt(idea, cast_library, cfg, feedback, prev),
                                      want_json=True, log=log, role="write")
        story = apply_settings(normalise(data), cfg)
        probs = validate(story, cfg)
        crit = critique(cfg, story, log) if not any(p.startswith("SAFETY") for p in probs) else {"score": 0, "problems": []}
        key = _rank(probs, crit)
        log(f"  version {r + 1} by {label}: {len(probs)} rule problems, critic score {crit.get('score')}")
        if best is None or key > best_key:
            best, best_key = {**story, "checks": {"rules": probs, "critic": crit, "rounds": r + 1}}, key
        good = (not probs and (crit.get("score") is None
                               or crit["score"] >= float(cfg.get("story", {}).get("min_score", 7.5))))
        if good:
            break
        feedback = probs + crit.get("problems", []) + crit.get("fixes", [])
        prev = {k: v for k, v in story.items() if k != "checks"}
    if any(p.startswith("SAFETY") for p in best["checks"]["rules"]):
        raise ValueError("The kids story kept failing the safety rules: " + "; ".join(best["checks"]["rules"][:3]))
    return best


# ---------------------------------------------------------------- offline story for tests and the mock mode
def mock_story(idea: dict, cast_library: list[dict] | None = None) -> dict:
    """Practice runs use hand-written sample stories (8 very different ones) instead of the AI."""
    from .samples import pick
    story = pick(idea)
    if idea and idea.get("topic") and idea.get("source") == "your idea":
        story["title"] = f"{idea['topic']}"[:60]
    return story
