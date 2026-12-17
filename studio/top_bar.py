"""v5.0 Top bar (History): the question header and the stacking fact bar.

  question header  when the hook asks a question, a small header can keep that question at the top
                   for [explainer] question_header_seconds after the hook title has gone (v5.1: 0 by
                   default, so the question shows big in the hook and then leaves the screen clear)
  fact bar         numbers stay at the top as they are said ("5 लाख सैनिक · 26 साल"), building up a
                   small file of the story; at least two numbers in the video, at most four chips

Every word on screen is copied from the hook or the narration. Bare years are left to the timeline.
"""
from __future__ import annotations

import re

from .explainer import Canvas, GOLD, INK, _safe, rrect, text_width

QWORDS = re.compile(r"(^|\s)(क्या|कौन|कौनसा|क्यों|कैसे|कहाँ|कहां|किसने|किसका|किसकी|कब|कितने|कितना|कितनी)(\s|$)")
_DEV = str.maketrans("०१२३४५६७८९", "0123456789")
NUM = re.compile(r"\d")
UNITS = {"लाख", "हज़ार", "हजार", "करोड़", "करोड", "साल", "वर्ष", "बरस", "दिन", "घंटे", "घंटों", "महीने", "किलोमीटर",
         "किमी", "मील", "सैनिक", "सिपाही", "लोग", "लोगों", "हाथी", "घोड़े", "तोपें", "किले", "किलों", "जहाज़", "जहाज",
         "रुपये", "रुपए", "मोहरें", "गाँव", "गांव", "फीट", "मीटर", "टन", "प्रतिशत", "%", "बार", "सदी", "साल", "km"}
UNITS |= {"संतरी", "पहरेदार", "आदमी", "योद्धा", "मावले", "साथी", "सवार", "तोप", "कदम", "सीढ़ियाँ", "गज़"}
NUM_WORDS = {"दो", "तीन", "चार", "पाँच", "पांच", "छह", "छः", "सात", "आठ", "नौ", "दस", "बारह", "बीस", "पच्चीस", "तीस",
             "चालीस", "पचास", "साठ", "सत्तर", "अस्सी", "नब्बे", "डेढ़", "ढाई", "सौ", "हज़ार", "हजार", "लाख", "करोड़",
             "करोड", "सैकड़ों", "हज़ारों", "हजारों", "लाखों"}
WEAK_UNITS = {"लोग", "लोगों", "बार", "साथी", "आदमी", "कदम"}
BIG = {"सौ", "हज़ार", "हजार", "लाख", "करोड़", "करोड", "सैकड़ों", "हज़ारों", "हजारों", "लाखों"}
PUNCT = "।,.!?;:\"'“”‘’()"


def question_text(plan: dict) -> str:
    for key in ("hook_overlay", "hook"):
        t = _safe(str(plan.get(key) or ""), 60).strip()
        if t and len(t) <= 46 and ("?" in t or QWORDS.search(t)):
            return t if t.endswith("?") else t.rstrip(PUNCT + " ") + "?"
    return ""


def _clean(w: str) -> str:
    return w.strip(PUNCT)


def number_chips(scenes: list[dict], hook_end: float) -> list[dict]:
    """[{'text', 'start'}] from the spoken words: a number, plus its unit word when one follows."""
    chips, t0 = [], 0.0
    for s in scenes:
        words = (s.get("audio") or {}).get("words") or []
        for k, w in enumerate(words):
            tok = _clean(str(w.get("text", "")))
            plain = tok.translate(_DEV).replace(",", "")
            if tok in NUM_WORDS:  # spoken numbers: "डेढ़ सौ संतरी", "पाँच लाख सैनिक", "दस साल"
                if k and _clean(str(words[k - 1].get("text", ""))) in NUM_WORDS:
                    continue  # already part of the number before it
                run = [tok]
                while k + len(run) < len(words) and len(run) < 3 and \
                        _clean(str(words[k + len(run)].get("text", ""))) in NUM_WORDS:
                    run.append(_clean(str(words[k + len(run)].get("text", ""))))
                unit = _clean(str(words[k + len(run)].get("text", ""))) if k + len(run) < len(words) else ""
                if unit in UNITS and unit not in NUM_WORDS:
                    if not BIG & set(run) and unit in WEAK_UNITS:
                        continue  # "दो लोग" is talk, not a fact
                    run.append(unit)
                elif not BIG & set(run):
                    continue  # "दो" alone is too common to be a fact
                text = " ".join(run)
                start = t0 + float(w.get("start", 0))
                if start >= hook_end and not any(c["text"] == text for c in chips):
                    chips.append({"text": text, "start": round(start, 2)})
                continue
            if not NUM.search(plain) or not re.fullmatch(r"[\d.+]+", plain):
                continue
            nxt = _clean(str(words[k + 1].get("text", ""))) if k + 1 < len(words) else ""
            extra = []
            if nxt in UNITS:
                extra.append(nxt)
                nxt2 = _clean(str(words[k + 2].get("text", ""))) if k + 2 < len(words) else ""
                if nxt in ("लाख", "हज़ार", "हजार", "करोड़", "करोड") and nxt2 in UNITS:
                    extra.append(nxt2)
            elif re.fullmatch(r"1[0-9]{3}|20[0-9]{2}", plain):
                continue  # a bare year: the timeline shows it
            if not extra and len(plain) < 2:
                continue  # a lone small digit is rarely a fact worth keeping on screen
            text = " ".join([tok] + extra)
            start = t0 + float(w.get("start", 0))
            if start < hook_end or any(c["text"] == text for c in chips):
                continue
            chips.append({"text": text, "start": round(start, 2)})
        t0 += float((s.get("audio") or {}).get("duration", 0))
    return chips


