"""v3.8 Explainer: animated, transparent on-screen explanations timed to the narration.

Each scene can get one or two "beats" - a small animated graphic that appears exactly when the
narrator says the word it explains, sits where it does not cover the subject, and leaves before
the picture changes:

  date      calendar chip + big year            ("जून 1858")
  stat      count-up number + label             ("10,000 सैनिक")
  place     dropping map pin + name             ("ग्वालियर के मैदान")
  callout   lock-on ring around the person/object + leader line + name tag ("जनरल ह्यू रोज")
  quote     gold quote marks + glass panel      ('विद्रोहियों में वह सबसे चतुर...')
  source    small "स्रोत" tag                    ("ब्रिटिश रिपोर्टों के अनुसार")
  legend    honesty tag for folk accounts       ("कहा जाता है")
  keyword   glowing emphasis word + underline   ("बिजली बनकर टूटीं")
  question  pulsing ? + key phrase              (ending question)
  versus    two sides with a VS badge           ("अधूरी जीत  VS  नैतिक हार")

Where the beats come from, best first, every step optional:
  1. the plan itself (planner asks for an "explain" field per scene at script time, 0 extra calls)
  2. one free Gemini Flash-Lite / Groq "overlay director" call per video, cached
  3. offline rules (dates, numbers, quotes, titles + names, places, emphasis words)

Safety: every word shown must already be in that scene's narration (or its fact-checked
info_card). A model cannot add a new name, date or number on screen. Only a few neutral
labels (स्रोत, मान्यता, VS ...) are allowed in addition.

Rendering is pure ASS (libass vector drawings + transforms) in the existing caption pass:
no extra video encode, no per-frame Python, works the same on any PC.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

RULES_VERSION = "5.2"
TYPES = ("date", "stat", "place", "callout", "quote", "source", "legend", "keyword", "question", "versus",
         "intro", "chapter")  # v5.2: a character's name plate the first time they appear; a time jump
NEUTRAL = {"स्रोत", "स्रोत:", "मान्यता", "लोककथा", "vs", "VS", "बनाम", "?", "!", "source", "legend",
           "सवाल", "तथ्य", "आंकड़ा", "कब?", "कहाँ?", "कौन?", ":", "—", "-", "•"}
MONTHS = ("जनवरी|फ़रवरी|फरवरी|मार्च|अप्रैल|मई|जून|जुलाई|अगस्त|सितंबर|सितम्बर|अक्टूबर|अक्तूबर|नवंबर|नवम्बर|दिसंबर|दिसम्बर|"
          "january|february|march|april|may|june|july|august|september|october|november|december")
DATE_RE = re.compile(rf"(?:(\d{{1,2}})\s+)?(?:({MONTHS})\s*,?\s*)?((?:1[0-9]{{3}}|20[0-9]{{2}}|[5-9][0-9]{{2}}))"
                     rf"(?:\s*(?:ई\.|ईस्वी|AD|CE))?|(\d{{1,2}})\s+({MONTHS})", re.I)
NUM_RE = re.compile(r"(?<![\d.])(\d{1,3}(?:,\d{2,3})+|\d+(?:\.\d+)?)\s*(\+|%|हज़ार|हजार|लाख|करोड़)?\s+(\S+)")
QUOTE_RE = re.compile(r"[\"“'‘]([^\"”'’]{6,140})[\"”'’]")
SOURCE_RE = re.compile(r"((?:\S+\s+){0,2}\S+)\s+(?:के|की)\s+(?:अनुसार|मुताबिक़|मुताबिक)"
                       r"|((?:\S+\s+){0,1}\S+)\s+ने\s+(?:लिखा|दर्ज\s+किया|लिखा\s+है)", re.I)
LEGEND_RE = re.compile(r"(कहा जाता है|मान्यता है|किंवदंती है|लोककथा(?:ओं)? के अनुसार|माना जाता है|legend says|it is said)", re.I)
TITLE_RE = re.compile(r"((?:रानी|राजा|महाराजा|महाराज|महारानी|सम्राट|सुल्तान|बादशाह|पेशवा|सेनापति|जनरल|कमांडर|कप्तान|"
                      r"गवर्नर|लॉर्ड|सर|बाबा|संत|गुरु|छत्रपति|शहज़ादा|शहजादा|नवाब|वीर|King|Queen|Emperor|Empress|General|"
                      r"Sultan|Maharaja|Rani|Raja|Lord|Sir|Captain|Admiral|Peshwa)\s+[^\s,।.!?]+(?:\s+(?!ने\b|को\b|का\b|की\b|के\b|से\b|पर\b|में\b|और\b)[^\s,।.!?]+)?)")
PLACE_RE = re.compile(r"([^\s,।.!?]+)\s+(?:के|का|की)\s+(मैदान|किले|किला|कुटिया|महल|मंदिर|तट|घाटी|दरबार|युद्ध|"
                      r"नगर|शहर|राज्य|जंगल|पहाड़|पहाड़ी|नदी|घाट|बंदरगाह|दुर्ग)")
EMPHASIS = ("सबसे", "विशाल", "भयंकर", "खौफनाक", "खौफ़नाक", "अधूरी", "कभी", "पहली", "आखिरी", "अंतिम", "सिर्फ",
            "केवल", "हज़ारों", "हजारों", "लाखों", "रहस्य", "असली", "अजेय", "बिजली", "अमर", "इतिहास", "पहला",
            "आख़िरी", "गुप्त", "सच", "झूठ", "धोखा", "वीरगति", "विलीन", "संकल्प", "नैतिक",
            "never", "only", "first", "last", "secret", "most", "biggest", "largest", "greatest", "real", "truth",
            "lie", "mystery", "forgotten", "impossible", "refuses", "barely", "zero")
FUNCTION = {"का", "की", "के", "को", "ने", "से", "में", "पर", "और", "या", "भी", "ही", "तो", "है", "हैं", "था", "थी",
            "थे", "हो", "गया", "the", "a", "an", "of", "in", "on", "to", "and", "was", "is", "his", "her", "गई", "गए", "कि", "यह", "वह", "ये", "वे", "एक", "उनका", "उनकी", "उनके", "इस", "उस",
            "न", "नहीं", "लिए", "साथ", "क्या", "जब", "तब", "अब", "हुई", "हुईं", "हुआ", "कर", "करने", "रहा", "रही"}

# v5.2: time jumps ("तीन साल बाद", "उसी रात") get a chapter card, the way documentaries mark them
_COUNTS = ("एक|दो|तीन|चार|पाँच|पांच|छह|सात|आठ|नौ|दस|ग्यारह|बारह|पंद्रह|बीस|पच्चीस|तीस|चालीस|पचास|सौ|कुछ|कई|"
           r"दो-तीन|चंद|\d{1,3}")
CHAPTER_RE = re.compile(rf"(?:^|[\s,])((?:{_COUNTS})\s+(?:साल|सालों|वर्ष|वर्षों|बरस|बरसों|महीने|महीनों|दिन|दिनों|"
                        rf"हफ़्ते|हफ्ते|हफ़्तों|हफ्तों|घंटे|घंटों|पीढ़ियों|सदियों)\s+(?:बाद|पहले)|अगली सुबह|अगले दिन|"
                        rf"अगली रात|उसी रात|उसी दिन|उसी शाम|उसी सुबह|उस रात|सालों बाद|बरसों बाद|वर्षों बाद|सदियों बाद|"
                        rf"years later|months later|days later|that night|the next morning|the next day)(?=[\s,।.!?]|$)",
                        re.I)
# v5.2: two sides of a battle named together ("मराठों और मुगलों के बीच युद्ध")
BATTLE_RE = re.compile(r"([^\s,।.!?]+(?:\s+[^\s,।.!?]+)?)\s+(?:और|बनाम)\s+([^\s,।.!?]+(?:\s+[^\s,।.!?]+)?)\s+"
                       r"(?:के\s+बीच|की\s+सेनाओं|की\s+सेनाएँ|की\s+सेनाएं|की\s+फ़ौजों|की\s+फौजों|की\s+फ़ौजें|"
                       r"की\s+फौजें|में\s+(?:युद्ध|जंग|लड़ाई)|का\s+(?:युद्ध|संग्राम)|की\s+(?:जंग|लड़ाई|टक्कर))")

TITLES = set(re.findall(r"[^\s()|?:]+", TITLE_RE.pattern.split("\\s+")[0].replace("((?:", "")))

NOT_NAMES = {"अंग्रेजों", "अंग्रेज़ों", "अंग्रेज", "अंग्रेज़", "सेना", "सैनिक", "लोग", "लोगों", "दुश्मन", "दुश्मनों",
             "उन्होंने", "वह", "वे", "यह", "संकल्प", "राज्य", "सबसे", "पहले", "बाद", "जब", "फिर", "भी",
             # v4.3: "सम्राट अपने चित्रकारों" is not a name
             "अपने", "अपनी", "अपना", "खुद", "ख़ुद", "स्वयं", "हर", "सभी", "सब", "कोई", "कुछ", "बहुत", "बड़े", "बड़ी",
             "नए", "नई", "पुराने", "दरबार", "महल", "किले", "आदेश", "हुक्म", "बेटे", "बेटी", "बेटा", "पिता", "माँ",
             "भाई", "पत्नी", "बहन", "दूत", "राजदूत", "खुश", "नाराज़", "नाराज", "हैरान"}


def looks_like_name(tok: str) -> bool:
    """v4.3: a word after a title is part of a name only if it is not a common word or a plural."""
    t = tok.strip(",।.!?…'\"")
    if not t or t in FUNCTION or t in NOT_NAMES or (t.isascii() and not t[:1].isupper()):
        return False
    return not re.search(r"(ों|ओं|ियों|ाएं|ाएँ)$", t)

GOLD = "&H0030C8FF&"
WHITE = "&H00FFFFFF&"
INK = "&H00140C08&"


# ------------------------------------------------------------------ text utils
def _safe(text: str, limit: int = 90) -> str:
    cleaned = re.sub(r"[{}\\\r\n\x00-\x1f]", " ", str(text))
    return re.sub(r"\s+", " ", cleaned).strip()[:limit]


def _tok(s: str) -> list[str]:
    return [t for t in (re.sub(r"[\"“”'‘’,।.!?;:()\[\]…—–-]+", " ", s.lower())).split() if t]


def grounded(text: str, scene: dict, *, card_ok: bool) -> bool:
    """Every word on screen must be spoken in this scene (or be in its verified card)."""
    allowed = set(_tok(scene.get("narration", "")))
    if card_ok:
        allowed |= set(_tok(scene.get("info_card", "")))
    neutral = {n.lower() for n in NEUTRAL}
    words = _tok(text)
    return bool(words) and all(w in allowed or w in neutral for w in words)


def text_width(text: str, size: float) -> float:
    """Rough rendered width for Devanagari/Latin text (combining marks take no width)."""
    w = 0.0
    for ch in text:
        cat = unicodedata.category(ch)
        if cat.startswith("M"):
            continue
        if ch == " ":
            w += 0.28
        elif "ऀ" <= ch <= "ॿ":
            w += 0.52
        elif ch.isdigit():
            w += 0.56
        else:
            w += 0.55
    return w * size


def wrap(text: str, max_chars: int, max_lines: int = 3) -> list[str]:
    lines = [""]
    for word in text.split():
        cand = (lines[-1] + " " + word).strip()
        if len(cand) > max_chars and lines[-1] and len(lines) < max_lines:
            lines.append(word)
        else:
            lines[-1] = cand
    return lines


# ------------------------------------------------------------------ beat sources
def rule_beats(scene: dict, index: int, n_scenes: int, *, card_ok: bool) -> list[dict]:
    """Offline extraction. Returns candidate beats in priority order."""
    text = scene.get("narration", "")
    if index == 1:
        return []  # the hook title owns the opening seconds
    out: list[dict] = []

    def add(kind, shown, anchor, sub="", target="none", **extra):
        shown, sub = _safe(shown, 80), _safe(sub, 40)
        parts = shown.split("|") if kind == "versus" else [shown]
        if shown and all(grounded(x, scene, card_ok=card_ok) for x in parts) and (not sub or grounded(sub, scene, card_ok=card_ok)):
            out.append({"type": kind, "text": shown, "sub": sub, "anchor": anchor, "target": target,
                        "origin": "rules", **extra})

    m = CHAPTER_RE.search(text)
    if m:  # v5.2: "तीन साल बाद" opens a new chapter of the story
        phrase = m.group(1).strip()
        add("chapter", phrase, phrase.split()[0])
    for m in BATTLE_RE.finditer(text):  # v5.2: two named sides of a battle, with crossed swords
        sides = [x.strip(",।.!?") for x in (m.group(1), m.group(2))]
        sides = [" ".join(w for w in x.split() if w not in FUNCTION and w not in NOT_NAMES) for x in sides]
        if all(len(x) > 1 for x in sides) and sides[0] != sides[1]:
            add("versus", f"{sides[0]} | {sides[1]}", sides[0].split()[0], style="battle")
            break
    famous_words: set[str] = set()  # v5.2: a famous name is shown by its name plate, not as a chip
    try:  # v5.2: a famous person's name plate (the first time they appear is chosen in plan_beats)
        from . import famous_faces
        for key, said in famous_faces.spoken(text)[:1]:
            toks = said.split()
            famous_words.update(toks)
            sub = toks[0] if len(toks) > 1 and toks[0] in TITLES else ""
            add("intro", " ".join(toks[1:]) if sub else said, toks[0], sub=sub, target="subject", person=key)
    except Exception:
        pass

    for m in QUOTE_RE.finditer(text):
        q = m.group(1).strip(" .!")
        add("quote", q, q.split()[0])
    for m in DATE_RE.finditer(text):
        shown = m.group(0).strip()
        if re.search(r"\d", shown):
            place = ""
            card = scene.get("info_card", "") if card_ok else ""
            if card and "•" in card:
                place = card.split("•", 1)[1].strip()
            add("date", shown, shown.split()[0], sub=place if place and grounded(place, scene, card_ok=card_ok) else "")
            break
    if not any(b["type"] == "date" for b in out):
        for m in NUM_RE.finditer(text):
            num, unit, noun = m.group(1), m.group(2) or "", m.group(3)
            noun = noun.strip(",।.!?")
            if re.fullmatch(r"1[0-9]{3}|20[0-9]{2}", num) or noun in FUNCTION:
                continue
            add("stat", f"{num}{(' ' + unit) if unit and unit not in '+%' else unit}", num, sub=noun)
            break
    for m in SOURCE_RE.finditer(text):
        who = (m.group(1) or m.group(2) or "").strip(",।.!?")
        if who:  # v4.0: the eyewitness named on screen ("स्रोत • डोमिंगो पेस")
            add("source", who, who.split()[0], sub="स्रोत")
            break
    for m in LEGEND_RE.finditer(text):
        add("legend", m.group(1), m.group(1).split()[0], sub="मान्यता")
        break
    for m in TITLE_RE.finditer(text):
        if m.group(1).split()[0] in famous_words:
            continue  # "शिवाजी महाराज आगे बढ़े": the honorific is part of the name, "आगे बढ़े" is not a name
        toks = m.group(1).split() + text[m.end():].split()[:2]
        name = [toks[0]]
        for t in toks[1:4]:
            if not looks_like_name(t):
                break
            name.append(t.strip(",।.!?…'\""))
        while len(name) > 2 and name[1] in TITLES:
            name = name[1:]  # "कमांडर जनरल ह्यू रोज" -> "जनरल ह्यू रोज"
        if len(name) >= 2:
            add("callout", " ".join(name), name[1], target="subject")
            break
    for m in PLACE_RE.finditer(text):
        if m.group(1) not in FUNCTION and m.group(1) not in NOT_NAMES and len(m.group(1)) > 2:
            add("place", m.group(0), m.group(1))
            break
    words = text.split()
    if index == n_scenes and text.strip().endswith("?"):
        # Ending question: show the two sides when the line contrasts them, otherwise the key phrase.
        phrase = _emphasis_phrase(words)
        sides = [p for p in (_emphasis_phrase(words, start=k) for k in range(len(words))) if p]
        uniq = list(dict.fromkeys(sides))
        if len(uniq) >= 2 and not any(a in b or b in a for a in uniq[:2] for b in uniq[:2] if a != b):
            add("versus", f"{uniq[0]} | {uniq[1]}", uniq[0].split()[0])
        if phrase:
            add("question", phrase, phrase.split()[0])
    phrase = _emphasis_phrase(words)
    if phrase:
        add("keyword", phrase, phrase.split()[0])
    return out


def _emphasis_phrase(words: list[str], start: int = 0) -> str:
    for k in range(start, len(words)):
        w = words[k].strip(",।.!?…'\"")
        if w in EMPHASIS:
            if start and k != start:
                return ""
            phrase = [w]
            for nxt in words[k + 1:k + 4]:
                clean = nxt.strip(",।.!?…'\"")
                if clean in FUNCTION or not clean:
                    break
                phrase.append(clean)
                if nxt[-1:] in ",।.!?…":
                    break
            if len(phrase) >= 2 or len(w) > 4:
                return " ".join(phrase)
        elif start:
            return ""
    return ""


AI_SYS = """You are the motion-graphics director of a premium history documentary channel.
For each scene choose at most one on-screen explanation that helps a viewer UNDERSTAND or REMEMBER
the line. Copy the on-screen words EXACTLY from that scene's narration (same spelling, no new
names, dates or numbers). Prefer: date, number (stat), place, the person being introduced (callout),
a quote, a source/legend marker; otherwise the single most powerful phrase (keyword). Skip scenes
where nothing helps. Never more than 7 beats in a video and never on scene 1."""


# v5.0: a "स्रोत" tag must name a real source (a writer, record, book, letter ...), never a story detail.
SOURCE_WORDS = re.compile(r"(रिपोर्ट|ग्रंथ|किताब|पुस्तक|पत्र|ख़त|खत|अभिलेख|शिलालेख|ताम्रपत्र|बखर|इतिहासकार|"
                          r"यात्री|लेखक|दस्तावेज़|दस्तावेज|रिकॉर्ड|अख़बार|अखबार|डायरी|जनगणना|फ़रमान|फरमान|"
                          r"नामा|इतिहास|गजेटियर|गज़ेटियर|सनद|बही|ख़बरनवीस|अख़बार-नवीस|record|report|letter|"
                          r"chronicle|diary|census|gazetteer|book|historian|traveller|traveler)", re.I)


def source_ok(beat: dict, scene: dict) -> bool:
    """A source tag is shown only when its words name a source, or the narration says '<who> के अनुसार /
    ने लिखा' about exactly those words."""
    text = (beat.get("text") or "").strip()
    if not text:
        return False
    if SOURCE_WORDS.search(text):
        return True
    for m in SOURCE_RE.finditer(scene.get("narration", "")):
        who = (m.group(1) or m.group(2) or "").strip(",।.!?")
        if who and (text in who or who in text):
            return True
    return False


