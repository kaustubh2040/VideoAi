"""The young adult story writer: one original, gripping 60-75 second Hindi story, planned like a short film,
checked by rules and a strict editor, and rewritten until it is good.

Shape: hook (first 2 seconds) -> world -> stakes -> rising (each line raises a question) -> turn (it goes wrong)
-> twist (a fair surprise, planted earlier as a clue) -> climax (the hero's own choice) -> payoff -> last line
that loops back to the hook, so people rewatch and comment.
"""
from __future__ import annotations

import json
import re

BEATS = ["hook", "world", "stakes", "rising", "turn", "twist", "climax", "payoff", "last_line"]
DELIVERIES = ["calm", "tense", "whisper", "dramatic", "reveal", "warm", "fast"]
MOODS = ["tense", "mystery", "epic", "emotional", "inspiring", "calm"]

# YouTube advertiser-friendly and community rules: stories may have danger and suspense, told with taste
UNSAFE = [
    # graphic violence and gore
    "खून से लथपथ", "लाश", "कटा हुआ", "सिर काट", "गला काट", "चाकू घोंप", "गोली मार", "हत्या कर", "बलात्कार",
    "gore", "blood-soaked", "corpse", "decapitat", "stabbed", "shot dead", "murdered",
    # sexual content
    "नंगा", "नग्न", "सेक्स", "अश्लील", "nude", "naked", "sex",
    # self-harm, drugs, hate
    "आत्महत्या", "ख़ुदकुशी", "खुदकुशी", "suicide", "self-harm", "ड्रग्स", "नशे का इंजेक्शन", "cocaine", "heroin",
]
# famous characters and stories the channel must not copy (originality, copyright)
NOT_ORIGINAL = ["हैरी पॉटर", "harry potter", "बाहुबली", "baahubali", "शर्लक", "sherlock", "बैटमैन", "batman",
                "स्पाइडर", "spider-man", "spiderman", "एवेंजर", "avengers", "कृष", "krrish", "शक्तिमान", "shaktimaan",
                "स्ट्रेंजर थिंग्स", "stranger things", "मनी हाइस्ट", "money heist", "तुम्बाड", "tumbbad", "स्त्री 2",
                "dark netflix", "squid game", "स्क्विड गेम", "naruto", "pokemon", "पोकेमॉन"]
OPENING_FILLER = ["नमस्ते दोस्तों", "दोस्तों", "आज हम", "आज मैं आपको", "इस वीडियो में", "वीडियो को लाइक"]


