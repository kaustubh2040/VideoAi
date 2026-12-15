"""v3.9 YouTube-ready layer.

Rules from YouTube's own pages (see docs/YOUTUBE_READINESS_RESEARCH.md), turned into prompt text for the
writer and editor plus cheap, deterministic checks. Nothing here calls a model, so it costs no free quota.

- ad_safety_problems: gore, graphic death and profanity that cost ads (advertiser-friendly guidelines)
- channel_patterns / variety_problems / avoid_block: the channel must not look like one repeated template
  ("inauthentic content" is judged on the channel as a whole)
- structure_problems: retention beats and the channel's own takeaway (value and commentary)
- readiness / write_report: one score and checklist per video before upload
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

# ---------------------------------------------------------------- prompt text
WRITER_RULES = """
YOUTUBE-READY RULES (monetisation, retention, originality):
- Retention beats: scene 1 states the specific surprising claim; by scene 2-3 open a question the viewer needs
  answered (the open loop); around the middle the story really turns (something happens that changes what we
  thought; never announce a twist with a stock line such as 'असली कहानी यहाँ से शुरू होती है' and then move on);
  pay off the hook near the end; the last line closes the story (what finally happened or what it changed); it may
  echo a word of the hook when that sounds natural.
- Value: write "takeaway", the channel's own one-line insight (why this still matters, or what most people get
  wrong). Speak it only when it is the natural last beat of this story, in the narrator's own simple words, never
  as a lecture or a moral; otherwise it goes in the description.
- Titles: give "title_options", three different honest titles under 60 characters (a question, a bold specific
  claim, a name + stakes). Each must be fully paid off by the video. No ALL CAPS, no emoji spam, no profanity,
  no 'SHOCKING'/'you won't believe'.
- Advertiser-friendly: show war as strategy, movement, faces of resolve and aftermath without gore. Never describe
  or show blood, wounds, corpses, severed body parts, executions or torture; say 'वह शहीद हुए' / 'he was killed'
  plainly and move on. Never blame a religion, caste or community for what a ruler or army did; name the ruler or
  army. No shock for its own sake, no fake 'real footage' claims.
- Originality: a distinct storyline and angle for this video; do not reuse the openings or title patterns of
  recent videos listed below.
- v4.0 EVIDENCE: for every scene write "evidence": the research-note sentence this line is based on, copied word
  for word from the notes (English is fine), or "" for pure scene-setting with no fact in it. A number, amount,
  currency, clock time or daily habit ('रोज़ सुबह', 'हर रात', 'नौ बजे') with no note behind it is invented:
  cut it. Use the currency, units and titles of that period and place (Vijayanagara: वराह/हूण/पगोडा, not टका).
  Evidence is a safety net, not a reason to pack the script with figures: keep at most 3 numbers in the whole video.
- v4.0 NAME THE WITNESS: when the notes name an eyewitness, inscription or chronicle (e.g. Domingo Paes, 1520),
  name it once, woven into a story sentence ('पुर्तगाली यात्री डोमिंगो पेस ने देखा कि...'), never as a separate
  sentence that stops the story; or put it in an info_card and the description. 'A day in the life' / daily routine / '24 hours' stories are allowed ONLY when such a first-hand
  account exists, and must follow it; never fill a timetable with guessed hours.
- v4.0 FOLKLORE: figures known mostly from folk tales (e.g. तेनाली राम) are framed as such in the same sentence
  ('किस्सों वाले तेनाली राम', 'कहा जाता है').
- v4.0 REAL PHOTO: if a real place, monument, artefact, inscription or historical painting from the story
  still exists, mark at most ONE scene visual="archival" with "archival_query": 3-6 English words naming it
  exactly (e.g. 'Vittala Temple stone chariot Hampi'); the studio fetches a free licensed photo for it.
- v4.0 "title_en": an honest English version of the title (under 60 characters) and "description_en": one English
  sentence, for viewers searching in English.