def ai_beats(cfg, plan: dict, log=print) -> dict[int, list[dict]]:
    from . import llm
    scenes = plan.get("scenes", [])
    listing = "\n".join(f"{i}. {s.get('narration', '')}" for i, s in enumerate(scenes, 1))
    user = f"""Narration by scene:
{listing}

Return JSON: {{"beats": [{{"scene": 2, "type": "{'|'.join(TYPES)}",
"text": "exact words from that scene's narration (2-6 words; for versus: 'left words | right words')",
"sub": "optional short label, also copied from the narration, or ''",
"anchor": "the narration word at which the graphic should appear",
"target": "subject|face|none (callout points at the person/object being named)"}}]}}"""
    try:
        res, _, label = llm.generate(cfg, AI_SYS, user, want_json=True, log=log, role="check")
    except Exception as exc:
        log(f"  ! overlay director unavailable ({str(exc)[:120]}); using offline rules")
        return {}
    out: dict[int, list[dict]] = {}
    for b in res.get("beats", []) if isinstance(res, dict) else []:
        try:
            i = int(b.get("scene", 0))
        except (TypeError, ValueError):
            continue
        if 1 <= i <= len(scenes) and str(b.get("type")) in TYPES:
            out.setdefault(i, []).append({"type": b["type"], "text": _safe(b.get("text", ""), 90),
                                          "sub": _safe(b.get("sub", ""), 40), "anchor": _safe(b.get("anchor", ""), 30),
                                          "target": b.get("target", "none"), "origin": label})
    return out