def system_prompt(cfg: dict) -> str:
    st, ch = cfg.get("story", {}), cfg.get("channel", {})
    target = int(st.get("target_seconds", 68))
    words = round(target * float(st.get("words_per_second", 2.35)))
    n = int(st.get("scenes", 10))
    return f"""You are one of India's best short-film writers and Hindi storytellers. You write ONE story for a
Hindi YouTube Shorts channel watched by young men and women aged 18 to 24. One storyteller narrates it over
cinematic, realistic pictures. The viewer must stop scrolling in the first 2 seconds and watch to the last word.

ORIGINAL, 100%: invent everything. Never copy or retell a film, web series, book, anime, game or viral story;
no famous characters, no real celebrities, no real crimes, real disasters or real people's tragedies, no brands.

LANGUAGE: natural spoken Hindi (Devanagari), exactly how a gifted storyteller talks to friends at night:
everyday Hindustani words, short sentences, present tense in action ("वो दरवाज़ा खोलता है..."), sound and
silence. A few English words young people really say (phone, signal, plan, sorry, battery) are fine when
natural; write them in Devanagari. Never textbook Hindi, never news-reader Hindi, no filler openings like
"दोस्तों" or "आज मैं आपको बताऊँगा", no "like and subscribe".

SHAPE ({n} scenes, one spoken narration of 1 or 2 short sentences each), beats in this order:
{', '.join(BEATS)} (use "rising" for 2 or 3 scenes in a row).
- hook: at most 10 words, a strange fact, an impossible detail or a line of danger that makes them stop.
- world: who (a name and age), where (one vivid detail you can almost smell), what they want.
- stakes: why it matters today; what they lose if they fail.
- rising: each line answers one question and opens a bigger one. Show, do not explain.
- turn: it goes wrong; the viewer holds their breath.
- twist: a reveal they did not see coming but that is FAIR: plant its clue in the world, stakes or rising scene
  and name that clue in "clue".
- climax: the hero wins (or loses) by THEIR OWN brave or clever choice, never by luck or a stranger saving them.
- payoff: the feeling lands: relief, a lump in the throat, or a grin.
- last_line: one short line that clicks back to the hook, so watching again feels new.
About {target} seconds read aloud: {words} words in total ({round(words / n)} per scene on average).

GENRE AND PLACE: the genre and setting are given. Make the place feel real and specific (local names, weather,
sounds, food, light), different from a generic city.

FOR THE PICTURES (realistic, cinematic): 1 to 3 characters, each with id (latin, lowercase), name (Hindi), age,
and look (ENGLISH, fixed for the whole story: age, gender, face, hair, skin tone, clothes, one detail). Places:
2 to 4, each with id and look (ENGLISH). Every scene has "shot" (ENGLISH: who is doing what, where, the camera:
extreme close-up, close-up, medium, wide, low angle, over the shoulder, aerial; the light and weather). Vary
the camera from scene to scene. Keep the main subject in the upper half of the vertical frame. No text, signs
or logos in pictures.

YOUTUBE SAFETY (the story must be advertiser-friendly): danger, suspense and fear are fine, told with taste.
Never: graphic violence, blood, gore, dead bodies, torture, weapons aimed at people, sexual content or nudity,
drugs, self-harm or suicide, hate, real-world medical or legal advice, dangerous stunts viewers might copy,
or a title that promises something the story does not deliver.

SCREEN TOOLS (optional, use only where the story really has them; they make it feel like a film):
- "stamp": a time-and-place line typed in the corner, Hindi, at most 5 words, like "रात 2:14 · हॉस्टल". Put one
  on the world scene and only where the time or place changes; otherwise "".
- "phone": only when a phone is part of the story (at most 2 scenes): {{"kind": "chat", "name": "who", "messages":
  [{{"from": "me" or "them", "text": "short Hindi message"}}]}} (2 to 4 messages), or {{"kind": "call", "name":
  "who"}}, or {{"kind": "notification", "name": "who", "text": "short Hindi message"}}. Never real apps or brands.
- "punch_word": on the twist scene only: the one or two words that hit hardest, exactly as spoken in that line.
- "time_jump": like "3 दिन बाद" when time jumps forward at the start of a scene; otherwise "".
- story "series": true only when the ending openly leaves a question for a Part 2; usually false.

ALSO RETURN: title (Hindi, at most 70 characters, intriguing and honest, may end with one emoji), title_en,
description (Hindi, 2 or 3 lines; say it is an original fictional story; no links), tags (8 to 12, Hindi and
English), genre, setting, logline (ENGLISH, one line), clue, music_mood ({'|'.join(MOODS)}).
Every scene: beat, narration (Hindi), delivery ({'|'.join(DELIVERIES)}), shot, characters (ids in the picture),
place (a place id), and the optional stamp, phone, punch_word, time_jump.
Answer ONLY the JSON object with keys: title, title_en, description, tags, genre, setting, logline, clue,
music_mood, series, characters, places, scenes.
Audience note: {ch.get('audience', '')}"""


def user_prompt(idea: dict, feedback: list[str] | None = None, previous: dict | None = None) -> str:
    from .topics import GENRES
    g = idea.get("genre") or "adventure"
    parts = [f"STORY IDEA: {idea['topic']}", f"GENRE: {g} ({GENRES.get(g, '')})"]
    if idea.get("setting"):
        parts.append(f"SETTING: {idea['setting']}")
    if feedback:
        parts.append("FIX THESE PROBLEMS in the new version (keep what was good):\n- " + "\n- ".join(feedback[:14]))
    if previous:
        parts.append("PREVIOUS VERSION:\n" + json.dumps(previous, ensure_ascii=False)[:9000])
    return "\n\n".join(parts)


