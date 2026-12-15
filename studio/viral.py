"""v4.4 viral story engine: six story formats with their own beats, three hooks, open loops, a loop
ending, and one distinct angle per video. Pure rules: no extra AI calls.

Based on what works on Shorts in late 2026: the voice and the strongest picture in the first second,
open loops that carry the viewer from beat to beat, and an ending that pays off the hook. v4.9: 50-60 seconds,
told as one continuous story in time order. The comment question lives in the pinned comment, not the narration.
"""
import difflib
import re

FORMATS = {
    "mystery reveal": {
        "match": ("mystery", "untold", "twist", "what really happened", "secret", "unsolved"),
        "beats": "1 HOOK: the strange fact or unanswered question, said as a claim. 2-3 CLUES: what people saw, "
                 "each line ends on a new question. 4 FALSE LEAD: the explanation everyone believed. "
                 "5-6 REVEAL: what the record actually shows. LAST: one line that answers the hook in its own words.",
    },
    "myth-buster": {
        "match": ("myth", "vs fact", "truth", "really"),
        "beats": "1 HOOK: the popular belief, stated confidently, then 'लेकिन...'. 2 WHY people believe it. "
                 "3-5 THE RECORD: what the sources say, attributed ('बर्नियर ने लिखा', 'दरबार के रिकॉर्ड'). "
                 "6 WHY it matters. LAST: the belief again, now seen differently (same key words as the hook).",
    },
    "mid-action story": {
        "match": ("decision", "changed history", "forgot", "moment", "story", "battle", "escape"),
        "beats": "1 HOOK: start in the middle of the action at the most tense moment. 2 WHO and what was at stake. "
                 "3-4 THE OBSTACLE, rising. 5 THE CHOICE or turn. 6 THE CLIMAX and what happened in the end. "
                 "LAST: one line on what it changed, all in time order.",
    },
    "you are there": {
        "match": ("day in the life", "you are", "pov", "travel", "imagine"),
        "beats": "Second person, the viewer is in the scene ('आप ... में खड़े हैं'). Never a character giving advice. "
                 "1 HOOK: where and when you are, one striking sight. 2-5 WHAT YOU SEE AND HEAR, one sense per beat, "
                 "each with a real recorded detail (from an eyewitness account). 6 THE DANGER or surprise. "
                 "LAST: the same place in a new light, echoing the hook.",
    },
    "number shock": {
        "match": ("surprising facts", "number", "biggest", "richest", "how much", "3 "),
        "beats": "1 HOOK: ONE huge, sourced number and what it means in today's terms. 2-3 HOW it was possible. "
                 "4-5 WHAT it cost or who paid. LAST: the same number again with its new meaning. "
                 "Only this one number is stressed; every other figure is said in plain words.",
    },
    "versus": {
        "match": ("vs", "versus", "rival", "compare", "two "),
        "beats": "1 HOOK: two sides and the stake ('एक तरफ़..., दूसरी तरफ़...'). 2-3 SIDE A strength. "
                 "4-5 SIDE B surprise. 6 WHO WON and why. LAST: one line that flips the hook's expectation.",
    },
}

HOOK_RULES = """HOOK (first spoken sentence, under 10 words, said from the very first second): pick ONE type and write
three different hooks in "hook_options" (types: bold specific claim, curiosity gap, middle of the action,
one shocking number, direct question to the viewer). Put the strongest one in "hook" and start scene 1 with it.
Never open with a greeting, the channel, a date alone or 'आज हम'.
OPEN LOOPS: every scene except the last ends on something unanswered that the next scene answers.
ENDING (v4.9): the last line closes the story: what finally happened, or what it changed, in one complete
sentence. It may echo a key word of the hook when that sounds natural, but never just repeats the hook or its date.
The last line never asks for likes, subscribes or comments;
put the comment question only in "pinned_comment" (a specific question, e.g. 'आप उस दिन दरबार में होते तो क्या करते?').
ANGLE: one sentence in "angle": what THIS video shows that others on the topic do not.
SOURCES IN THE VOICE: attribute at most 1-2 key claims to their source INSIDE a story sentence ('बर्नियर ने लिखा
कि...'), never as a separate sentence that stops the story, never to an AI or to 'experts'."""