def plan_beats(cfg, plan: dict, folder: Path | None = None, *, card_ok: bool = False,
               use_ai: bool = True, log=print) -> dict:
    """Choose the beats for the whole video. Cached in explainer_plan.json."""
    ec = cfg.get("explainer", {})
    scenes = plan.get("scenes", [])
    cache = Path(folder) / "explainer_plan.json" if folder else None
    sig = [s.get("narration", "") for s in scenes]
    if cache and cache.is_file():
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
            if data.get("narration") == sig and data.get("card_ok") == card_ok \
                    and data.get("keywords") == bool(ec.get("keyword_popups", False)) \
                    and data.get("rules") == RULES_VERSION:  # v5.2: older plans lack name plates and chapters
                return data
        except (OSError, ValueError):
            pass
    ai: dict[int, list[dict]] = {}
    for i, s in enumerate(scenes, 1):  # source 1: written with the script
        ex = s.get("explain")
        items = ex if isinstance(ex, list) else ([ex] if isinstance(ex, dict) else [])
        for b in items:
            if isinstance(b, dict) and b.get("type") in TYPES:
                ai.setdefault(i, []).append({**{k: _safe(b.get(k, ""), 90) for k in ("type", "text", "sub", "anchor")},
                                             "target": b.get("target", "none"), "origin": "plan"})
    if not ai and use_ai and ec.get("ai_director", True):  # source 2: one cheap call
        ai = ai_beats(cfg, plan, log)
    max_beats = int(ec.get("max_beats", 8))
    chosen: dict[str, list[dict]] = {}
    rejected = 0
    for i, s in enumerate(scenes, 1):
        cands = []
        for b in ai.get(i, []):
            if b["type"] == "versus":
                parts = [p.strip() for p in b["text"].split("|")]
                ok = len(parts) == 2 and all(grounded(p, s, card_ok=card_ok) for p in parts)
            else:
                ok = grounded(b["text"], s, card_ok=card_ok)
            if ok and b["type"] == "source" and not source_ok(b, s):
                ok = False  # v5.0: 'स्रोत • सफेद कपड़ा संकेत' named a story detail, not a source
            if ok and b.get("sub") and not grounded(b["sub"], s, card_ok=card_ok):
                b["sub"] = ""
            if ok:
                cands.append(b)
            else:
                rejected += 1
        cands += rule_beats(s, i, len(scenes), card_ok=card_ok)
        if not ec.get("keyword_popups", False):
            # v5.1: a keyword pop-up shows the same words as the caption at the same moment: text twice
            cands = [b for b in cands if b.get("type") != "keyword"]
        if cands:
            chosen[str(i)] = cands
    # v5.2: a person gets a name plate (intro) only the first time they appear; a titled name ("रानी
    # लक्ष्मीबाई") spoken for the first time becomes one too, later mentions stay small name chips
    met: set[str] = set()
    for k in sorted(chosen, key=int):
        keep = []
        for b in chosen[k]:
            if b["type"] in ("intro", "callout"):
                who = b.get("person") or ""
                if not who:
                    try:
                        from . import famous_faces
                        who = famous_faces.find(b["text"]) or ""
                    except Exception:
                        who = ""
                who = str(who or " ".join(_tok(b["text"])) or b["text"])
                if who in met:
                    if b["type"] == "intro":
                        continue
                elif ec.get("intro_cards", True):
                    met.add(who)
                    if b["type"] == "callout":
                        toks = b["text"].split()
                        if len(toks) >= 2 and toks[0] in TITLES:
                            b = {**b, "type": "intro", "sub": toks[0], "text": " ".join(toks[1:])}
                else:
                    if b["type"] == "intro":
                        continue
            keep.append(b)
        chosen[k] = keep
    chosen = {k: v for k, v in chosen.items() if v}
    # Budget: spread across the video, strongest kinds first, never scene 1 (hook) unless it is long.
    rank = {"quote": 0, "date": 1, "stat": 1, "source": 1, "chapter": 1.4, "intro": 1.5, "callout": 2,
            "versus": 2, "place": 3, "legend": 3, "question": 4, "keyword": 6}
    picks = []
    for k, cands in chosen.items():
        # a beat written by the script writer / AI director beats an offline rule in the same scene
        best = sorted(cands, key=lambda b: (b.get("origin") == "rules", rank.get(b["type"], 9)))[0]
        picks.append((best.get("origin") == "rules", rank.get(best["type"], 9), int(k), best, cands))
    picks.sort(key=lambda p: (p[0], p[1], p[2]))
    final: dict[str, list[dict]] = {}
    for _, _, i, best, cands in picks:
        if len(final) >= max_beats:
            break
        beats = [best]
        # a long scene may carry a second, different, non-competing beat (e.g. date + place)
        second = [c for c in cands if c is not best and c["type"] in ("place", "source", "legend", "callout", "intro")
                  and c["type"] != best["type"] and c["text"] != best["text"]]
        second.sort(key=lambda c: c["type"] != "intro")  # v5.2: a first name plate beats a name chip
        if second and best["type"] in ("date", "stat", "source", "legend", "chapter"):
            beats.append(second[0])
        final[str(i)] = beats
    data = {"narration": sig, "card_ok": card_ok, "keywords": bool(ec.get("keyword_popups", False)),
            "rules": RULES_VERSION, "beats": final, "rejected_ungrounded": rejected,
            "source": sorted({b.get("origin", "") for v in final.values() for b in v})}
    if cache:
        try:
            cache.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass
    if rejected:
        log(f"  explainer: {rejected} AI overlay(s) rejected because their words are not in the narration")
    log(f"  explainer: {sum(len(v) for v in final.values())} timed overlays across {len(final)} scenes")
    return data