def build(plan: dict, scenes: list[dict], rc: dict, cfg: dict | None = None, *, hook_end: float = 3.0,
          synth: dict | None = None, sfx_db: float = 0.0) -> dict:
    """Returns {'events': [ASS lines], 'cues': [...], 'tag_lane': fraction of H, 'question', 'chips'}."""
    ec = (cfg or {}).get("explainer", {})
    W, H = int(rc.get("width", 1080)), int(rc.get("height", 1920))
    cv = Canvas(W, H)
    z = cv.z
    total = sum(float((s.get("audio") or {}).get("duration", 0)) for s in scenes)
    last_start = total - float((scenes[-1].get("audio") or {}).get("duration", 0)) if scenes else total
    cues: list[dict] = []

    def cue(name, start, gain):
        if synth and name in synth:
            cues.append({"path": synth[name], "start": max(0.0, start), "gain_db": gain + sfx_db, "kind": "effect"})

    q = question_text(plan) if ec.get("question_header", True) and len(scenes) >= 3 else ""
    # v5.1: the hook title already shows the question big for the first seconds; a small copy that stayed
    # for the whole video read as clutter. 0 = hide it after the hook; a number keeps it that many seconds.
    hold = float(ec.get("question_header_seconds", 0) or 0)
    row_y = 0.030
    if q and hold > 0 and last_start - hook_end > 6:
        fs = round(46 * z)
        w = min(W - 120 * z, text_width(q, fs) + 70 * z)
        h = fs * 1.5
        x, y = round((W - w) / 2), round(H * row_y)
        a, b = hook_end + 0.15, min(last_start + 0.25, hook_end + 0.15 + max(1.5, hold))
        flip = r"\t(" + str(int((b - a - 0.3) * 1000)) + "," + str(int((b - a) * 1000)) + r",\frx90)"
        cv.ev(20, a, b, "XPanel", rf"\an7\pos({x},{y})\p1\bord{max(1, round(2 * z))}\3c{GOLD}\3a&H40&\shad0"
              rf"\1c{INK}\1a&H40&\fscy0\t(0,220,\fscy100){flip}", rrect(w, h, h / 2) + r"{\p0}")
        cv.ev(22, a + .1, b, "XText", rf"\an5\pos({W // 2},{round(y + h / 2)})\fs{fs}\bord{max(1, round(2 * z))}"
              rf"\fad(150,0){flip}", q)
        cue("swoosh_low", a, -22)
        row_y = 0.072
    else:
        q = ""
    chips = number_chips(scenes, hook_end) if ec.get("fact_bar", True) else []
    shown = []
    fs = round(42 * z)
    h = fs * 1.5
    x = 46 * z
    for c in chips[:4]:
        label = _safe(c["text"], 22)
        w = text_width(label, fs) + 44 * z
        if x + w > W - 46 * z:
            break
        shown.append((c, label, x, w))
        x += w + 14 * z
    if len(shown) < 2:  # one chip alone is not a fact bar
        shown = []
    y = round(H * row_y)
    for c, label, x, w in shown:
        a, b = c["start"], total - 0.3
        pop = r"\fscx40\fscy40\t(0,180,\fscx100\fscy100)"
        cv.ev(20, a, b, "XPanel", rf"\an7\pos({round(x)},{y})\p1\bord0\shad0\1c{GOLD}\1a&H18&{pop}\fad(80,250)",
              rrect(w, h, 14 * z) + r"{\p0}")
        cv.ev(22, a + .05, b, "XText", rf"\an5\pos({round(x + w / 2)},{round(y + h / 2)})\fs{fs}\1c{INK}"
              rf"\bord0\shad0{pop}\fad(80,250)", label)
        cue("tick", a, -16)
    lane = 0.075
    if q and shown:
        lane = 0.118
    return {"events": cv.lines, "cues": cues, "tag_lane": lane, "question": q,
            "chips": [c["text"] for c, *_ in shown]}

