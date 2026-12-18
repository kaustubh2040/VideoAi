"""v5.2 Simple story: History scripts are told as one plain story again.

The Razia Sultan video (v5.1) was correct but hard to follow: it was written as a debate ("क्या यह सच है या
लोककथा?"), named a historian and his book in the middle, and used court words (समकालीन, विवरण, अभिलेख,
भव्यता, प्रसंग). The v4.9 scripts the viewer liked told what happened, in order, in home Hindi.

This module keeps that style:
  * topics are picked with a story shape (mid-action story), not a myth-vs-fact debate;
  * extra writing rules go to the writer, the critic and the last read-aloud pass;
  * `problems()` finds debate framing, more than one "it is said", historians and books in the voice,
    hard words and very long sentences, so the plan loop rewrites them before any picture is made.
Pure rules: no extra AI calls.
"""
from __future__ import annotations

import re

# Formats that tell one story in time order. Debate formats (myth-buster, versus) and the "false lead"
# mystery made the History scripts hard to follow by ear.
STORY_SHAPES = {"mid-action story"}
DEFAULT_FORMAT = "mid-action story: one decision that changed history"

# Hard (court, textbook) words and the plain words a narrator would say instead.
HARD_WORDS = {
    "समकालीन": "उस समय के",
    "विवरण": "बातें / ब्योरा",
    "अभिलेख": "पुराने काग़ज़",
    "अभिलेखों": "पुराने काग़ज़ों",
    "भव्यता": "शान",
    "प्रसंग": "किस्सा",
    "ग्रंथ": "किताब",
    "ग्रंथों": "किताबों",
    "परंपराओं": "रिवाजों / किस्सों",
    "उपरांत": "बाद",
    "पश्चात": "बाद",
    "अत्यंत": "बहुत",
    "तत्पश्चात": "उसके बाद",
    "प्रतीत": "लगता",
    "संभवतः": "शायद",
    "किंवदंती": "किस्सा",
    "उल्लेख": "ज़िक्र",
    "आक्रमण": "हमला",
    "पराजित": "हराया",
    "विद्रोह": "बग़ावत",
    "षड्यंत्र": "साज़िश",
    "राज्याभिषेक": "गद्दी पर बैठना",
    "सिंहासनारूढ़": "गद्दी पर बैठे",
    "स्रोत": "सबूत",
}
HEDGES = re.compile(r"कहा\s+जाता|किस्सों\s+के\s+मुताबिक|मान्यता\s+है|माना\s+जाता|लोककथा|लोककथाओं|"
                    r"किंवदंती|कहते\s+हैं\s+कि")
DEBATE = re.compile(r"सच\s+(?:है\s+)?या|या\s+(?:सिर्फ़?\s+)?(?:एक\s+)?(?:लोककथा|किस्सा|कहानी)\s*\?|"
                    r"सच\s+इतिहास\s+और|इतिहास\s+और\s+लोककथा|सच्चाई\s+क्या|असली\s+सच|अलग-अलग\s+विवरण")
SOURCE_TALK = re.compile(r"इतिहासकार|अपनी\s+किताब|किताब\s+में\s+लिखा|ग्रंथों?\s+में|अभिलेखों?\s+में|"
                         r"फ़ारसी\s+ग्रंथ|फारसी\s+ग्रंथ|दस्तावेज़ों\s+में|रिकॉर्ड\s+में")
SENT = re.compile(r"[^।!?.]+[।!?.]?")
MAX_WORDS = 14