# ------------------------------------------------------------------ ASS rendering
def _t(t: float) -> str:
    t = max(0.0, t)
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def styles(font: str, H: int) -> list[str]:
    z = H / 1920

    def st(name, size, colour, outline, shadow, bold=1, outline_colour="&H00000000"):
        return (f"Style: {name},{font},{round(size * z)},{colour},{colour},{outline_colour},&H96000000,{bold},0,0,0,"
                f"100,100,0,0,1,{outline},{shadow},7,0,0,0,1")
    return [st("XPanel", 20, "&H00000000", 0, 0),
            st("XText", 80, "&H00FFFFFF", 2.4, 1.6),
            st("XSmall", 60, "&H00FFFFFF", 2, 1.3),
            st("XBig", 120, "&H0030C8FF", 4, 2.5, outline_colour="&H00140C08"),
            st("XKey", 100, "&H00FFFFFF", 6, 3, outline_colour="&H000F5DB8"),
            st("XQuote", 74, "&H00FFFFFF", 2.2, 1.4)]


def rrect(w: float, h: float, r: float) -> str:
    w, h, r = round(w), round(h), round(min(r, h / 2, w / 2))
    return (f"m {r} 0 l {w - r} 0 b {w} 0 {w} 0 {w} {r} l {w} {h - r} b {w} {h} {w} {h} {w - r} {h} "
            f"l {r} {h} b 0 {h} 0 {h} 0 {h - r} l 0 {r} b 0 0 0 0 {r} 0")


def circle(r: float) -> str:
    r = round(r)
    k = round(r * 0.5523)
    return (f"m 0 {-r} b {k} {-r} {r} {-k} {r} 0 b {r} {k} {k} {r} 0 {r} "
            f"b {-k} {r} {-r} {k} {-r} 0 b {-r} {-k} {-k} {-r} 0 {-r}")


