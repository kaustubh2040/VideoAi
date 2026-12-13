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

BEATS = ["hook", "meet", "problem", "try", "ask", "twist", "solve", "celebrate", "moral", "goodbye"]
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


def _asset_ids() -> list[str]:
    from .assets import CATALOG
    return sorted(CATALOG)


def system_prompt(cfg: dict) -> str:
    ch, story = cfg.get("channel", {}), cfg.get("story", {})
    band = ch.get("age_band", "4-8")
    return f"""You are a loved children's storyteller and animation writer for a Hindi YouTube Shorts channel
for kids aged 3 to 12 (watching with parents). You write ONE short animated story as JSON.

LANGUAGE: very simple, warm, spoken Hindi (Devanagari) like a grandmother or a favourite teacher talks. Short
sentences. No hard Sanskrit or Urdu words, no English except common words kids use (टीचर, बॉल, स्कूल).
{AGE.get(band, AGE['4-8'])}

STORY SHAPE: exactly {story.get('scenes', 10)} scenes, one spoken line each, in this order of beats:
{', '.join(BEATS)}.
- hook: at most 8 words, a surprise, a funny sound or a question (no "नमस्ते बच्चों" opening).
- meet: introduce the hero with a name kids remember (गोलू खरगोश, चिंकी चिड़िया, मोनू बंदर).
- problem: what the hero wants or what went wrong.
- try: the first try fails in a FUNNY way (never painful).
- ask: talk to the child directly and ask them (an "interaction", see below). The line ends with the question.
- twist: a helper, a smart idea, or a surprise.
- solve: the problem is solved by kindness, thinking, teamwork or patience.
- celebrate: joy, dancing, a happy sound.
- moral: one short line starting with "सीख:" that says the lesson kindly (no lecturing).
- goodbye: a cheerful question to the child that links back to the hook so the story loops.
About {story.get('target_seconds', 55)} seconds when read slowly: {round(story.get('target_seconds', 55) * story.get('words_per_second', 1.9))} words in total.

CHARACTERS: 1 to 3 characters (plus the narrator). Reuse a character from the CAST LIBRARY when it fits, with
the same id, name and look, so the channel has friends kids recognise. Each new character needs:
 id (latin, lowercase), name (Hindi), kind ({'|'.join(KINDS)}), size ({'|'.join(SIZES)}),
 voice ({'|'.join(VOICE_PRESETS)}), look (ENGLISH: species, colours, one clothing item or accessory; cute,
 friendly, round shapes; no text; e.g. "a small fluffy white bunny with pink ears and a tiny red scarf").
PLACES: 1 to 3 places with id and look (ENGLISH, bright and cheerful, e.g. "a sunny green forest clearing with
mushrooms and flowers"). Re-use a place across scenes; change place at most twice.

EVERY SCENE:
 place (a place id), speaker ("narrator" or a character id), line (Hindi), mood ({'|'.join(MOODS)}),
 on_stage: list of characters visible, each {{"id", "pos": left|center|right, "action": one of
 {'|'.join(ACTIONS)}, "face": left|right}} (the speaker must be on stage unless the narrator speaks),
 fx: 0 to 2 effect ids from this list that match the moment: {', '.join(_asset_ids())},
 interaction: null, except in the "ask" scene (and optionally one more), where it is
 {{"type": {'|'.join(INTERACTIONS)}, "prompt": "short Hindi question shown on screen",
   "options": ["A", "B"] (only for choose), "answer": "short Hindi answer shown after the pause",
   "reveal": "one short Hindi line spoken after the pause", "count": number (only for count),
   "target": character id (only for find)}}.
 Types: {json.dumps(INTERACTIONS, ensure_ascii=False)}

KIDS QUALITY RULES (YouTube kids & family quality principles):
- Show kindness, curiosity, sharing, honesty, courage, healthy habits, respect for nature and family.
- Never scary, violent, sad endings, death, monsters, weapons, dangerous acts a child could copy, rude names,
  bullying, unhealthy food as a daily habit, ads, brands, "subscribe", or famous cartoon characters.
- Not "deceptively educational": facts must be true and simple. Not sensational or bizarre.
- A clear story kids can follow, with feelings, a funny moment, and a happy ending.

ALSO RETURN: title (Hindi, <= 60 characters, catchy, no clickbait, may end with 1 emoji), title_en,
description (Hindi, 2-3 lines, mention the lesson; no links), tags (8-12, Hindi and English), moral (the lesson),
end_question (same as the goodbye line's question), age_band, format.
Answer ONLY the JSON object with keys: title, title_en, description, tags, format, age_band, moral,
end_question, cast, places, scenes."""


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
    story["cast"] = cast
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
        scenes.append({"beat": s.get("beat") if s.get("beat") in BEATS else (BEATS[k] if k < len(BEATS) else "solve"),
                       "place": place, "speaker": speaker, "line": str(s.get("line") or "").strip(),
                       "mood": s.get("mood") if s.get("mood") in MOODS else "happy", "on_stage": stage,
                       "fx": [f for f in (s.get("fx") or []) if f in assets][:2], "interaction": it})
    story["scenes"] = scenes
    story["tags"] = [str(t) for t in (story.get("tags") or [])][:14]
    for k in ("title", "title_en", "description", "moral", "end_question"):
        story[k] = str(story.get(k) or "").strip()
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
    if not (want - 1 <= len(scenes) <= want + 2):
        probs.append(f"write exactly {want} scenes (now {len(scenes)})")
    if not story.get("cast"):
        probs.append("add 1 to 3 characters in 'cast'")
    for c in story.get("cast") or []:
        if len(c.get("look", "")) < 15:
            probs.append(f"give character '{c['id']}' a clear English 'look' (species, colours, one accessory)")
    wps = float(st.get("words_per_second", 1.9))
    words = spoken_words(story)
    secs = words / wps
    if secs < float(st.get("min_seconds", 35)):
        probs.append(f"story too short ({words} words, about {secs:.0f}s); add warmth and detail to reach "
                     f"{round(float(st.get('target_seconds', 55)) * wps)} words")
    if secs > float(st.get("max_seconds", 80)):
        probs.append(f"story too long ({words} words, about {secs:.0f}s); cut to about "
                     f"{round(float(st.get('target_seconds', 55)) * wps)} words")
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
        if not any(s.get("interaction") for s in scenes):
            probs.append("add an interaction in the 'ask' scene (guess, count, repeat, choose, find or sound)")
        if not any("सीख" in (s.get("line") or "") for s in scenes) and not story.get("moral"):
            probs.append("add the lesson: one short line starting with 'सीख:'")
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
    return probs + safety.all_problems(story)