RULES = """
SIMPLE STORY (v5.2, this overrides every rule above that conflicts with it):
- Tell WHAT HAPPENED, in time order, like a grandparent telling a gripping true story. Never turn the video
  into a debate about whether it happened ('क्या यह सच है या लोककथा?', 'सच इतिहास और लोककथा के बीच',
  'अलग-अलग विवरण मिलते हैं'). Tell the best-documented version straight.
- No historians, books, chronicles or 'records' in the narration. Sources go in the description and the
  info cards only. A witness may appear only as a person in the story ('दरबार में खड़े एक सिपाही ने देखा...').
- At most ONE 'कहा जाता है' in the whole video. If a detail needs more hedging than that, leave it out.
- Home Hindi only. Never use: समकालीन, विवरण, अभिलेख, भव्यता, प्रसंग, ग्रंथ, उपरांत, पश्चात, अत्यंत,
  प्रतीत, संभवतः, उल्लेख. Say: उस समय के, बातें, पुराने काग़ज़, शान, किस्सा, किताब, बाद, बहुत, लगता, शायद, ज़िक्र.
- Each sentence at most 12-14 words and one idea. Each scene moves the story one step forward.
- Hook: the most gripping MOMENT or a bold, specific claim about the person. Keep the viewer with one clear
  question they want answered (what will she do? will he escape?) and answer it near the end.
"""

SMOOTH_RULES = ("- no debate about whether it happened, no historians, books or records in the voice: tell "
                "what happened;\n- at most one 'कहा जाता है' in the whole video;\n"
                "- replace hard words with home Hindi: " +
                ", ".join(f"{k} -> {v}" for k, v in list(HARD_WORDS.items())[:12]) + ";\n")

DETAIL_RULE = ("story details are kept only when the line itself says they are a tale ('कहा जाता है कि'), at "
               "most ONCE in the whole video; prefer removing a doubtful detail to hedging it, and never turn a "
               "line into a question about whether the story is true")


def enabled(cfg: dict) -> bool:
    return bool((cfg or {}).get("script", {}).get("simple_story", True))


def story_formats(formats: list[str], canonical) -> list[str]:
    """The configured formats that tell one story in time order (or the default story format)."""
    keep = [f for f in formats or [] if canonical(f) in STORY_SHAPES]
    return keep or [DEFAULT_FORMAT]


def _words(text: str) -> list[str]:
    return re.findall(r"[\w\u0900-\u097F]+", text or "")


def hard_words(text: str) -> list[str]:
    found = []
    for w in _words(text):
        if w in HARD_WORDS and w not in found:
            found.append(w)
    return found


def problems(plan: dict) -> list[str]:
    """STORY problems that cost one rewrite (they make the script hard to follow by ear)."""
    lines = [str(s.get("narration") or "") for s in plan.get("scenes") or []]
    text = " ".join(lines)
    out = []
    debate = [i + 1 for i, line in enumerate(lines) if DEBATE.search(line)]
    if debate:
        out.append(f"STORY: scenes {debate} argue whether the story is true; tell what happened, in order, "
                   "as one story (no 'सच है या लोककथा')")
    hedges = len(HEDGES.findall(text))
    if hedges > 1:
        out.append(f"STORY: {hedges} hedges ('कहा जाता है', 'लोककथा', 'मान्यता'); keep at most one, "
                   "drop the doubtful details instead")
    src = [i + 1 for i, line in enumerate(lines) if SOURCE_TALK.search(line)]
    if src:
        out.append(f"STORY: scenes {src} talk about historians, books or records; move sources to the "
                   "description and tell the story")
    hard = hard_words(text)
    if hard:
        out.append("STORY: hard words " + ", ".join(f"{w} (say {HARD_WORDS[w]})" for w in hard[:8]))
    long_ = [i + 1 for i, line in enumerate(lines)
             if any(len(_words(s)) > MAX_WORDS for s in SENT.findall(line))]
    if long_:
        out.append(f"STORY: scenes {long_} have a sentence over {MAX_WORDS} words; split it into two short ones")
    return out


def score(plan: dict) -> dict:
    """Numbers for the report: hedges, debate lines, source lines, hard words, average sentence length."""
    lines = [str(s.get("narration") or "") for s in plan.get("scenes") or []]
    text = " ".join(lines)
    sents = [s for line in lines for s in SENT.findall(line) if _words(s)]
    avg = sum(len(_words(s)) for s in sents) / len(sents) if sents else 0.0
    return {"hedges": len(HEDGES.findall(text)), "debate_lines": sum(bool(DEBATE.search(x)) for x in lines),
            "source_lines": sum(bool(SOURCE_TALK.search(x)) for x in lines), "hard_words": hard_words(text),
            "avg_words": round(avg, 1)}