class Canvas:
    def __init__(self, W: int, H: int):
        self.W, self.H, self.z = W, H, H / 1920
        self.lines: list[str] = []

    def ev(self, layer, a, b, style, tags, body=""):
        self.lines.append(f"Dialogue: {layer},{_t(a)},{_t(b)},{style},,0,0,0,,{{{tags}}}{body}")

    def panel(self, a, b, x, y, w, h, *, alpha="&H58&", accent=True, slide=36, delay=0):
        """Frosted dark glass panel with a gold accent bar; slides in from the left."""
        z = self.z
        d0 = int(delay * 1000)
        self.ev(20, a, b, "XPanel",
                rf"\an7\move({x - slide},{y},{x},{y},{d0},{d0 + 230})\p1\bord0\shad0\1c{INK}\1a{alpha}\blur1.2"
                rf"\fad(140,220)", rrect(w, h, 22 * z) + r"{\p0}")
        if accent:
            self.ev(21, a + .05 + delay, b, "XPanel",
                    rf"\an7\pos({x},{y + round(14 * z)})\p1\bord0\shad0\1c{GOLD}\fad(120,200)"
                    rf"\fscy10\t(0,260,\fscy100)", rrect(round(9 * z), h - round(28 * z), 4 * z) + r"{\p0}")

    def text(self, a, b, x, y, body, style="XText", *, an=7, extra=""):
        self.ev(22, a, b, style, rf"\an{an}\pos({round(x)},{round(y)})\fad(160,200){extra}", body)


def _beat_window(beat: dict, words: list[dict], scene_start: float, scene_end: float,
                 hook_end: float) -> tuple[float, float] | None:
    anchor = beat.get("anchor") or beat.get("text", "").split()[0] if beat.get("text") else ""
    t0 = None
    al = _tok(anchor)
    for w in words:
        if al and _tok(w["text"]) and _tok(w["text"])[0] == al[0]:
            t0 = float(w["start"]) - 0.08
            break
    if t0 is None:
        t0 = scene_start + 0.25
    t0 = max(t0, scene_start + 0.12, hook_end + 0.1)
    read = 1.6 + len(beat.get("text", "")) / 16.0
    if beat["type"] in ("quote",):
        read = 1.8 + len(beat["text"]) / 13.0
    dur = max(1.7, min(3.4, read))
    t1 = min(t0 + dur, scene_end - 0.10)
    if t1 - t0 < 1.0:
        return None
    return t0, t1


def _zone_y(zone: str, H: int, avoid: list[list[float]], faces: list[list[float]] | None = None) -> int:
    """Pick a y (top-left of a ~170px graphic) in the top or middle band, away from faces/subject."""
    options = [0.11, 0.17, 0.25, 0.36, 0.44] if zone == "top" else [0.36, 0.44, 0.25, 0.17, 0.11]
    best, score_best = options[0], 9e9
    for k, y in enumerate(options):
        y0, y1 = y, y + 0.10
        score = k * 0.08
        for b in avoid:
            score += max(0.0, min(y1, b[3]) - max(y0, b[1])) * max(0.0, b[2] - b[0]) * 4
        for b in faces or []:  # covering a face is the worst thing a graphic can do
            fb = [b[0], b[1] - (b[3] - b[1]) * .9, b[2], b[3] + (b[3] - b[1]) * .3]  # head-wear above
            score += max(0.0, min(y1, fb[3]) - max(y0, fb[1])) * 60
        if score < score_best:
            best, score_best = y, score
    return round(best * H)