def _words(text: str) -> list[str]:
    return [w for w in re.split(r"\s+", str(text or "").strip()) if re.search(r"[\wऀ-ॿ]", w)]


def spoken_words(story: dict) -> int:
    return sum(len(_words(s.get("narration"))) for s in story.get("scenes") or [])


def normalise(story: dict) -> dict:
    story = dict(story or {})
    chars = []
    for c in story.get("characters") or []:
        if isinstance(c, dict) and c.get("id"):
            cid = re.sub(r"[^a-z0-9_]", "", str(c["id"]).lower())[:24] or f"c{len(chars)}"
            chars.append({"id": cid, "name": str(c.get("name") or cid), "age": str(c.get("age") or ""),
                          "look": str(c.get("look") or "")[:400]})
    story["characters"] = chars[:3]
    ids = {c["id"] for c in chars}
    places = []
    for p in story.get("places") or []:
        if isinstance(p, dict) and p.get("id"):
            pid = re.sub(r"[^a-z0-9_]", "", str(p["id"]).lower())[:24] or f"p{len(places)}"
            places.append({"id": pid, "look": str(p.get("look") or pid)[:400]})
    story["places"] = places[:4] or [{"id": "place", "look": str(story.get("setting") or "a quiet Indian town at dusk")}]
    pids = [p["id"] for p in story["places"]]
    scenes = []
    for k, s in enumerate(story.get("scenes") or []):
        if not isinstance(s, dict):
            continue
        scenes.append({
            "beat": s.get("beat") if s.get("beat") in BEATS else (BEATS[min(k, len(BEATS) - 1)]),
            "narration": re.sub(r"\s+", " ", str(s.get("narration") or "")).strip(),
            "delivery": s.get("delivery") if s.get("delivery") in DELIVERIES else "calm",
            "shot": str(s.get("shot") or "")[:500],
            "characters": [c for c in (s.get("characters") or []) if c in ids][:3],
            "place": s.get("place") if s.get("place") in pids else (scenes[-1]["place"] if scenes else pids[0]),
            **screen_tools(s)})
    story["scenes"] = scenes
    story["series"] = story.get("series") is True
    story["tags"] = [str(t) for t in (story.get("tags") or [])][:14]
    for k in ("title", "title_en", "description", "genre", "setting", "logline", "clue"):
        story[k] = str(story.get(k) or "").strip()
    story["music_mood"] = story.get("music_mood") if story.get("music_mood") in MOODS else "mystery"
    return story


def _short(x, n: int) -> str:
    return re.sub(r"\s+", " ", str(x or "")).strip()[:n]


def screen_tools(s: dict) -> dict:
    """v5.0 optional per-scene screen tools, cleaned (bad shapes are dropped, never fatal)."""
    out = {}
    if _short(s.get("stamp"), 40):
        out["stamp"] = _short(s.get("stamp"), 40)
    if _short(s.get("time_jump"), 24):
        out["time_jump"] = _short(s.get("time_jump"), 24)
    if _short(s.get("punch_word"), 20) and len(_short(s.get("punch_word"), 20).split()) <= 2:
        out["punch_word"] = _short(s.get("punch_word"), 20)
    ph = s.get("phone")
    if isinstance(ph, dict) and ph.get("kind") in ("chat", "call", "notification"):
        p = {"kind": ph["kind"], "name": _short(ph.get("name"), 24)}
        if ph["kind"] == "chat":
            p["messages"] = [{"from": "me" if str(m.get("from")).lower() == "me" else "them",
                              "text": _short(m.get("text"), 40)}
                             for m in (ph.get("messages") or []) if isinstance(m, dict) and _short(m.get("text"), 40)][:4]
            if not p["messages"]:
                return out
        if ph["kind"] == "notification":
            p["text"] = _short(ph.get("text"), 40)
        out["phone"] = p
    return out