CTA = re.compile(r"सब्सक्राइब|subscribe|लाइक|like\s+करें|कमेंट\s+(?:करें|में)|comment\s+below|फ़ॉलो|follow\s+करें|"
                 r"बेल\s+आइकन|शेयर\s+करें", re.I)
STOP = set("और का की के को में से है हैं था थी थे पर ने एक यह वह जो कि भी तो ही नहीं क्या कैसे क्यों कौन लेकिन "
           "उस इस उन इन अब तब जब हुआ हुई होता होती रहा रही गया गई दिया दी लिए साथ बाद पहले फिर बहुत".split())


def canonical(fmt: str) -> str:
    f = (fmt or "").lower()
    if f in FORMATS:
        return f
    for name, spec in FORMATS.items():
        if any(m in f for m in spec["match"]):
            return name
    return "mid-action story"


def prompt_block(fmt: str) -> str:
    name = canonical(fmt)
    return f"Story structure ({name}):\n{FORMATS[name]['beats']}\n{HOOK_RULES}"


def _tokens(text: str) -> list[str]:
    return [w for w in re.findall(r"[\wऀ-ॿ]+", str(text or "").lower()) if len(w) > 2 and w not in STOP]


def _first_sentence(text: str) -> str:
    return re.split(r"(?<=[.!?।])\s+", str(text or "").strip(), maxsplit=1)[0]


def loops_back(plan: dict) -> bool:
    scenes = plan.get("scenes") or []
    if len(scenes) < 2:
        return True
    hook = plan.get("hook") or scenes[0].get("narration", "")
    head = set(_tokens(hook)) | set(_tokens(scenes[0].get("narration", "")))
    last = set(_tokens(scenes[-1].get("narration", "")))
    return bool(head & last)


def problems(plan: dict) -> list[str]:
    """Soft retention notes (they ride along with a revision, never cost one on their own) and one hard rule:
    no call to action in the spoken ending."""
    out = []
    scenes = plan.get("scenes") or []
    if not scenes:
        return out
    first = _first_sentence(scenes[0].get("narration", ""))
    if len(first.split()) > 12:
        out.append(f"RETENTION: the first sentence is {len(first.split())} words; the hook must be under 10 words "
                   "and spoken in the first second")
    if CTA.search(scenes[-1].get("narration", "")):
        out.append("LOOP: the last line asks for likes/subscribes/comments; end on the story (echo the hook) and move "
                   "the question to pinned_comment")
    if not loops_back(plan):
        out.append("RETENTION: the last line does not answer the hook; end on what finally happened or what it "
                   "changed")
    if not str(plan.get("angle") or "").strip():
        out.append("VALUE: add an 'angle': one sentence on what this video shows that others on the topic do not")
    if len([o for o in plan.get("hook_options") or [] if isinstance(o, str) and o.strip()]) < 2:
        out.append("RETENTION: give 3 different hooks in hook_options and use the strongest")
    return out


def apply_best_hook(plan: dict, review: dict) -> bool:
    """If the critic picked another of the writer's hooks, swap it in locally (no new AI call)."""
    best = str(review.get("best_hook") or "").strip()
    opts = [o.strip() for o in plan.get("hook_options") or [] if isinstance(o, str)]
    old = str(plan.get("hook") or "").strip()
    scenes = plan.get("scenes") or []
    if not best or not old or best == old or best not in opts or not scenes:
        return False
    narr = scenes[0].get("narration", "")
    if old not in narr:
        return False
    scenes[0]["narration"] = narr.replace(old, best, 1)
    plan["hook"] = best
    plan["_hook_swapped"] = {"from": old, "to": best}
    return True


def angle_repeats(angle: str, recent: list[str], ratio: float = 0.72) -> str:
    a = re.sub(r"\W+", " ", str(angle or "").lower()).strip()
    if not a:
        return ""
    for r in recent:
        b = re.sub(r"\W+", " ", str(r or "").lower()).strip()
        if b and difflib.SequenceMatcher(None, a, b).ratio() > ratio:
            return r
    return ""


ABOUT_TEXT = ("Untold stories from Indian history, told in under a minute in Hindi. Every video is researched "
              "from eyewitness accounts, chronicles and historians, with sources in the description. Pictures are "
              "AI-generated reconstructions, marked as altered or synthetic content; narration and editing are "
              "planned for each story.")