def render_beat(cv: Canvas, beat: dict, a: float, b: float, *, zone: str, avoid: list[list[float]],
                target_box: list[float] | None, faces: list[list[float]] | None = None, spot=None):
    """Draw one beat. `spot(w, h, centre) -> (x, y)` (v4.3, layout.best_spot) puts it in empty space;
    without it the older top/middle zone rule is used."""
    W, H, z = cv.W, cv.H, cv.z
    kind, txt, sub = beat["type"], _safe(beat["text"], 90), _safe(beat.get("sub", ""), 40)
    y = _zone_y(zone, H, avoid, faces)
    margin = round(64 * z)

    def place(w, h, centre=False):
        if spot is not None:
            px, py = spot(round(w), round(h), centre)
            return (round((W - w) / 2) if centre else px), py
        return round((W - w) / 2), y

    if kind == "callout":
        # v4.3: a name chip in empty space. No ring: a ring on the wrong person (video 3) is worse
        # than no ring, and a ring over a face hides the face.
        size = 72
        tw = text_width(txt, size * z) + 150 * z
        th = 118 * z
        x, yy = place(tw, th)
        cv.panel(a, b, x, yy, tw, th, slide=24)
        hx, hy = x + 62 * z, yy + th / 2
        cv.ev(23, a + .1, b, "XPanel", rf"\an7\pos({round(hx)},{round(hy - 14 * z)})\p1\bord0\shad0\1c{GOLD}"
              rf"\fad(150,200)", circle(15 * z) + r"{\p0}")
        cv.ev(23, a + .1, b, "XPanel", rf"\an7\pos({round(hx - 26 * z)},{round(hy + 6 * z)})\p1\bord0\shad0\1c{GOLD}"
              rf"\fad(150,200)", rrect(52 * z, 30 * z, 14 * z) + r"{\p0}")
        cv.text(a + .15, b, x + 104 * z, yy + th / 2, txt, an=4, extra=rf"\fs{round(size * z)}")
        return
    if kind == "intro":
        # v5.2: a name plate the first time a person appears: title small in gold, the name large,
        # an inner gold frame with corner diamonds, letters settling in, a gold rule drawn under it
        size = 92 if text_width(txt, 92 * z) < W * 0.68 else 74
        tw = text_width(txt, size * z)
        sw = text_width(sub, 50 * z) + 12 * len(sub) * z if sub else 0
        w = min(W - 2 * margin, max(tw, sw) + 170 * z)
        h = (size * 1.3 + (62 if sub else 0) + 70) * z
        x, yy = place(w, h)
        cv.panel(a, b, x, yy, w, h, alpha="&H40&", accent=False, slide=30)
        ins = 13 * z
        cv.ev(21, a + .12, b, "XPanel", rf"\an7\pos({round(x + ins)},{round(yy + ins)})\p1\1a&HFF&"
              rf"\bord{max(1, round(2 * z))}\3c{GOLD}\3a&H30&\shad0\fad(220,220)",
              rrect(w - 2 * ins, h - 2 * ins, 14 * z) + r"{\p0}")
        d = 9 * z
        diamond = f"m 0 {round(-d)} l {round(d)} 0 l 0 {round(d)} l {round(-d)} 0"
        for cx_, cy_ in ((x + ins, yy + ins), (x + w - ins, yy + ins), (x + ins, yy + h - ins), (x + w - ins, yy + h - ins)):
            cv.ev(22, a + .2, b, "XPanel", rf"\an7\pos({round(cx_)},{round(cy_)})\p1\bord0\shad0\1c{GOLD}"
                  rf"\fscx10\fscy10\t(0,260,\fscx100\fscy100)\fad(120,220)", diamond + r"{\p0}")
        ty = yy + 34 * z
        if sub:
            cv.text(a + .18, b, x + w / 2, ty, sub, "XSmall", an=8,
                    extra=rf"\fs{round(50 * z)}\c{GOLD}")
            ty += 62 * z
        cv.text(a + .26, b, x + w / 2, ty, txt, "XText", an=8,
                extra=rf"\fs{round(size * z)}\fscx112\fscy112\t(0,420,\fscx100\fscy100)\blur3\t(0,300,\blur0)")
        ux0, ux1 = round(x + w / 2 - tw / 2), round(x + w / 2 + tw / 2)
        uy = round(ty + size * z * 1.22)
        cv.ev(21, a + .45, b, "XPanel", rf"\an7\pos({ux0},{uy})\p1\bord0\shad0\1c{GOLD}"
              rf"\clip({ux0},{uy - 4},{ux0},{uy + 12})\t(0,360,\clip({ux0},{uy - 4},{ux1},{uy + 12}))\fad(0,200)",
              rrect(ux1 - ux0, 5 * z, 2 * z) + r"{\p0}")
        return
    if kind == "chapter":
        # v5.2: a time jump ("तीन साल बाद") reads like a documentary chapter title: a dark band opens
        # from the centre, the words settle in from slightly larger, gold lines grow either side (never letter
        # spacing: it breaks Hindi letters into dotted circles)
        size = 84 if text_width(txt, 84 * z) < W * 0.6 else 68
        tw = text_width(txt, size * z)
        h = round(150 * z)
        y = place(W * 0.92, h, True)[1]
        cx = round(W / 2)
        cv.ev(18, a, b, "XPanel", rf"\an7\pos(0,{y})\p1\bord0\shad0\1c&H00100804&\1a&H58&"
              rf"\clip({cx},{y},{cx},{y + h})\t(0,320,\clip(0,{y},{W},{y + h}))\fad(0,260)", rrect(W, h, 1) + r"{\p0}")
        cv.text(a + .18, b, cx, y + h / 2, txt, "XText", an=5,
                extra=rf"\fs{round(size * z)}\fscx118\fscy118\t(0,600,\fscx100\fscy100)\blur4\t(0,320,\blur0)")
        gap = tw / 2 + 36 * z
        L = max(0.0, min(230 * z, W / 2 - gap - 50 * z))
        if L > 30 * z:
            ly = round(y + h / 2 - 2 * z)
            for side in (-1, 1):
                inner = round(cx + side * gap)
                outer = round(cx + side * (gap + L))
                lo, hi = min(inner, outer), max(inner, outer)
                grow = (rf"\clip({inner},{ly - 6},{inner},{ly + 10})\t(0,420,\clip({lo},{ly - 6},{hi},{ly + 10}))")
                cv.ev(21, a + .3, b, "XPanel", rf"\an7\pos({lo},{ly})\p1\bord0\shad0\1c{GOLD}{grow}\fad(0,240)",
                      rrect(hi - lo, 4 * z, 2 * z) + r"{\p0}")
                d = 8 * z
                cv.ev(22, a + .7, b, "XPanel", rf"\an7\pos({outer},{ly + round(2 * z)})\p1\bord0\shad0\1c{GOLD}"
                      rf"\fad(120,240)", f"m 0 {round(-d)} l {round(d)} 0 l 0 {round(d)} l {round(-d)} 0" + r"{\p0}")
        return
    if kind == "callout_ring" and target_box:
        bx0, by0, bx1, by1 = target_box
        cx, cy = (bx0 + bx1) / 2 * W, (by0 + by1) / 2 * H
        r = max(100 * z, min(240 * z, max((bx1 - bx0) * W, (by1 - by0) * H) * 0.8))
        cy = min(cy, H * 0.58)
        # lock-on ring: starts big and faint, snaps to the subject
        cv.ev(23, a, b, "XPanel", rf"\an7\pos({round(cx)},{round(cy)})\p1\1a&HFF&\bord{max(3, round(5 * z))}"
              rf"\3c{GOLD}\shad0\blur0.8\fscx170\fscy170\3a&HB0&\t(0,320,\fscx100\fscy100\3a&H00&)"
              rf"\fad(0,220)", circle(r) + r"{\p0}")
        cv.ev(23, a + .12, b, "XPanel", rf"\an7\pos({round(cx)},{round(cy)})\p1\1a&HFF&\bord{max(1, round(2 * z))}"
              rf"\3c{WHITE}\shad0\3a&H70&\fscx118\fscy118\fad(200,220)", circle(r) + r"{\p0}")
        size = 78
        tw = text_width(txt, size * z) + 80 * z
        lab_y = cy - r - 150 * z if cy - r - 150 * z > H * 0.08 else cy + r + 40 * z
        lab_y = min(lab_y, H * 0.55)
        lab_x = max(margin, min(W - margin - tw, cx - tw / 2))
        # leader line from ring to label, drawn with a wipe
        ly0, ly1 = (lab_y + 104 * z, cy - r) if lab_y < cy else (cy + r, lab_y)
        lx = round(cx)
        cv.ev(22, a + .18, b, "XPanel", rf"\an7\pos({lx - 2},{round(ly0)})\p1\bord0\shad0\1c{GOLD}"
              rf"\clip({lx - 4},{round(ly0)},{lx + 4},{round(ly0)})\t(0,260,\clip({lx - 4},{round(ly0)},{lx + 4},{round(ly1)}))"
              rf"\fad(0,200)", f"m 0 0 l {round(4 * z)} 0 l {round(4 * z)} {round(ly1 - ly0)} l 0 {round(ly1 - ly0)}"
              + r"{\p0}")
        cv.panel(a + .22, b, round(lab_x), round(lab_y), tw, 124 * z, slide=0)
        cv.text(a + .3, b, lab_x + 40 * z, lab_y + 16 * z, txt, extra=rf"\fs{round(size * z)}")
        return
    if kind in ("date", "stat"):
        big = txt
        size_big = 112 if text_width(big, 112) < W * 0.75 else 84
        w = max(text_width(big, size_big * z), text_width(sub, 52 * z)) + 160 * z
        h = (210 if sub else 160) * z
        x, y = place(w, h)
        cv.panel(a, b, x, y, w, h)
        icon_x, icon_y = x + 40 * z, y + 40 * z
        if kind == "date":  # calendar chip
            cv.ev(23, a + .1, b, "XPanel", rf"\an7\pos({round(icon_x)},{round(icon_y)})\p1\bord{max(2, round(3 * z))}"
                  rf"\3c{GOLD}\1a&HFF&\shad0\fad(150,200)", rrect(52 * z, 56 * z, 8 * z) + r"{\p0}")
            cv.ev(23, a + .1, b, "XPanel", rf"\an7\pos({round(icon_x)},{round(icon_y)})\p1\bord0\1c{GOLD}\shad0"
                  rf"\fad(150,200)", rrect(52 * z, 15 * z, 6 * z) + r"{\p0}")
        tx = x + 112 * z
        if kind == "stat" and re.fullmatch(r"[\d,]+", big.replace(" ", "")):
            target = int(big.replace(",", "").replace(" ", ""))
            steps = 9
            for k in range(steps):
                v = round(target * ((k + 1) / steps) ** 0.6)
                shown = f"{v:,}" if "," in big else str(v)
                end = a + .08 + 0.065 * (k + 1) if k < steps - 1 else b
                cv.ev(24, a + .08 + 0.065 * k, end, "XBig",
                      rf"\an7\pos({round(tx)},{round(y + 14 * z)})\fs{round(size_big * z)}"
                      + (r"\fad(120,0)" if k == 0 else (r"\fad(0,220)" if k == steps - 1 else "")), shown)
        else:
            cv.text(a + .08, b, tx, y + 14 * z, big, "XBig",
                    extra=rf"\fs{round(size_big * z)}\fscx85\fscy85\t(0,240,\fscx100\fscy100)")
        if sub:
            cv.text(a + .25, b, tx, y + 136 * z, sub, "XSmall")
        return
    if kind == "place":
        size = 80
        w = text_width(txt, size * z) + 160 * z
        x, y = place(w, 124 * z)
        cv.panel(a + .1, b, x, y, w, 124 * z)
        px, py = x + 56 * z, y + 26 * z
        pin = (f"m 0 {round(52 * z)} b {round(-30 * z)} {round(18 * z)} {round(-26 * z)} {round(-24 * z)} 0 {round(-24 * z)} "
               f"b {round(26 * z)} {round(-24 * z)} {round(30 * z)} {round(18 * z)} 0 {round(52 * z)}")
        cv.ev(24, a, b, "XPanel", rf"\an7\move({round(px)},{round(py - 120 * z)},{round(px)},{round(py + 18 * z)},0,260)"
              rf"\p1\bord0\shad0\1c{GOLD}\fad(80,200)", pin + r"{\p0}")
        cv.ev(25, a + .26, b, "XPanel", rf"\an7\pos({round(px)},{round(py + 12 * z)})\p1\bord0\shad0\1c{INK}"
              rf"\fad(80,200)", circle(9 * z) + r"{\p0}")
        cv.text(a + .2, b, x + 108 * z, y + 18 * z, txt, extra=rf"\fs{round(size * z)}")
        return
    if kind == "quote":
        lines = wrap(txt, 18, 3)
        size = 74
        w = max(text_width(l, size * z) for l in lines) + 150 * z
        w = min(w, W - 2 * margin)
        h = (94 * len(lines) + 80) * z
        x, y = place(w, h)
        cv.panel(a, b, x, y, w, h)
        cv.text(a + .05, b, x + 22 * z, y - 46 * z, "“", "XBig", extra=rf"\fs{round(150 * z)}")
        for k, line in enumerate(lines):
            cv.text(a + .25 + .35 * k, b, x + 74 * z, y + (34 + 94 * k) * z, line, "XQuote",
                    extra=r"\blur3\t(0,250,\blur0)")
        return
    if kind in ("source", "legend"):
        label = (sub or ("स्रोत" if kind == "source" else "मान्यता")) + "  •  " + txt
        size = 66
        w = text_width(label, size * z) + 100 * z
        x, yy = margin, round(H * getattr(cv, "lane", 0.075))
        cv.panel(a, b, x, yy, w, 112 * z, alpha="&H48&")
        dot = circle(9 * z)
        colour = GOLD if kind == "source" else "&H0066A0FF&"
        cv.ev(23, a + .1, b, "XPanel", rf"\an7\pos({round(x + 40 * z)},{round(yy + 56 * z)})\p1\bord0\shad0"
              rf"\1c{colour}\fad(150,200)", dot + r"{\p0}")
        cv.text(a + .12, b, x + 64 * z, yy + 12 * z, label, "XSmall", extra=rf"\fs{round(size * z)}")
        return
    if kind == "versus":
        parts = [p.strip() for p in txt.split("|")][:2]
        if len(parts) != 2:
            return
        size = 76
        cx = W / 2
        y = place(W * 0.9, 124 * z, True)[1]
        for k, p in enumerate(parts):
            w = text_width(p, size * z) + 60 * z
            x = cx - 70 * z - w if k == 0 else cx + 70 * z
            cv.panel(a + .1 * k, b, round(x), y, w, 124 * z, accent=False, slide=-40 if k else 40)
            cv.text(a + .15 + .1 * k, b, x + 30 * z, y + 16 * z, p, extra=rf"\fs{round(size * z)}")
        if beat.get("style") == "battle":  # v5.2: two sides of a battle meet under crossed swords
            from .fx_graphics import _sword
            sx, sy = round(cx), round(y + 92 * z)
            for ang in (-38, 38):
                cv.ev(26, a + .32, b, "XPanel", rf"\an7\pos({sx},{sy})\org({sx},{sy})\frz{ang}\p1"
                      rf"\bord{max(1, round(2 * z))}\3c{INK}\1c&H00E8E8F0&\shad{max(1, round(2 * z))}"
                      rf"\fscx170\fscy170\t(0,170,\fscx100\fscy100)\fad(0,220)", _sword(96 * z, 9 * z) + r"{\p0}")
            cv.ev(25, a + .45, min(b, a + 1.3), "XPanel", rf"\an7\pos({sx},{round(y + 56 * z)})\p1\1a&HFF&"
                  rf"\bord{max(2, round(4 * z))}\3c{GOLD}\shad0\fscx30\fscy30\t(0,800,\fscx130\fscy130\3a&HFF&)",
                  circle(60 * z) + r"{\p0}")
            return
        cv.ev(26, a + .3, b, "XPanel", rf"\an7\pos({round(cx)},{round(y + 56 * z)})\p1\bord0\shad0\1c{GOLD}"
              rf"\fscx40\fscy40\t(0,200,\fscx110\fscy110)\t(200,320,\fscx100\fscy100)\fad(0,200)",
              circle(52 * z) + r"{\p0}")
        cv.ev(27, a + .35, b, "XSmall", rf"\an5\pos({round(cx)},{round(y + 56 * z)})\fad(160,200)\c{INK}\bord0\shad0"
              rf"\fs{round(44 * z)}", "VS")
        if False:
            cv.text(a + .35, b, cx, y + 56 * z, "VS", "XSmall", an=5, extra=rf"\c{INK}\bord0\shad0\fs{round(44 * z)}")
        return
    if kind == "question":
        cx = W / 2
        y = place(W * 0.8, 270 * z, True)[1]
        cv.text(a, b, cx, y + 60 * z, "?", "XBig", an=5,
                extra=rf"\fs{round(220 * z)}\alpha&H30&" + "".join(
                    rf"\t({k * 600},{k * 600 + 300},\fscx112\fscy112)\t({k * 600 + 300},{k * 600 + 600},\fscx100\fscy100)"
                    for k in range(5)))
        # v4.0: a dark glass panel behind the phrase, so it stays readable over a crown or a bright sky
        tw = min(W * 0.9, text_width(txt, 74 * z) + 60 * z)
        cv.panel(a + .2, b, round(W / 2 - tw / 2), round(y + 160 * z), round(tw), round(100 * z), accent=False, slide=0)
        cv.text(a + .25, b, cx, y + 210 * z, txt, "XKey", an=5, extra=rf"\fs{round(74 * z)}")
        return
    # keyword
    size = 94 if text_width(txt, 94 * z) < W * 0.82 else 72
    tw = text_width(txt, size * z)
    y = place(tw + 60 * z, 150 * z, True)[1]
    cy = y + 60 * z
    cv.text(a, b, W / 2, cy, txt, "XKey", an=5,
            extra=rf"\fs{round(size * z)}\blur1.5\fscx70\fscy70\t(0,170,\fscx110\fscy110)\t(170,300,\fscx100\fscy100)")
    ux0, ux1 = round(W / 2 - tw / 2), round(W / 2 + tw / 2)
    uy = round(cy + size * z * 0.62)
    cv.ev(21, a + .15, b, "XPanel", rf"\an7\pos({ux0},{uy})\p1\bord0\shad0\1c{GOLD}"
          rf"\clip({ux0},{uy - 4},{ux0},{uy + 20})\t(0,320,\clip({ux0},{uy - 4},{ux1},{uy + 20}))\fad(0,200)",
          rrect(ux1 - ux0, 10 * z, 5 * z) + r"{\p0}")