def safety_problems(story: dict) -> list[str]:
    text = " ".join([story.get("title", ""), story.get("description", ""), " ".join(story.get("tags", []))]
                    + [f"{s.get('narration', '')} {s.get('shot', '')} {s.get('stamp', '')} {s.get('punch_word', '')} "
                       + json.dumps(s.get("phone") or {}, ensure_ascii=False) for s in story.get("scenes", [])]).lower()
    text = " " + re.sub(r"[^\wऀ-ॿ-]+", " ", text) + " "  # whole words only: "तलाश" (search) is not "लाश"
    probs = [f"SAFETY: remove '{w}' (YouTube advertiser-friendly rules); keep the danger without showing it"
             for w in UNSAFE if " " + w.lower() in text]
    probs += [f"ORIGINALITY: '{w}' is someone else's story or character; invent your own"
              for w in NOT_ORIGINAL if " " + w.lower() in text]
    return probs


def validate(story: dict, cfg: dict) -> list[str]:
    """Rule checks, no AI call. Every problem is phrased as a fix the writer can make."""
    probs = []
    st = cfg.get("story", {})
    scenes = story.get("scenes") or []
    want = int(st.get("scenes", 10))
    practice = bool(story.get("practice"))
    if not (want - 1 <= len(scenes) <= want + 2):
        probs.append(f"write {want - 1} to {want + 2} scenes (now {len(scenes)})")
    pace = float(st.get("words_per_second", 2.35))
    words = spoken_words(story)
    secs = words / pace
    goal = round(float(st.get("target_seconds", 68)) * pace)
    if not practice and secs < float(st.get("min_seconds", 58)):
        probs.append(f"story too short ({words} words, about {secs:.0f} s); add tension and detail to reach {goal} words")
    if not practice and secs > float(st.get("max_seconds", 78)):
        probs.append(f"story too long ({words} words, about {secs:.0f} s); cut to about {goal} words")
    for k, s in enumerate(scenes, 1):
        n = len(_words(s.get("narration")))
        if n == 0:
            probs.append(f"scene {k} has no narration")
        elif n > 28:
            probs.append(f"scene {k} has {n} words; split it or cut to 24 or fewer")
        if not re.search(r"[ऀ-ॿ]", s.get("narration", "")):
            probs.append(f"scene {k} narration must be Hindi in Devanagari")
        if len(s.get("shot", "")) < 25:
            probs.append(f"scene {k} needs a clear English 'shot' (who, doing what, where, which camera angle)")
    if scenes:
        if len(_words(scenes[0].get("narration"))) > 12:
            probs.append("the hook (scene 1) must be 10 words or fewer")
        first = scenes[0].get("narration", "")
        if any(f in first for f in OPENING_FILLER):
            probs.append("start with the story itself, not 'दोस्तों' or 'आज मैं आपको...'")
        beats = [s.get("beat") for s in scenes]
        for b in ("turn", "twist", "climax"):
            if b not in beats:
                probs.append(f"add the '{b}' beat")
        if "twist" in beats and not story.get("clue"):
            probs.append("plant the twist's clue in an early scene and name it in 'clue'")
        shots = [s.get("shot", "").lower() for s in scenes]
        angles = {a for a in ("extreme close", "close-up", "close up", "medium", "wide", "low angle", "aerial",
                              "over the shoulder", "high angle") for sh in shots if a in sh}
        if len(angles) < 3:
            probs.append("vary the camera in 'shot' (close-up, wide, low angle, over the shoulder, aerial)")
    if not story.get("characters"):
        probs.append("add 1 to 3 characters with an English 'look'")
    for c in story.get("characters") or []:
        if len(c.get("look", "")) < 25:
            probs.append(f"give character '{c['id']}' a detailed English look (age, face, hair, clothes)")
    if len(story.get("title", "")) > 75:
        probs.append("shorten the title to 70 characters")
    if "काल्पनिक" not in story.get("description", "") and "fiction" not in story.get("description", "").lower():
        probs.append("say in the description that this is an original fictional story (काल्पनिक कहानी)")
    return probs + safety_problems(story)