"""

CRITIC_RULES = """
Also score, out of 10: "retention" (open loop by scene 3, mid-video twist, payoff, loop or question ending) and
"value" (does the viewer learn something specific, and is the channel's own takeaway insightful, not generic).
Rate "ad_safety" for YouTube ads: "full" (non-graphic, respectful), "limited" (graphic description of injury or
death, shock focus, mild profanity, a community blamed) or "none" (gore, executions or torture shown, strong
profanity). Anything but "full" is a problem: name the exact line and how to rewrite it.
Compare with the channel's recent titles: if this video's title or opening reads like one of them, treat it as an
originality problem."""

IMAGE_SAFETY = ("No blood, no wounds, no gore, no corpses or dead bodies, no severed body parts, no execution or "
                "torture; battles show movement, smoke and resolve, never injuries.")

# v4.0: the uploaded test video had a Gothic church window in a Vijayanagara court and Roman-looking helmets
PERIOD_GUARD = ("Architecture, armour and clothing strictly of that region and century: Indian courts have carved "
                "stone pillars and mandapas, never Gothic pointed church windows, European cathedrals or Roman/"
                "medieval-European helmets (only Europeans in the story wear European dress). Natural human eyes, "
                "hands and faces.")

IMAGE_CHECK = ("(6) graphic violence that costs YouTube ads: blood, open wounds, gore, corpses or dead bodies, "
               "severed body parts, an execution, hanging or torture; "
               "(7) architecture or armour from the wrong region or century (e.g. Gothic church windows or "
               "European helmets in an Indian court); (8) unnatural eyes (glowing, mismatched or golden irises), "
               "extra fingers or a melted face.")

# ---------------------------------------------------------------- ad safety
_GORE_IMAGE = re.compile(
    r"\b(blood|bloody|bloodied|bleeding|gore|gory|corpses?|dead bod(?:y|ies)|severed|decapitat\w*|behead\w*|"
    r"dismember\w*|mutilat\w*|impale\w*|tortur\w*|executions?|executed|hanged|hanging bod(?:y|ies)|guts|"
    r"entrails|open wounds?|bloody wounds?|slaughter\w*|massacred?|carnage|skulls? pile)\b", re.I)
_GORE_SPOKEN_EN = re.compile(
    r"\b(gore|gory|guts|entrails|corpses|dismember\w*|mutilat\w*|decapitat\w*|severed|pools? of blood|"
    r"covered in blood|soaked in blood|rivers? of blood)\b", re.I)
_GORE_SPOKEN_HI = ["खून से लथपथ", "लहूलुहान", "लाशों के ढेर", "लाशों से", "खून की नदि", "टुकड़े-टुकड़े",
                   "टुकड़े टुकड़े", "अंतड़ि", "कटे हुए सिर", "कटे सिर", "रक्तरंजित"]
_PROFANITY = re.compile(r"\b(fuck\w*|shit\w*|bitch\w*|bastard\w*|motherf\w*|chutiya\w*|madarchod\w*|"
                        r"behenchod\w*|bhosd\w*)\b", re.I)
_PROFANITY_HI = ["चूतिया", "मादरचोद", "बहनचोद", "भोसड़", "गांडू", "हरामज़ादे", "हरामजादे"]


def _hits_hi(text: str, words: list[str]) -> list[str]:
    return [w for w in words if w in (text or "")]


def ad_safety_problems(plan: dict) -> list[str]:
    """Clear words that limit or remove ads. A factual 'he was killed' passes; gore does not."""
    out = []
    for field in ("title", "hook_overlay", "description", "pinned_comment"):
        text = str(plan.get(field) or "")
        # words people read: gore only; a factual 'executed' or 'killed' in a history title is fine
        bad = [m.group(0) for m in _GORE_SPOKEN_EN.finditer(text)] + _hits_hi(text, _GORE_SPOKEN_HI)
        bad += [m.group(0) for m in _PROFANITY.finditer(text)] + _hits_hi(text, _PROFANITY_HI)
        if bad:
            out.append(f"AD-SAFETY: {field} contains '{bad[0]}' (limits ads); rewrite without it")
    for opt in plan.get("title_options") or []:
        if isinstance(opt, str) and (_PROFANITY.search(opt) or _hits_hi(opt, _PROFANITY_HI)
                                     or _GORE_SPOKEN_EN.search(opt) or _hits_hi(opt, _GORE_SPOKEN_HI)):
            out.append(f"AD-SAFETY: title option '{opt[:50]}' uses graphic or profane words")
    for i, s in enumerate(plan.get("scenes") or [], 1):
        if not isinstance(s, dict):
            continue
        m = _GORE_IMAGE.search(str(s.get("image_prompt") or ""))
        if m:
            out.append(f"AD-SAFETY: scene {i} image shows '{m.group(0)}'; show the moment without gore "
                       "(smoke, movement, faces, aftermath from a distance)")
        narr = str(s.get("narration") or "")
        bad = [x.group(0) for x in _GORE_SPOKEN_EN.finditer(narr)] + _hits_hi(narr, _GORE_SPOKEN_HI)
        bad += [x.group(0) for x in _PROFANITY.finditer(narr)] + _hits_hi(narr, _PROFANITY_HI)
        if bad:
            out.append(f"AD-SAFETY: scene {i} narration says '{bad[0]}'; state what happened plainly, without gore")
        card = str(s.get("info_card") or "")
        if _PROFANITY.search(card) or _hits_hi(card, _PROFANITY_HI):
            out.append(f"AD-SAFETY: scene {i} on-screen card uses profanity")
    return out


# ---------------------------------------------------------------- channel variety
def _clean(text) -> str:
    """Punctuation and symbols to spaces. Keeps Devanagari vowel signs, which regex \\w would drop."""
    return "".join(" " if unicodedata.category(ch)[0] in "PS" else ch for ch in str(text or "")).lower()


def _opening(text: str, n: int = 3) -> str:
    words = _clean(text).split()
    return " ".join(words[:n]) if len(words) >= n else ""


def _title_shape(title: str) -> str:
    t = str(title or "").strip()
    if not t:
        return ""
    first = _opening(t, 1)
    return "|".join([
        "num" if re.match(r"^\s*[\d०-९]", t) else "word",
        "q" if "?" in t else "s",
        "colon" if ":" in t else "",
        first,
    ])


def channel_patterns(history: list[dict], n: int = 15) -> dict:
    recent = [h for h in (history or []) if isinstance(h, dict)][-n:]
    return {
        "openings": [o for o in (_opening(h.get("hook", "")) for h in recent) if o],
        "titles": [str(h.get("title")) for h in recent if h.get("title")],
        "title_shapes": [s for s in (_title_shape(h.get("title", "")) for h in recent) if s],
        "first_shots": [str(h.get("first_shot") or "") for h in recent],
        "moods": [str(h.get("music_mood") or "") for h in recent],
        # v4.4: the channel-level variety YouTube reviewers look at
        "angles": [str(h.get("angle")) for h in (history or [])[-20:] if isinstance(h, dict) and h.get("angle")],
        "formats": [str(h.get("format") or "") for h in recent],
    }


def variety_problems(plan: dict, patterns: dict) -> list[str]:
    out = []
    scenes = plan.get("scenes") or [{}]
    opening = _opening(plan.get("hook") or scenes[0].get("narration", ""))
    if opening and opening in patterns.get("openings", []):
        out.append(f"ORIGINALITY: the opening '{opening}' repeats a recent video; open with a different structure")
    shape = _title_shape(plan.get("title", ""))
    last5 = patterns.get("title_shapes", [])[-5:]
    if shape and last5.count(shape) >= 3:
        out.append("ORIGINALITY: the title follows the same pattern as most of the last 5 videos; use another shape")
    first_shot = str(scenes[0].get("shot") or "") if scenes else ""
    last3 = patterns.get("first_shots", [])[-3:]
    if first_shot and len(last3) == 3 and all(s == first_shot for s in last3):
        out.append(f"ORIGINALITY: the first shot is a {first_shot} again, like the last 3 videos; open on another framing")
    mood = str(plan.get("music_mood") or "")
    moods = patterns.get("moods", [])[-3:]
    if mood and len(moods) == 3 and all(m == mood for m in moods):
        out.append(f"ORIGINALITY: music mood '{mood}' was used for the last 3 videos; pick the next best mood")
    return out


def avoid_block(patterns: dict) -> str:
    if not any(patterns.get(k) for k in ("openings", "titles")):
        return ""
    lines = ["Recent videos on this channel (make this one clearly different; never reuse these openings or title shapes):"]
    if patterns.get("titles"):
        lines.append("- titles: " + " / ".join(patterns["titles"][-8:]))
    if patterns.get("openings"):
        lines.append("- openings: " + " / ".join(dict.fromkeys(patterns["openings"][-8:])))
    shots = [s for s in patterns.get("first_shots", [])[-5:] if s]
    if shots:
        lines.append("- first shots: " + ", ".join(shots))
    moods = [m for m in patterns.get("moods", [])[-5:] if m]
    if moods:
        lines.append("- music moods: " + ", ".join(moods))
    angles = [a for a in patterns.get("angles", [])[-8:] if a]
    if angles:
        lines.append("- angles already used (find a new one): " + " / ".join(angles))
    return "\n".join(lines)


# ---------------------------------------------------------------- structure and value
def _words(text: str) -> list[str]:
    return _clean(text).split()


def takeaway_spoken(plan: dict) -> bool:
    tw = _words(plan.get("takeaway"))
    if len(tw) < 3:
        return False
    want = set(tw)
    for s in plan.get("scenes") or []:
        have = set(_words(s.get("narration", "")))
        if len(want & have) / len(want) >= 0.7:
            return True
    return False


def loop_or_question_ending(plan: dict) -> bool:
    """v4.9: an ending that closes the story counts as much as a loop or a question: a full sentence that ends
    the story, not a half line."""
    scenes = plan.get("scenes") or []
    last = str(scenes[-1].get("narration", "")).strip() if scenes else ""
    ret = plan.get("retention") if isinstance(plan.get("retention"), dict) else {}
    closes = bool(re.search(r"[।.!]$", last)) and len(last.split()) >= 4 and not last.endswith("...")
    return last.endswith("?") or bool(ret.get("loop_ending")) or closes


def clean_title_options(plan: dict) -> list[str]:
    opts = [o.strip() for o in plan.get("title_options") or [] if isinstance(o, str) and o.strip()]
    return list(dict.fromkeys(opts))[:3]


SOFT_PREFIXES = ("VALUE:", "TITLES:", "RETENTION:", "CLARITY:")


def is_soft(problem: str) -> bool:
    """Structure notes go to the writer with a revision, but never cost an extra revision on their own
    (the free Gemini writer has only ~20 requests a day)."""
    return str(problem).startswith(SOFT_PREFIXES)


def structure_problems(plan: dict) -> list[str]:
    out = []
    if not str(plan.get("takeaway") or "").strip():
        out.append("VALUE: add a 'takeaway' (the channel's own one-line insight) for the description")
    opts = clean_title_options(plan)
    if len(opts) < 3:
        out.append("TITLES: give 3 different honest title options under 60 characters")
    elif any(len(o) > 70 for o in opts):
        out.append("TITLES: keep every title option under 60 characters")
    if not loop_or_question_ending(plan):
        out.append("RETENTION: the last line must close the story (what finally happened or what it changed)")
    ret = plan.get("retention") if isinstance(plan.get("retention"), dict) else {}
    try:
        if ret.get("open_loop_scene") and int(ret["open_loop_scene"]) > 3:
            out.append("RETENTION: open the viewer's question by scene 3 at the latest")
    except (TypeError, ValueError):
        pass
    return out


# ---------------------------------------------------------------- readiness report
# ---------------------------------------------------------------- v4.0 evidence (no invented specifics)
_NUKTA = "\u093c"
_DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_NUM_WORDS = {"हजार", "लाख", "करोड", "करोड़", "अरब", "सौ", "thousand", "lakh", "lakhs", "crore", "crores",
              "million", "hundred"}
_TIME_WORDS = {"बजे", "बजकर", "o'clock", "am", "pm"}
_CURRENCY = {"टका", "टके", "रुपये", "रुपए", "रुपया", "मोहर", "मोहरें", "अशर्फी", "अशर्फियां", "वराह", "पगोडा",
             "हूण", "हून", "दीनार", "दिरहम", "rupees", "coins", "pagodas", "varahas", "tanka", "dinars"}
_ROUTINE = ("रोज सुबह", "रोज रात", "रोज शाम", "रोजाना", "हर दिन", "हर सुबह", "हर रात", "हर शाम", "प्रतिदिन",
            "दिनचर्या", "every day", "every morning", "every night", "daily")
_ROUTINE_START = ("रोज ",)
_LEGEND = ("कहा जाता", "कहते हैं", "मान्यता", "किंवदंती", "लोककथा", "किस्स", "कहानियों", "दंतकथा", "legend",
           "folk", "it is said", "supposedly")
_SOURCE_NAMED = ("के अनुसार", "के मुताबिक", "ने लिखा", "लिखते हैं", "लिखता है", "लिखा है", "दर्ज", "शिलालेख",
                 "according to", "wrote", "records", "recorded", "inscription", "chronicle")
_FOLK_FIGURES = ("तेनाली", "गोनू झा", "शेख चिल्ली", "tenali", "gonu jha", "sheikh chilli")


def _norm(text) -> str:
    """Lower case, no punctuation, no nukta (रोज़ = रोज), Devanagari digits as 0-9."""
    return _clean(str(text or "").translate(_DEV_DIGITS)).replace(_NUKTA, "")


def specifics(text: str) -> list[str]:
    """Words that make a sentence a checkable fact: numbers, amounts, currency, clock times, daily habits."""
    t = _norm(text)
    toks = t.split()
    found = [w for w in toks if any(ch.isdigit() for ch in w)]
    found += [w for w in toks if w in {_norm(x).strip() for x in _NUM_WORDS | _TIME_WORDS | _CURRENCY}]
    padded = f" {t} "
    found += [r for r in _ROUTINE if f" {_norm(r).strip()} " in padded]
    found += [r.strip() for r in _ROUTINE_START if padded.startswith(" " + r) or f" {r}" in padded]
    return list(dict.fromkeys(found))


def _has(text: str, markers) -> bool:
    t = f" {_norm(text)} "
    return any(_norm(m).strip() in t for m in markers)


def _numbers(text: str) -> set[str]:
    raw = str(text or "").translate(_DEV_DIGITS)
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]{2,}", raw)}


def evidence_problems(plan: dict, notes: str) -> list[str]:
    """Every specific (number, amount, currency, clock time, daily habit) must trace to the research notes.
    Runs only when there are real research notes; with none, the fact-check stage has the last word."""
    notes = str(notes or "")
    if len(notes) < 300:
        return []
    note_words = set(_norm(notes).split())
    note_nums = _numbers(notes)
    out = []
    scenes = [s for s in plan.get("scenes") or [] if isinstance(s, dict)]
    for i, s in enumerate(scenes, 1):
        narr = str(s.get("narration") or "")
        shown = narr + " " + str(s.get("info_card") or "")
        for n in sorted(_numbers(shown) - note_nums):
            out.append(f"EVIDENCE: scene {i} uses the number {n}, which is not in the research notes; "
                       "use the notes' figure or remove it")
        if _has(narr, _LEGEND):
            continue
        sp = specifics(shown)
        if not sp:
            continue
        ev = [w for w in _norm(s.get("evidence")).split() if len(w) > 2]
        if len(ev) < 3 or sum(w in note_words for w in ev) / len(ev) < 0.6:
            out.append(f"EVIDENCE: scene {i} says '{narr[:70]}' ({', '.join(sp[:3])}) but no research note backs "
                       "it; keep only a number, amount, time or habit the notes give (copy that note into "
                       "'evidence'), otherwise cut the detail")
    all_text = " ".join(str(s.get("narration") or "") for s in scenes)
    if any(any(r in specifics(str(s.get("narration") or "")) for r in _ROUTINE + ("रोज",)) for s in scenes) \
            and not _has(all_text, _SOURCE_NAMED):
        out.append("EVIDENCE: the script describes a daily routine but never says who recorded it; name the "
                   "eyewitness or chronicle from the notes ('... के मुताबिक') or drop the routine")
    return out


def folklore_problems(plan: dict) -> list[str]:
    out = []
    for i, s in enumerate(plan.get("scenes") or [], 1):
        narr = str((s or {}).get("narration") or "") if isinstance(s, dict) else ""
        if _has(narr, _FOLK_FIGURES) and not _has(narr, _LEGEND):
            out.append(f"LEGEND: scene {i} presents a folk-tale figure as plain history; frame it "
                       "('किस्सों वाले ...', 'कहा जाता है') in the same sentence")
    return out


def source_named(plan: dict) -> bool:
    return _has(" ".join(str(s.get("narration") or "") for s in plan.get("scenes") or [] if isinstance(s, dict)),
                _SOURCE_NAMED)


def readiness(plan: dict, meta: dict, cfg: dict) -> dict:
    """Score out of 100 and a checklist. Never raises on old or partial plans."""
    plan, meta = plan or {}, meta or {}
    checks = []

    def add(name, ok, detail, weight):
        checks.append({"check": name, "ok": bool(ok), "detail": detail, "weight": weight})

    review = plan.get("_review") if isinstance(plan.get("_review"), dict) else {}
    safety = ad_safety_problems(plan)
    critic = str(review.get("ad_safety") or "not rated")
    add("Ad-friendly (no gore, profanity or blame)", not safety and critic in ("full", "not rated"),
        safety[0] if safety else f"editor rating: {critic}", 25)

    fc = plan.get("_fact_check") if isinstance(plan.get("_fact_check"), dict) else {}
    if fc and fc.get("verdicts") and not fc.get("skipped"):
        from .planner import fact_problems
        probs = fact_problems(fc)
        add("Facts verified with sources", not probs, "all claims supported" if not probs else probs[0][:120], 10)
    else:
        add("Facts verified with sources", False, "fact check skipped: check facts by hand", 10)
    notes = (plan.get("_research") or {}).get("notes", "") if isinstance(plan.get("_research"), dict) else ""
    ev = evidence_problems(plan, notes) + folklore_problems(plan)
    if len(str(notes)) >= 300:
        add("Every number, time and habit traced to research", not ev,
            ev[0][:140] if ev else ("eyewitness named on screen" if source_named(plan) else "all traced"), 10)
    else:
        add("Every number, time and habit traced to research", False, "no research notes: check by hand", 10)

    add("Hook text on screen in the first second", bool(str(plan.get("hook_overlay") or "").strip()),
        plan.get("hook_overlay") or "no hook overlay", 5)
    ret = plan.get("retention") if isinstance(plan.get("retention"), dict) else {}
    try:
        open_ok = 0 < int(ret.get("open_loop_scene") or 0) <= 3
    except (TypeError, ValueError):
        open_ok = False
    add("Viewer's question opened by scene 3", open_ok, f"scene {ret.get('open_loop_scene') or '?'}", 5)
    add("Ending closes the story", loop_or_question_ending(plan),
        "last line: " + str((plan.get("scenes") or [{}])[-1].get("narration", ""))[:60], 10)
    # v4.9: the takeaway is spoken only when it is the story's natural end; otherwise the description carries it
    add("Channel's own takeaway (spoken or in the description)",
        takeaway_spoken(plan) or (bool(str(plan.get("takeaway") or "").strip())
                                  and str(plan.get("takeaway")).strip()[:20] in str(plan.get("description") or "")),
        plan.get("takeaway") or "missing", 10)

    variety = plan.get("_variety")
    add("Different from recent videos", isinstance(variety, list) and not variety,
        (variety[0] if variety else "differs from the last 15 videos") if isinstance(variety, list)
        else "not checked (older plan)", 5)

    title = str(meta.get("title") or plan.get("title") or "")
    caps = bool(re.search(r"[A-Za-z]", title)) and title == title.upper()
    add("Title honest length, no ALL CAPS", 0 < len(title) <= 60 and not caps, f"{len(title)} characters", 5)
    desc = str(meta.get("description") or "")
    add("Sources listed in the description", "Sources:" in desc, "yes" if "Sources:" in desc else "no sources", 5)
    disclosed = "AI-generated" in desc and bool(cfg.get("youtube", {}).get("contains_synthetic_media", True))
    add("AI visuals disclosed", disclosed, "description line + upload label" if disclosed else "missing", 5)

    qa = meta.get("qa") if isinstance(meta.get("qa"), dict) else {}
    dur = float(qa.get("duration") or 0)
    qc = cfg.get("quality", {})
    add("Length in the retention sweet spot", float(qc.get("min_seconds", 25)) <= dur <= float(qc.get("max_seconds", 50)) + 0.5,
        f"{dur:.0f}s" if dur else "not rendered yet", 5)

    score = sum(c["weight"] for c in checks if c["ok"])
    build = (meta.get("auto") or {}).get("total_seconds") if isinstance(meta.get("auto"), dict) else None
    notes = []
    if build and build > 1800:
        notes.append(f"Build took {build // 60} minutes (target under 30).")
    opts = clean_title_options(plan) or ([title] if title else [])
    return {"score": int(score), "checks": checks, "title_options": opts, "notes": notes}


def write_report(folder: Path, report: dict) -> Path:
    up = Path(folder) / "upload"
    up.mkdir(parents=True, exist_ok=True)
    lines = [f"# YouTube readiness score: {report.get('score', 0)}/100", ""]
    for c in report.get("checks", []):
        lines.append(f"- [{'x' if c['ok'] else ' '}] {c['check']} ({c['weight']}): {c['detail']}")
    if report.get("title_options"):
        lines += ["", "## Title options (pick one in Review & upload)"]
        lines += [f"{i}. {t}" for i, t in enumerate(report["title_options"], 1)]
    for n in report.get("notes", []):
        lines += ["", n]
    lines += ["", "Before you approve: watch it once with sound, check one fact against the sources, and make sure",
              "the title is fully paid off by the video."]
    path = up / "READINESS.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (up / "title_options.txt").write_text("\n".join(report.get("title_options", [])), encoding="utf-8")
    return path

# ---------------------------------------------------------------- v4.3 clarity (story, not a list of figures)
# Video 3 (Jahangir's court) read like a fact sheet: 1618, five o'clock, 20 lakh, 12 gaz, 12 elephants,
# 10 kilo, 5 tonnes... and a "the real story starts here" that led nowhere. The owner found it hard to follow.
COUNT_WORDS = {"दो", "तीन", "चार", "पाँच", "पांच", "छह", "सात", "आठ", "नौ", "दस", "ग्यारह", "बारह", "तेरह",
               "चौदह", "पंद्रह", "सोलह", "सत्रह", "अठारह", "उन्नीस", "बीस", "तीस", "चालीस", "पचास", "साठ",
               "सत्तर", "अस्सी", "नब्बे", "सौ", "हजार", "हज़ार", "लाख", "करोड़", "करोड", "अरब", "टन", "किलो",
               "गज", "मन", "कोस", "मील"}
STOCK_TWISTS = ("असली कहानी यहाँ से शुरू होती है", "असली कहानी यहां से शुरू होती है", "पर असली कहानी तो",
                "but the real story begins")
MAX_NUMBERS = 3


def count_figures(plan: dict) -> int:
    """Numbers a listener has to hold: digits (one year is free) and amount/measure words."""
    n, years = 0, 0
    for s in plan.get("scenes") or []:
        if not isinstance(s, dict):
            continue
        raw = str(s.get("narration") or "").translate(_DEV_DIGITS)
        for tok in re.findall(r"\d[\d,]*", raw):
            if re.fullmatch(r"1[0-9]{3}|[5-9][0-9]{2}|20[0-9]{2}", tok):
                years += 1
                continue
            n += 1
        words = [w.strip(",।.!?…'\"—-") for w in raw.split()]
        k = 0
        while k < len(words):  # "बीस लाख" / "पाँच टन" is one figure
            if words[k] in COUNT_WORDS:
                n += 1
                while k + 1 < len(words) and words[k + 1] in COUNT_WORDS:
                    k += 1
            k += 1
    return n + max(0, years - 1)


def clarity_problems(plan: dict) -> list[str]:
    out = []
    figs = count_figures(plan)
    if figs > MAX_NUMBERS:
        # 6 or more figures is a fact sheet, not a story: that one costs a rewrite
        out.append(f"{'STORY' if figs >= MAX_NUMBERS + 3 else 'CLARITY'}: the script has {figs} numbers; keep the {MAX_NUMBERS} that matter most to the story "
                   "and say the rest in plain words ('बहुत सारा सोना', 'हाथियों की कतार')")
    text = " ".join(str(s.get("narration") or "") for s in plan.get("scenes") or [] if isinstance(s, dict))
    for p in STOCK_TWISTS:
        if p in text:
            out.append(f"CLARITY: '{p}' announces a twist; show the turn in the story itself instead")
            break
    for i, s in enumerate(plan.get("scenes") or [], 1):
        if isinstance(s, dict) and len(str(s.get("narration") or "").split()) > 18:
            out.append(f"CLARITY: scene {i} is too long to follow by ear; split it or say it in fewer words")
    return out