def events(beat_plan: dict, scenes: list[dict], rc: dict, *, hook_end: float,
           skip_scenes: set[int] | None = None) -> tuple[list[str], list[str], set[int]]:
    """ASS style lines, dialogue lines, and the scene numbers that received a beat.

    scenes[i] carries 'audio' (duration + words relative to scene), optional 'intel' and 'shots'.
    """
    from . import layout
    from .shot_director import map_box
    W, H = int(rc.get("width", 1080)), int(rc.get("height", 1920))
    cv = Canvas(W, H)
    cv.lane = float(rc.get("tag_lane", 0.075))  # v5.0: lower when the top bar has two rows
    used: set[int] = set()
    offset = 0.0
    beats = beat_plan.get("beats", {}) if beat_plan else {}
    last_end = -1.0
    for i, shot in enumerate(scenes, 1):
        dur = float(shot["audio"]["duration"])
        start, end = offset, offset + dur
        offset = end
        if skip_scenes and i in skip_scenes:
            continue
        intel = shot.get("intel") or {}
        words = [{**w, "start": w["start"] + start, "end": w["end"] + start} for w in shot["audio"].get("words", [])]
        for beat in beats.get(str(i), []):
            win = _beat_window(beat, words, start, end, hook_end)
            if not win:
                continue
            a, b = win
            if a < last_end + 0.15:
                a = last_end + 0.15
                if b - a < 1.0:
                    continue
            # which camera shot is on screen at time a -> map boxes into it
            crop = None
            sl = shot.get("shots", []) or []
            want = b - a
            for k, s in enumerate(sl):
                s0, s1 = start + s["start"], start + s["start"] + s["dur"]
                if s0 - 1e-3 <= a < s1:
                    crop = s.get("crop")
                    # never run a graphic across a cut: stop at the shot end, or if that leaves too
                    # little time, move it to the start of the next camera set-up of this picture
                    if s1 - 0.06 - a < min(want, 1.5) and k + 1 < len(sl) and s1 + 0.05 - a <= 1.6:
                        n0, n1 = s1, start + sl[k + 1]["start"] + sl[k + 1]["dur"]
                        a = n0 + 0.05
                        b = min(a + want, n1 - 0.06, end - 0.10)
                        crop = sl[k + 1].get("crop")
                    else:
                        b = min(b, s1 - 0.06)
                    break
            if b - a < 0.9:
                continue
            avoid = [m for m in (map_box(f, crop) for f in intel.get("faces", [])) if m]
            subj = (intel.get("subject") or {}).get("box")
            msub = map_box(subj, crop) if subj else None
            if msub:
                avoid.append(msub)
            mfaces = [m for m in (map_box(f, crop) for f in intel.get("faces", [])) if m]
            boxes = layout.timeline_boxes(scenes, a, b)

            def spot(w, h, centre, _boxes=boxes):
                x_, y_, _c = layout.best_spot(W, H, w, h, _boxes, centre_only=centre)
                return x_, y_
            render_beat(cv, beat, a, b, zone=intel.get("text_zone", "top"), avoid=avoid, target_box=None,
                        faces=mfaces, spot=spot)
            used.add(i)
            last_end = b
    return styles(rc.get("caption_font", "Nirmala UI"), H), cv.lines, used