CRITIC_SYS = """You are the toughest story editor of a Hindi YouTube Shorts channel for 18-24 year-olds, and you
also check YouTube's rules. Read the story as a 22-year-old scrolling at night.
Judge: does the hook stop the scroll in 2 seconds? Would they watch to the end? Is each scene caused by the one
before? Is the twist a real surprise AND fair (its clue planted earlier)? Does the hero win by their own choice?
Does the ending land with feeling? Is the Hindi natural and spoken, like a real storyteller, not bookish? Is it
truly original (not a known film, series or viral story)? Is it advertiser-friendly (no gore, sex, drugs,
self-harm, hate, misleading title)?
Answer JSON: {"score": 0-10, "hook": 0-10, "watch_to_end": 0-10, "logic": 0-10, "twist": 0-10, "emotion": 0-10,
"natural_hindi": 0-10, "original": 0-10, "safe": 0-10, "problems": ["specific problem with the scene number"],
"fixes": ["specific fix"]}
The overall score can be no higher than the lowest of logic, original and safe, plus 1."""


def critique(cfg: dict, story: dict, log=print) -> dict:
    from .. import llm
    slim = {k: story.get(k) for k in ("title", "genre", "setting", "logline", "clue")}
    slim["scenes"] = [{"beat": s["beat"], "narration": s["narration"]} for s in story.get("scenes", [])]
    try:
        data, _, label = llm.generate(cfg, CRITIC_SYS, json.dumps(slim, ensure_ascii=False), want_json=True,
                                      log=log, role="check")
        score = float(data.get("score", 0) or 0)
        caps = [float(data[k]) for k in ("logic", "original", "safe") if isinstance(data.get(k), (int, float))]
        if caps:
            score = min(score, min(caps) + 1)
        return {"score": max(0.0, min(10.0, score)), "problems": [str(p) for p in data.get("problems") or []][:10],
                "fixes": [str(p) for p in data.get("fixes") or []][:8], "by": label,
                "parts": {k: data.get(k) for k in ("hook", "watch_to_end", "logic", "twist", "emotion",
                                                    "natural_hindi", "original", "safe")}}
    except Exception as e:  # noqa: BLE001
        log(f"  ! story editor unavailable ({str(e)[:120]}); rule checks only")
        return {"score": None, "problems": [], "fixes": [], "by": "rules only", "parts": {}}


def _rank(rule_probs: list[str], crit: dict) -> tuple:
    hard = sum(p.startswith(("SAFETY", "ORIGINALITY")) for p in rule_probs)
    return (-hard, -len(rule_probs), crit.get("score") if crit.get("score") is not None else 7.0)


def write(cfg: dict, idea: dict, log=print) -> dict:
    """Write, check, and rewrite up to max_revisions times. Returns the best version with its checks."""
    from .. import llm
    if "mock" in cfg.get("llm", {}).get("order", []):
        from .samples import pick
        story = normalise(pick(idea))
        story["practice"] = True
        return {**story, "checks": {"rules": validate(story, cfg), "critic": {"score": 8.8, "by": "mock"}, "rounds": 1}}
    sys_p = system_prompt(cfg)
    rounds = int(cfg.get("story", {}).get("max_revisions", 2)) + 1
    best, best_key, feedback, prev = None, None, None, None
    for r in range(rounds):
        log(f"Writing the story (version {r + 1})...")
        data, _, label = llm.generate(cfg, sys_p, user_prompt(idea, feedback, prev), want_json=True, log=log,
                                      role="write")
        story = normalise(data)
        probs = validate(story, cfg)
        hard = any(p.startswith(("SAFETY", "ORIGINALITY")) for p in probs)
        crit = critique(cfg, story, log) if not hard else {"score": 0, "problems": []}
        key = _rank(probs, crit)
        log(f"  version {r + 1} by {label}: {len(probs)} rule problems, editor score {crit.get('score')}")
        if best is None or key > best_key:
            best, best_key = {**story, "checks": {"rules": probs, "critic": crit, "rounds": r + 1}}, key
        if not probs and (crit.get("score") is None or crit["score"] >= float(cfg.get("story", {}).get("min_score", 8))):
            break
        feedback = probs + crit.get("problems", []) + crit.get("fixes", [])
        prev = {k: v for k, v in story.items() if k != "checks"}
    if any(p.startswith(("SAFETY", "ORIGINALITY")) for p in best["checks"]["rules"]):
        raise ValueError("The story kept failing the safety or originality rules: " + "; ".join(best["checks"]["rules"][:3]))
    return best