CRITIC_SYS = """You are a strict, kind children's media editor and critic for a YouTube kids channel (ages 3-12).
Score the story with YouTube's kids & family quality principles: HIGH quality = age-appropriate, kindness,
curiosity, creativity, play, real-world life skills, diversity; LOW quality = heavily promotional, encouraging
negative behaviour, deceptively educational, hard to follow, sensational or bizarre, mass-produced feeling.
Also judge: is the hook catchy in 3 seconds? Is the Hindi simple and natural to say aloud? Is there a funny
moment? Does the interaction invite the child to answer? Is the lesson shown through the story, not preached?
Is it a happy, satisfying ending? Is every fact true?
Answer JSON: {"score": 0-10, "hook": 0-10, "simple_hindi": 0-10, "fun": 0-10, "kindness": 0-10,
"interaction": 0-10, "follow": 0-10, "problems": ["specific problem with the scene number"],
"fixes": ["specific fix"]}"""


def critique(cfg: dict, story: dict, log=print) -> dict:
    from .. import llm
    slim = {k: story.get(k) for k in ("title", "moral", "end_question")}
    slim["scenes"] = [{"beat": s["beat"], "speaker": s["speaker"], "line": s["line"],
                       "interaction": s.get("interaction")} for s in story.get("scenes", [])]
    try:
        data, _, label = llm.generate(cfg, CRITIC_SYS, json.dumps(slim, ensure_ascii=False), want_json=True,
                                      log=log, role="check")
        score = float(data.get("score", 0) or 0)
        return {"score": max(0.0, min(10.0, score)), "problems": [str(p) for p in data.get("problems") or []][:8],
                "fixes": [str(p) for p in data.get("fixes") or []][:8], "by": label,
                "parts": {k: data.get(k) for k in ("hook", "simple_hindi", "fun", "kindness", "interaction", "follow")}}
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
        story = normalise(mock_story(idea, cast_library))
        return {**story, "checks": {"rules": validate(story, cfg), "critic": {"score": 8.6, "by": "mock"},
                                    "rounds": 1}}
    sys_p = system_prompt(cfg)
    rounds = int(cfg.get("story", {}).get("max_revisions", 2)) + 1
    best, best_key, feedback, prev = None, None, None, None
    for r in range(rounds):
        log(f"Writing the kids story (version {r + 1})...")
        data, _, label = llm.generate(cfg, sys_p, user_prompt(idea, cast_library, cfg, feedback, prev),
                                      want_json=True, log=log, role="write")
        story = normalise(data)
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
    topic = idea.get("topic", "गोलू और चाँद")
    return {
        "title": f"{topic} 🐰"[:60], "title_en": "Golu the bunny and the kind idea", "format": idea.get("format", "fable"),
        "age_band": "4-8", "moral": "मिलकर काम करें तो हर मुश्किल आसान हो जाती है।",
        "end_question": "तुम्हारा सबसे अच्छा दोस्त कौन है?",
        "description": "गोलू खरगोश और टिम्मी कछुए की प्यारी कहानी। सीख: मिलकर काम करें तो हर मुश्किल आसान।",
        "tags": ["बच्चों की कहानी", "hindi kids story", "kahani", "moral story", "cartoon", "गोलू खरगोश"],
        "cast": [
            {"id": "golu", "name": "गोलू खरगोश", "kind": "animal", "size": "medium", "voice": "small_animal",
             "look": "a small fluffy white bunny with long pink ears and a tiny red scarf"},
            {"id": "timmy", "name": "टिम्मी कछुआ", "kind": "animal", "size": "medium", "voice": "big_animal",
             "look": "a friendly green turtle with a round brown shell and small round glasses"},
        ],
        "places": [{"id": "forest", "look": "a sunny green forest clearing with mushrooms and flowers"},
                   {"id": "river", "look": "a bright blue river bank with stones and tall grass under a blue sky"}],
        "scenes": [
            {"beat": "hook", "place": "forest", "speaker": "narrator", "line": "अरे! पेड़ पर लाल-लाल सेब?", "mood": "surprised",
             "on_stage": [{"id": "golu", "pos": "center", "action": "peek", "face": "right"}], "fx": ["surprise_marks", "apple_drop"]},
            {"beat": "meet", "place": "forest", "speaker": "golu", "line": "मैं हूँ गोलू! मुझे मीठे सेब बहुत पसंद हैं।",
             "mood": "happy", "on_stage": [{"id": "golu", "pos": "center", "action": "hop", "face": "right"}], "fx": ["hearts"]},
            {"beat": "problem", "place": "forest", "speaker": "narrator", "line": "पर सेब तो बहुत ऊँची डाल पर लटका था।",
             "mood": "curious", "on_stage": [{"id": "golu", "pos": "center", "action": "think", "face": "left"}], "fx": ["question_bounce"]},
            {"beat": "try", "place": "forest", "speaker": "golu", "line": "मैं उछलूँगा! एक, दो, तीन... धप्प!",
             "mood": "funny", "on_stage": [{"id": "golu", "pos": "center", "action": "jump", "face": "right"}], "fx": ["dizzy_stars"]},
            {"beat": "ask", "place": "forest", "speaker": "narrator", "line": "बच्चों, बताओ, गोलू अब क्या करे?", "mood": "curious",
             "on_stage": [{"id": "golu", "pos": "center", "action": "think", "face": "right"}], "fx": ["think_cloud"],
             "interaction": {"type": "choose", "prompt": "गोलू क्या करे?", "options": ["रोने लगे 😢", "दोस्त को बुलाए 🐢"],
                             "answer": "दोस्त को बुलाए!", "reveal": "हाँ! सही जवाब, दोस्त को बुलाओ!"}},
            {"beat": "twist", "place": "forest", "speaker": "timmy", "line": "गोलू, मैं हूँ ना! मेरी पीठ पर चढ़ जाओ।", "mood": "brave",
             "on_stage": [{"id": "golu", "pos": "left", "action": "idle", "face": "right"},
                          {"id": "timmy", "pos": "right", "action": "walk_in", "face": "left"}], "fx": ["idea_bulb"]},
            {"beat": "solve", "place": "forest", "speaker": "narrator", "line": "गोलू चढ़ा, हाथ बढ़ाया, और सेब मिल गया!", "mood": "excited",
             "on_stage": [{"id": "golu", "pos": "left", "action": "jump", "face": "right"},
                          {"id": "timmy", "pos": "right", "action": "nod", "face": "left"}], "fx": ["sparkle"]},
            {"beat": "celebrate", "place": "river", "speaker": "golu", "line": "आधा तुम्हारा, आधा मेरा! चलो नाचें!", "mood": "happy",
             "on_stage": [{"id": "golu", "pos": "left", "action": "dance", "face": "right"},
                          {"id": "timmy", "pos": "right", "action": "dance", "face": "left"}], "fx": ["confetti", "music_notes"]},
            {"beat": "moral", "place": "river", "speaker": "narrator", "line": "सीख: मिलकर काम करें तो हर मुश्किल आसान!", "mood": "proud",
             "on_stage": [{"id": "golu", "pos": "left", "action": "wave", "face": "right"},
                          {"id": "timmy", "pos": "right", "action": "wave", "face": "left"}], "fx": ["star_burst"],
             "interaction": None},
            {"beat": "goodbye", "place": "river", "speaker": "timmy", "line": "और तुम किसके साथ सेब बाँटोगे?", "mood": "happy",
             "on_stage": [{"id": "golu", "pos": "left", "action": "bounce", "face": "right"},
                          {"id": "timmy", "pos": "right", "action": "wave", "face": "left"}], "fx": ["hearts"]},
        ],
    }