def hook_events(hook: str, rc: dict, y: int, end: float) -> list[str]:
    """Big, readable hook title on glass, sliding in; replaces the small v3.7 hook text."""
    W, H = int(rc.get("width", 1080)), int(rc.get("height", 1920))
    z = H / 1920
    cv = Canvas(W, H)
    lines = wrap(_safe(hook, 80), 17, 2)
    size = 96 if max(len(l) for l in lines) <= 15 else 86
    w = min(W - 90 * z, max(text_width(l, size * z) for l in lines) + 110 * z)
    h = (len(lines) * size * 1.32 + 52) * z
    x = round((W - w) / 2)
    top = round(min(max(y - h / 2, H * 0.07), H * 0.5))
    cv.panel(0.0, end, x, top, w, h, alpha="&H48&", slide=0)
    for k, line in enumerate(lines):
        cv.ev(22, 0.05 + 0.12 * k, end, "XText",
              rf"\an8\pos({W // 2},{round(top + 22 * z + k * size * 1.32 * z)})\fs{round(size * z)}"
              rf"\bord{max(2, round(3 * z))}\fad(120,220)\fscx88\fscy88\t(0,220,\fscx100\fscy100)"
              + (rf"\c{GOLD}" if k == len(lines) - 1 and len(lines) > 1 else ""), line)
    return cv.lines


def card_events(text: str, rc: dict, a: float, b: float, boxes=None) -> list[str]:
    """Fact card (date/place label) as a small glass tag at the top, instead of floating text.
    v4.2: `boxes` = what is on screen meanwhile (layout.timeline_boxes); a tag that would sit on a
    face or head moves to the emptiest spot instead."""
    W, H = int(rc.get("width", 1080)), int(rc.get("height", 1920))
    z = H / 1920
    cv = Canvas(W, H)
    txt = _safe(text, 60)
    size = 60
    w = text_width(txt, size * z) + 90 * z
    x, y = round((W - w) / 2), round(H * float(rc.get("tag_lane", 0.075)))
    if boxes:
        from . import layout
        if layout.face_cover(x, y, w, 102 * z, W, H, boxes) > 0.02:
            x, y, _ = layout.best_spot(W, H, w, 102 * z, boxes, y_min=0.06)
    cv.panel(a, b, x, y, w, 102 * z, alpha="&H48&")
    cv.text(a + .1, b, x + 46 * z, y + 13 * z, txt, "XSmall", extra=rf"\fs{round(size * z)}")
    return cv.lines
