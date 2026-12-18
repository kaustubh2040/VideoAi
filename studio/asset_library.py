"""v4.3 Asset library: 22 reusable animated assets (v5.2: + fort, diya), each tied to the words that call for it.

The owner asked for assets that are not made for one video but come back "whenever that thing,
that script, that word comes". Every asset here is generic: the effects director finds its trigger
words in any narration, puts it on the exact spoken word, places it in empty space away from faces
(layout.py) and plays its own sound. Everything is drawn or synthesised on the user's PC (ASS
vectors, numpy particles, FFmpeg maths): no stock clips, no music, no licence, no Content ID.

  icons (vector badge on a see-through glass card, label copied from the narration)
     counter    a big number counts up: "बीस लाख", "पाँच टन", "5000 सैनिक"
     calendar   calendar pages flip to a date: "15 अगस्त", "उस तारीख"
     hourglass  sand runs down: years pass, waiting ("सालों तक", "इंतज़ार")
     scales     a balance swings: trade, price, justice ("सौदा", "इंसाफ़")
     scroll     a parchment unrolls: a royal order, a letter ("फ़रमान", "चिट्ठी")
     seal       a wax seal stamps down: a treaty, an agreement ("संधि", "मुहर")
     crown      a crown drops and settles: a coronation ("ताज", "गद्दी पर बैठे")
     ship       a ship sails over waves: ships, ports, the sea ("जहाज़", "बंदरगाह")
     army       soldier icons march in row by row: an army ("सेना", "फ़ौज")
     magnifier  a lens sweeps over a page: proof, a secret, a spy ("सबूत", "जासूस")
     bars       prison bars slam down: prison, arrest ("कैद", "गिरफ़्तार")
     quill      a quill writes a line: writing, a book, a chronicle ("लिखा", "किताब")
     bell       a temple bell swings with sound rings ("मंदिर", "आरती")
     stamp      a red stamp: myth or truth ("मिथक", "अफ़वाह", "सच यह है")
     fort       v5.2: a hill fort rises, its flag waves: a fort, a siege ("किला", "दुर्ग", "घेराबंदी")
     diya       v5.2: an oil lamp is lit and its flame flickers ("दीया", "दीपक", "ज्योत")
  overlays (transparent particle clip, particles.py)
     coins      gold coins tumble down ("सोने", "खज़ाना")
     petals     petals drift down ("जश्न", "स्वागत", "विजय")
     arrows     two volleys of arrows ("तीर", "तीरंदाज़")
     slash      a sword swipe with sparks ("तलवार", "जंग")
  screen (applied to the picture itself in the final pass, render.screen_filter)
     cannon     white flash + camera shake + smoke ("तोप", "धमाका")
     heartbeat  the frame edges darken red and pulse ("डर", "साज़िश", "ख़तरा")

Rules: one asset at a time, each asset at most once per video, never on figurative speech
("बिजली बनकर"), a label is always words copied from the narration.
"""
from __future__ import annotations

import math
import re

from .explainer import Canvas, GOLD, INK, WHITE, _safe, circle, rrect, text_width

ICON, OVERLAY, SCREEN = "icon", "overlay", "screen"
RED_INK = "&H002A2AC8&"
PARCH = "&H0098C8E8&"
WOOD = "&H00305070&"

_DEV = str.maketrans("०१२३४५६७८९", "0123456789")
NUM = {"एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5, "छह": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
       "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14, "पंद्रह": 15, "सोलह": 16, "सत्रह": 17, "अठारह": 18,
       "उन्नीस": 19, "बीस": 20, "पच्चीस": 25, "तीस": 30, "चालीस": 40, "पचास": 50, "साठ": 60, "सत्तर": 70,
       "अस्सी": 80, "नब्बे": 90, "सौ": 100, "डेढ़": 1.5, "ढाई": 2.5}
SCALE_WORDS = {"सौ": 100, "हज़ार": 1000, "हजार": 1000, "लाख": 100000, "करोड़": 10 ** 7, "करोड": 10 ** 7}
COUNTABLE = ("लाख|करोड़|करोड|हज़ार|हजार|टन|किलो|मन|सैनिक|सैनिकों|सिपाही|हाथी|हाथियों|घोड़े|घोड़ों|जहाज़|जहाज|"
             "तोपें|तोपों|लोग|लोगों|रुपये|रुपए|मोहरें|अशर्फ़ियाँ|अशर्फियां|सिक्के|किलोमीटर|मील|कोस|गज|मज़दूर|मजदूर|"
             "कारीगर|बंदूकें|नावें|ऊँट|ऊंट")

# id: (kind, trigger regex on the narration, score, window seconds, sounds [(name, offset, gain)])
ASSETS: dict[str, dict] = {
    "counter": {"kind": ICON, "re": None, "score": 2.6, "secs": 2.6,
                "sounds": [("tick", 0.35, -20), ("tick", 0.5, -20), ("tick", 0.65, -20), ("tick", 0.8, -20),
                           ("pop", 1.05, -14)]},
    "calendar": {"kind": ICON, "re": r"(\d{1,2}|" + "|".join(k for k in NUM if NUM[k] == int(NUM[k])) +
                 r")\s+(जनवरी|फ़रवरी|फरवरी|मार्च|अप्रैल|मई|जून|जुलाई|अगस्त|सितंबर|सितम्बर|अक्टूबर|अक्तूबर|नवंबर|नवम्बर|"
                 r"दिसंबर|दिसम्बर)|तारीख़|तारीख", "score": 2.4, "secs": 2.6,
                 "sounds": [("paper", 0.3, -15), ("paper", 0.75, -17), ("pop", 1.25, -15)]},
    "hourglass": {"kind": ICON, "re": r"सालों तक|सालों बाद|बरसों|वर्षों तक|वर्षों बाद|सदियों|दशकों|इंतज़ार|इंतजार|"
                  r"धीरे-धीरे", "score": 2.0, "secs": 2.8, "sounds": [("sand", 0.2, -16), ("chime", 2.0, -20)]},
    "scales": {"kind": ICON, "re": r"सौदा|सौदे|क़ीमत|कीमत|तौल|न्याय|इंसाफ़|इंसाफ|मोलभाव",  # v5.1: a trader is not a scale
               "score": 2.2, "secs": 2.6, "sounds": [("coin", 0.5, -18), ("clank", 1.1, -22)]},
    "scroll": {"kind": ICON, "re": r"फ़रमान|फरमान|चिट्ठी|चिट्ठियाँ|ख़त|\bखत\b|संदेश|हुक्मनामा|हुक्म|आदेश दिया|घोषणा",
               "score": 2.4, "secs": 2.8, "sounds": [("paper", 0.15, -14), ("swoosh_low", 0.25, -20)]},
    "seal": {"kind": ICON, "re": r"संधि|समझौता|समझौते|मुहर|दस्तख़त|दस्तखत|मंज़ूरी|मंजूरी|करार", "score": 2.4,
             "secs": 2.4, "sounds": [("stamp", 0.42, -10)]},
    "crown": {"kind": ICON, "re": r"राज्याभिषेक|ताजपोशी|\bताज\b|राजगद्दी|गद्दी पर|सिंहासन|(?:बादशाह|राजा|सम्राट|सुल्तान|रानी)"
              r"\s+बन(?:े|ा|ी)", "score": 2.5, "secs": 2.6, "sounds": [("swoosh_low", 0.1, -20), ("shimmer", 0.5, -14)]},
    "ship": {"kind": ICON, "re": r"जहाज़|जहाज|जहाजों|बेड़ा|बेड़े|बंदरगाह|समुद्र|समंदर|नावों|\bनाव\b", "score": 2.4,
             "secs": 3.0, "sounds": [("waves", 0.0, -18)]},
    "army": {"kind": ICON, "re": r"सेना|सैनिक|सैनिकों|फ़ौज|फौज|लश्कर|सिपाही|सिपाहियों|टुकड़ी", "score": 2.2, "secs": 2.6,
             "sounds": [("drum", 0.25, -14)]},
    "magnifier": {"kind": ICON, "re": r"सबूत|जाँच|जांच|रहस्य|राज़|जासूस|जासूसी|सुराग|पता लगा|पता चला|खोज निकाला",
                  "score": 2.3, "secs": 2.6, "sounds": [("swoosh_low", 0.3, -20), ("chime", 1.4, -20)]},
    "bars": {"kind": ICON, "re": r"क़ैद|कैद|जेल|कारागार|बंदी बना|ज़ंजीर|जंजीर|गिरफ़्तार|गिरफ्तार|कालकोठरी",
             "score": 2.5, "secs": 2.4, "sounds": [("clank", 0.35, -12)]},
    "quill": {"kind": ICON, "re": r"लिखा|लिखी|लिखे|लिखता|लिखते|लिखकर|किताब|ग्रंथ|कविता|दस्तावेज़|दस्तावेज|डायरी|"
              r"इतिहासकार|पांडुलिपि|रोज़नामचा|रोजनामचा", "score": 2.1, "secs": 2.6, "sounds": [("scratch", 0.3, -16)]},
    "bell": {"kind": ICON, "re": r"मंदिर|पूजा|आरती|घंटी|घंटा बजा|घंटे बज", "score": 2.0, "secs": 2.6,
             "sounds": [("bell", 0.3, -8)]},
    "stamp": {"kind": ICON, "re": r"मिथक|झूठ|अफ़वाह|अफवाह|हक़ीक़त|हकीकत|सच यह|सच तो|सच्चाई", "score": 2.3,
              "secs": 2.4, "sounds": [("stamp", 0.4, -10)]},
    "coins": {"kind": OVERLAY, "re": r"सोने (?:का|की|के|से|में|और)|का सोना|सोना-चाँदी|सोना था|खज़ाना|खजाना|ख़ज़ाना|"
              r"खज़ाने|खजाने|सिक्के|सिक्कों|अशर्फ़ी|अशर्फी|मोहरें|दौलत|हीरे|जवाहरात", "score": 2.6, "secs": 2.4,
              "sounds": [("coin", 0.15, -14), ("coin", 0.9, -18)]},
    "petals": {"kind": OVERLAY, "re": r"जश्न|उत्सव|स्वागत|शादी|विवाह|त्योहार|त्यौहार|विजय|फूल बरसा|फूलों से", "score": 2.2,
               "secs": 2.8, "sounds": [("shimmer", 0.1, -20)]},
    "arrows": {"kind": OVERLAY, "re": r"तीरों|तीरंदाज़|तीरंदाज|\bतीर\b|बाणों|\bबाण\b|धनुष", "score": 2.6, "secs": 2.0,
               "sounds": [("arrows", 0.05, -14), ("arrows", 0.75, -16)]},
    "slash": {"kind": OVERLAY, "re": r"तलवार|तलवारें|तलवारों|भिड़ंत|लड़ाई|\bजंग\b|युद्ध", "score": 2.3, "secs": 1.0,
              "sounds": [("shing", 0.02, -12)]},
    "cannon": {"kind": SCREEN, "re": r"तोप|तोपें|तोपों|धमाका|धमाके|विस्फोट|गोले|बारूद", "score": 2.8, "secs": 1.6,
               "sounds": [("boom", 0.0, -6)]},
    "heartbeat": {"kind": SCREEN, "re": r"\bडर\b|डरते|ख़तरा|खतरा|ख़तरे|खतरे|साज़िश|साजिश|धोखा|ज़हर|जहर|दहशत|ख़ौफ़|खौफ",
                  "score": 2.3, "secs": 2.6, "sounds": [("heartbeat", 0.1, -8), ("heartbeat", 0.95, -9),
                                                        ("heartbeat", 1.8, -10)]},
}
# v5.2: two more history icons, each with period sounds
ASSETS["fort"] = {"kind": ICON, "re": r"किला|किले|क़िला|क़िले|दुर्ग|गढ़|घेराबंदी|घेरा डाल|क़िलेदार|किलेदार",
                  "score": 2.4, "secs": 2.8, "sounds": [("drum_low", 0.3, -14), ("cloth_swish", 0.9, -18)]}
ASSETS["diya"] = {"kind": ICON, "re": r"दीया|दीये|दीपक|दिया जला|दीप जला|ज्योत|ज्योति|मशाल जला|चिराग़|चिराग",
                  "score": 2.1, "secs": 2.6, "sounds": [("fire_small", 0.2, -20), ("bell_soft", 0.6, -22)]}
assert len(ASSETS) == 22
_COMPILED = {k: re.compile(v["re"]) for k, v in ASSETS.items() if v["re"]}
# words that only look like a trigger ("बिजली बनकर", "दिल में डर नहीं")
FIGURATIVE = re.compile(r"(डर नहीं|बेखौफ|बेख़ौफ़|निडर|सोने (?:चला|चली|गया|गई|गए|जा)|घंटों|मंदिर जैसा|ताज महल|ताजमहल)")
_COUNT_RE = re.compile(r"((?:\d[\d,.]*|" + "|".join(sorted(NUM, key=len, reverse=True)) + r")(?:\s+(?:" +
                       "|".join(SCALE_WORDS) + r"))?)\s+(" + COUNTABLE + r")(?:\s+(\S+))?")


def parse_count(text: str) -> dict | None:
    """'बीस लाख रुपये' -> {'value': 20, 'unit': 'लाख', 'noun': 'रुपये', 'anchor': 'बीस', 'phrase': 'बीस लाख रुपये'}.
    The number shown is the spoken one ('20 लाख'), never converted into new digits."""
    t = str(text).translate(_DEV)
    for m in _COUNT_RE.finditer(t):
        num_part, unit = m.group(1), m.group(2)
        toks = num_part.split()
        head = toks[0].replace(",", "")
        if re.fullmatch(r"1[0-9]{3}|20[0-9]{2}", head) and len(toks) == 1:
            continue  # a year, not an amount
        try:
            value = float(head) if head[0].isdigit() else float(NUM[head])
        except (ValueError, KeyError):
            continue
        if value < 3 and len(toks) == 1 and unit not in SCALE_WORDS:
            continue  # "एक सैनिक", "दो लोग" are not figures worth animating
        scale = toks[1] if len(toks) > 1 else (unit if unit in SCALE_WORDS else "")
        noun = (m.group(3) or "").strip(",।.!?") if unit in SCALE_WORDS else unit
        phrase = " ".join([num_part, unit] if unit not in toks else [num_part])
        return {"value": value, "scale": scale, "noun": noun, "anchor": toks[0],
                "phrase": phrase.strip(), "digits": head[0].isdigit()}
    return None


# v5.1: icons that read as clutter on their own; the army still shows through the counter ("एक लाख सैनिक")
ALONE_OFF = {"army"}


def detect(text: str, prompt: str = "") -> list[dict]:
    """Asset candidates for one scene: [{'asset','kind','score','anchor','label'}], best first."""
    raw = str(text or "")
    clean = FIGURATIVE.sub(" ", raw)
    out = []
    cnt = parse_count(clean)
    if cnt:
        out.append({"asset": "counter", "kind": ICON, "score": ASSETS["counter"]["score"], "anchor": cnt["anchor"],
                    "label": cnt["noun"] if cnt["noun"] and cnt["noun"] in raw else "", "count": cnt})
    for k, rx in _COMPILED.items():
        if k in ALONE_OFF:
            continue
        m = rx.search(clean)
        if not m:
            continue
        word = m.group(0).strip()
        anchor = max(word.split(), key=len)
        label = _label_for(k, raw, m)
        sc = ASSETS[k]["score"]
        if k == "army" and cnt:
            sc -= 0.6  # the counter already says "एक लाख सैनिक"
        out.append({"asset": k, "kind": ASSETS[k]["kind"], "score": sc, "anchor": anchor, "label": label})
    return sorted(out, key=lambda c: -c["score"])


def _label_for(asset: str, text: str, m: re.Match) -> str:
    """Short label copied from the narration (1-3 words around the trigger) or '' for a pure picture."""
    if asset in ("coins", "petals", "arrows", "slash", "cannon", "heartbeat", "bell", "army", "diya"):
        return ""
    if asset == "stamp":
        w = m.group(0).split()[0]
        return {"सच्चाई": "सच्चाई", "हक़ीक़त": "हक़ीक़त", "हकीकत": "हकीकत"}.get(w, w if w != "सच" else "सच")
    # the spoken trigger itself ("संधि", "शाही फ़रमान" -> "फ़रमान"): neighbouring words made odd labels
    return _safe(m.group(0).strip(",।.!?…'\" "), 28)


# ------------------------------------------------------------------ drawing (ASS vectors)
CARD = 0.30  # icon card side, share of the screen width


def box(cv: Canvas, item: dict) -> tuple[int, int]:
    """Width and height (px) of an icon card with its label, for layout.best_spot."""
    z = cv.z
    S = round(cv.W * CARD)
    label = _safe(item.get("label", ""), 28)
    if item.get("asset") == "stamp":
        return S, S
    if item.get("asset") == "counter":
        txt = counter_text(item.get("count") or {})
        w = max(S, text_width(txt, 112 * z) + 80 * z, text_width(label, 60 * z) + 60 * z)
        return round(w), round(S * 0.62 + (86 * z if label else 0))
    w = max(S, text_width(label, 60 * z) + 60 * z) if label else S
    return round(w), round(S + (96 * z if label else 0))


def counter_text(c: dict) -> str:
    v = c.get("value", 0)
    num = f"{v:g}" if c.get("digits") else f"{v:g}"
    return f"{num} {c.get('scale', '')}".strip()


def _glass(cv: Canvas, a, b, x, y, w, h):
    z = cv.z
    cv.ev(18, a, b, "XPanel", rf"\an7\pos({x},{y})\p1\bord{max(1, round(2 * z))}\3c{GOLD}\3a&H50&\1c&H00302314&"
          rf"\1a&H88&\shad0\blur1\fscx92\fscy92\t(0,240,\fscx100\fscy100)\fad(200,260)", rrect(w, h, 22 * z) + r"{\p0}")


def _label(cv: Canvas, a, b, x, y, w, label):
    if not label:
        return
    z = cv.z
    fs = round(60 * z)
    tw = min(w, text_width(label, fs) + 50 * z)
    lx = x + (w - tw) / 2
    cv.panel(a, b, round(lx), round(y), round(tw), round(fs * 1.4), alpha="&H40&", accent=False, slide=0)
    cv.text(a + .06, b, lx + tw / 2, y + fs * 0.7, label, "XText", an=5, extra=rf"\fs{fs}")


def _ev(cv, layer, a, b, tags, shape):
    cv.ev(layer, a, b, "XPanel", r"\an7" + tags, shape + r"{\p0}")


def _poly(pts, ox=0.0, oy=0.0) -> str:
    p = [(round(x + ox), round(y + oy)) for x, y in pts]
    return f"m {p[0][0]} {p[0][1]} l " + " ".join(f"{x} {y}" for x, y in p[1:])


def draw(cv: Canvas, item: dict, a: float, b: float, x: int, y: int, scale: float = 1.0) -> None:
    """Draw one icon asset with its card at (x, y)."""
    z = cv.z * scale
    asset = item["asset"]
    w, h = box(cv, item)
    w, h = round(w * scale), round(h * scale)
    S = round(cv.W * CARD * scale)
    if asset == "stamp":
        draw_stamp(cv, item, a, b, x, y, scale)
        return
    if asset == "counter":
        _glass(cv, a, b, x, y, w, round(S * 0.62))
        c = item.get("count") or {}
        target = float(c.get("value", 0))
        unit = c.get("scale", "")
        steps = 10
        cx, cy = x + w / 2, y + S * 0.31
        for k in range(steps):
            v = target * ((k + 1) / steps) ** 0.55
            shown = (f"{round(v):,}" if target >= 1 and float(target).is_integer() else f"{v:.1f}") + (f" {unit}" if unit else "")
            t0, t1 = a + .15 + 0.07 * k, (a + .15 + 0.07 * (k + 1) if k < steps - 1 else b)
            cv.ev(24, t0, t1, "XBig", rf"\an5\pos({round(cx)},{round(cy)})\fs{round(112 * z)}"
                  + (r"\fad(120,0)" if k == 0 else (r"\fad(0,240)\t(0,160,\fscx112\fscy112)\t(160,320,\fscx100\fscy100)"
                                                    if k == steps - 1 else "")), shown)
        _label(cv, a + .9, b, x, y + S * 0.62 + 10 * z, w, item.get("label", ""))
        return
    _glass(cv, a, b, x + (w - S) // 2, y, S, S)
    ox, oy = x + w / 2, y + S / 2        # icon centre
    u = S / 300                           # drawing unit: icons are designed on a 300 px card
    fn = _ICONS.get(asset)
    if fn:
        fn(cv, a, b, ox, oy, u)
    _label(cv, a + .35, b, x, y + S + 12 * z, w, item.get("label", ""))


def _calendar(cv, a, b, ox, oy, u):
    bw, bh = 170 * u, 170 * u
    x0, y0 = ox - bw / 2, oy - bh / 2 + 10 * u
    _ev(cv, 20, a + .1, b, rf"\pos({round(x0)},{round(y0)})\p1\bord{max(2, round(3 * u))}\3c{GOLD}\1c{WHITE}\1a&H10&\shad0"
        r"\fad(150,250)", rrect(bw, bh, 14 * u))
    _ev(cv, 21, a + .1, b, rf"\pos({round(x0)},{round(y0)})\p1\bord0\1c{RED_INK}\shad0\fad(150,250)", rrect(bw, 44 * u, 12 * u))
    for k in (0.28, 0.72):
        _ev(cv, 22, a + .1, b, rf"\pos({round(x0 + bw * k - 8 * u)},{round(y0 - 18 * u)})\p1\bord0\1c{GOLD}\shad0\fad(150,250)",
            rrect(16 * u, 38 * u, 8 * u))
    for k in range(3):  # three pages tear off and fly up
        t0 = .35 + .32 * k
        _ev(cv, 23 + k, a + .1, a + t0 + .3,
            rf"\move({round(x0 + 10 * u)},{round(y0 + 54 * u)},{round(x0 + 10 * u)},{round(y0 - 90 * u)},{round(t0 * 1000)},"
            rf"{round(t0 * 1000 + 300)})\p1\bord0\1c&H00E8F0F4&\shad0\fad(0,200)", rrect(bw - 20 * u, bh - 64 * u, 6 * u))
    for k in range(3):  # lines of the final page
        _ev(cv, 22, a + 1.3, b, rf"\pos({round(x0 + 26 * u)},{round(y0 + 74 * u + k * 28 * u)})\p1\bord0\1c&H00888888&"
            r"\shad0\fad(200,250)", rrect(bw - 52 * u, 8 * u, 4 * u))


def _hourglass(cv, a, b, ox, oy, u):
    hw, hh = 70 * u, 100 * u
    top = _poly([(-hw, -hh), (hw, -hh), (0, -6 * u)], ox, oy)
    bot = _poly([(0, 6 * u), (hw, hh), (-hw, hh)], ox, oy)
    frame = rf"\pos(0,0)\p1\bord{max(2, round(4 * u))}\3c{GOLD}\1a&HFF&\shad0\fad(150,250)"
    _ev(cv, 22, a, b, frame, top)
    _ev(cv, 22, a, b, frame, bot)
    for yy in (-hh - 10 * u, hh):
        _ev(cv, 23, a, b, rf"\pos({round(ox - hw - 14 * u)},{round(oy + yy)})\p1\bord0\1c{WOOD}\shad0\fad(150,250)",
            rrect(2 * hw + 28 * u, 12 * u, 5 * u))
    run = round(max(1.2, min(2.2, b - a - .6)) * 1000)
    sand = "&H004AB4E8&"
    # top sand drains (clip moves down), bottom sand piles up (clip moves up)
    _ev(cv, 21, a + .1, b, rf"\pos(0,0)\p1\bord0\1c{sand}\shad0\clip({round(ox - hw)},{round(oy - hh + 20 * u)},"
        rf"{round(ox + hw)},{round(oy)})\t(0,{run},\clip({round(ox - hw)},{round(oy - 8 * u)},{round(ox + hw)},{round(oy)}))"
        r"\fad(150,250)", top)
    _ev(cv, 21, a + .1, b, rf"\pos(0,0)\p1\bord0\1c{sand}\shad0\clip({round(ox - hw)},{round(oy + hh)},"
        rf"{round(ox + hw)},{round(oy + hh)})\t(0,{run},\clip({round(ox - hw)},{round(oy + 40 * u)},{round(ox + hw)},"
        rf"{round(oy + hh)}))\fad(150,250)", bot)
    _ev(cv, 21, a + .1, a + .1 + run / 1000, rf"\pos({round(ox - 2 * u)},{round(oy - 6 * u)})\p1\bord0\1c{sand}\shad0",
        rrect(4 * u, hh - 4 * u, 2 * u))


def _scales(cv, a, b, ox, oy, u):
    _ev(cv, 20, a, b, rf"\pos({round(ox - 7 * u)},{round(oy - 70 * u)})\p1\bord0\1c{GOLD}\shad0\fad(150,250)",
        rrect(14 * u, 160 * u, 6 * u))
    _ev(cv, 20, a, b, rf"\pos({round(ox - 60 * u)},{round(oy + 84 * u)})\p1\bord0\1c{GOLD}\shad0\fad(150,250)",
        rrect(120 * u, 14 * u, 6 * u))
    L, d = 110 * u, 70 * u
    beam = f"m {round(-L)} -4 l {round(L)} -4 l {round(L)} 4 l {round(-L)} 4"
    pan = (f" m {round(-L - 40 * u)} {round(d)} b {round(-L - 30 * u)} {round(d + 34 * u)} {round(-L + 30 * u)} "
           f"{round(d + 34 * u)} {round(-L + 40 * u)} {round(d)}")
    pan2 = pan.replace(f"{round(-L - 40 * u)}", "A").replace(f"{round(-L - 30 * u)}", "B").replace(
        f"{round(-L + 30 * u)}", "C").replace(f"{round(-L + 40 * u)}", "D")
    pan2 = pan2.replace("A", f"{round(L - 40 * u)}").replace("B", f"{round(L - 30 * u)}").replace(
        "C", f"{round(L + 30 * u)}").replace("D", f"{round(L + 40 * u)}")
    strings = (f" m {round(-L)} 0 l {round(-L - 38 * u)} {round(d)} l {round(-L - 36 * u)} {round(d)} l {round(-L)} 3"
               f" m {round(-L)} 0 l {round(-L + 38 * u)} {round(d)} l {round(-L + 36 * u)} {round(d)} l {round(-L)} 3"
               f" m {round(L)} 0 l {round(L - 38 * u)} {round(d)} l {round(L - 36 * u)} {round(d)} l {round(L)} 3"
               f" m {round(L)} 0 l {round(L + 38 * u)} {round(d)} l {round(L + 36 * u)} {round(d)} l {round(L)} 3")
    piv = (round(ox), round(oy - 66 * u))
    swing = r"\frz-14\t(0,450,\frz10)\t(450,900,\frz-6)\t(900,1300,\frz3)\t(1300,1600,\frz0)"
    _ev(cv, 22, a + .15, b, rf"\pos({piv[0]},{piv[1]})\org({piv[0]},{piv[1]})\p1\bord0\1c{GOLD}\shad0{swing}\fad(150,250)",
        beam + strings + pan + pan2)
    _ev(cv, 23, a + .15, b, rf"\pos({piv[0]},{piv[1]})\p1\bord0\1c{WHITE}\shad0\fad(150,250)", circle(9 * u))


def _scroll(cv, a, b, ox, oy, u):
    pw, ph = 220 * u, 150 * u
    x0, y0 = ox - pw / 2, oy - ph / 2
    _ev(cv, 20, a + .1, b, rf"\pos({round(x0)},{round(y0)})\p1\bord0\1c{PARCH}\shad0\clip({round(ox)},{round(y0)},"
        rf"{round(ox)},{round(y0 + ph)})\t(0,520,\clip({round(x0)},{round(y0)},{round(x0 + pw)},{round(y0 + ph)}))"
        r"\fad(120,250)", rrect(pw, ph, 6 * u))
    for k in range(4):
        lw = pw - 50 * u - (40 * u if k == 3 else 0)
        _ev(cv, 21, a + .55 + .1 * k, b, rf"\pos({round(x0 + 25 * u)},{round(y0 + 30 * u + k * 28 * u)})\p1\bord0"
            rf"\1c{WOOD}\1a&H40&\shad0\clip({round(x0)},{round(y0)},{round(x0 + 25 * u)},{round(y0 + ph)})"
            rf"\t(0,260,\clip({round(x0)},{round(y0)},{round(x0 + pw)},{round(y0 + ph)}))\fad(0,250)", rrect(lw, 8 * u, 4 * u))
    for side in (-1, 1):
        tx = ox + side * pw / 2 - 14 * u
        _ev(cv, 22, a + .1, b, rf"\move({round(ox - 14 * u)},{round(y0 - 14 * u)},{round(tx)},{round(y0 - 14 * u)},0,520)"
            rf"\p1\bord{max(1, round(2 * u))}\3c{GOLD}\1c{WOOD}\shad0\fad(120,250)", rrect(28 * u, ph + 28 * u, 12 * u))


def _seal(cv, a, b, ox, oy, u):
    R = 78 * u
    bumps = 18
    pts = []
    for k in range(bumps * 2):
        ang = math.pi * k / bumps
        r = R * (1.0 if k % 2 == 0 else 0.92)
        pts.append((r * math.cos(ang), r * math.sin(ang)))
    wax = _poly(pts)
    slam = r"\fscx260\fscy260\1a&HFF&\t(0,200,\fscx100\fscy100\1a&H00&)"
    _ev(cv, 21, a + .2, b, rf"\pos({round(ox)},{round(oy)})\p1\bord0\1c{RED_INK}\shad{max(1, round(4 * u))}{slam}\fad(0,250)", wax)
    _ev(cv, 22, a + .2, b, rf"\pos({round(ox)},{round(oy)})\p1\1a&HFF&\bord{max(2, round(4 * u))}\3c&H001A1A90&\shad0{slam}"
        r"\fad(0,250)", circle(R * 0.70))
    star = _poly([(R * 0.45 * math.cos(math.pi / 2 + k * math.pi / 5) * (1 if k % 2 == 0 else 0.45),
                   -R * 0.45 * math.sin(math.pi / 2 + k * math.pi / 5) * (1 if k % 2 == 0 else 0.45)) for k in range(10)])
    _ev(cv, 23, a + .2, b, rf"\pos({round(ox)},{round(oy)})\p1\bord0\1c&H001A1A90&\shad0{slam}\fad(0,250)", star)
    _ev(cv, 20, a + .42, a + 1.2, rf"\pos({round(ox)},{round(oy)})\p1\1a&HFF&\bord{max(2, round(4 * u))}\3c{GOLD}\shad0"
        r"\fscx80\fscy80\t(0,600,\fscx190\fscy190\3a&HFF&)", circle(R))


def _crown(cv, a, b, ox, oy, u):
    pts = [(-90, 40), (-100, -50), (-50, -5), (0, -70), (50, -5), (100, -50), (90, 40)]
    crown = _poly([(px * u, py * u) for px, py in pts])
    drop = rf"\move({round(ox)},{round(oy - 160 * u)},{round(ox)},{round(oy)},0,300)"
    bounce = r"\t(300,380,\fscx112\fscy86)\t(380,520,\fscx100\fscy100)"
    _ev(cv, 21, a + .15, b, rf"{drop}\p1\bord{max(2, round(3 * u))}\3c&H00106090&\1c{GOLD}\shad{max(1, round(3 * u))}"
        rf"{bounce}\fad(80,250)", crown)
    _ev(cv, 21, a + .15, b, rf"\move({round(ox - 92 * u)},{round(oy + 30 * u - 160 * u)},{round(ox - 92 * u)},"
        rf"{round(oy + 30 * u)},0,300)\p1\bord0\1c&H00106090&\shad0\fad(80,250)", rrect(184 * u, 26 * u, 6 * u))
    for k, (jx, col) in enumerate(((-50, RED_INK), (0, "&H00C07020&"), (50, RED_INK))):
        _ev(cv, 22, a + .5, b, rf"\pos({round(ox + jx * u)},{round(oy + 43 * u)})\p1\bord0\1c{col}\shad0\fad(150,250)",
            circle(9 * u))
    for k, (sx, sy) in enumerate(((-110, -80), (115, -60), (10, -110))):  # sparkles
        t0 = .55 + .15 * k
        star = f"m 0 {round(-18 * u)} l {round(4 * u)} {round(-4 * u)} l {round(18 * u)} 0 l {round(4 * u)} {round(4 * u)} " \
               f"l 0 {round(18 * u)} l {round(-4 * u)} {round(4 * u)} l {round(-18 * u)} 0 l {round(-4 * u)} {round(-4 * u)}"
        _ev(cv, 23, a + t0, a + t0 + .7, rf"\pos({round(ox + sx * u)},{round(oy + sy * u)})\p1\bord0\1c{WHITE}\shad0"
            r"\fscx20\fscy20\t(0,250,\fscx110\fscy110)\t(250,700,\fscx30\fscy30)\fad(0,300)", star)


def _ship(cv, a, b, ox, oy, u):
    clip = rf"\clip({round(ox - 140 * u)},{round(oy - 140 * u)},{round(ox + 140 * u)},{round(oy + 140 * u)})"
    hull = _poly([(-80 * u, 0), (80 * u, 0), (58 * u, 30 * u), (-58 * u, 30 * u)])
    mast = f"m {round(-3 * u)} 0 l {round(3 * u)} 0 l {round(3 * u)} {round(-120 * u)} l {round(-3 * u)} {round(-120 * u)}"
    sail = _poly([(6 * u, -112 * u), (62 * u, -40 * u), (6 * u, -24 * u)])
    sail2 = _poly([(-6 * u, -100 * u), (-50 * u, -32 * u), (-6 * u, -20 * u)])
    dur = round((b - a) * 1000)
    move = rf"\move({round(ox - 70 * u)},{round(oy + 20 * u)},{round(ox + 60 * u)},{round(oy + 20 * u)},0,{dur})"
    rock = "".join(rf"\t({k * 600},{k * 600 + 600},\frz{4 if k % 2 else -4})" for k in range(6))
    _ev(cv, 22, a + .1, b, rf"{move}\org({round(ox)},{round(oy + 40 * u)}){clip}\p1\bord0\1c{WOOD}\shad0{rock}\fad(150,250)",
        hull + " " + mast)
    _ev(cv, 23, a + .1, b, rf"{move}\org({round(ox)},{round(oy + 40 * u)}){clip}\p1\bord0\1c{WHITE}\1a&H20&\shad0{rock}"
        r"\fad(150,250)", sail + " " + sail2)
    for k, dy in enumerate((48, 72)):
        wave = f"m {round(-170 * u)} 0 " + " ".join(
            f"b {round((-170 + 20 * i + 10) * u)} {round(-12 * u)} {round((-170 + 20 * i + 10) * u)} {round(-12 * u)} "
            f"{round((-170 + 20 * (i + 1)) * u)} 0" for i in range(17))
        wave += " " + " ".join(f"l {round((170 - 20 * i) * u)} {round(5 * u)}" for i in range(18))
        _ev(cv, 24, a + .1, b, rf"\move({round(ox - (10 if k else 0) * u)},{round(oy + dy * u)},"
            rf"{round(ox + (30 if k else -30) * u)},{round(oy + dy * u)},0,{dur}){clip}\p1\bord0\1c&H00D8A86A&"
            rf"\1a{'&H30&' if k else '&H10&'}\shad0\fad(150,250)", wave)


def _army(cv, a, b, ox, oy, u):
    cols, rows = 6, 4
    gap_x, gap_y = 38 * u, 52 * u
    x0 = ox - gap_x * (cols - 1) / 2
    y0 = oy - gap_y * (rows - 1) / 2 - 10 * u
    for r in range(rows):
        t0 = .15 + .16 * r
        for c in range(cols):
            px, py = x0 + c * gap_x, y0 + r * gap_y
            body = (f"m {round(-9 * u)} {round(30 * u)} l {round(-7 * u)} {round(4 * u)} l {round(7 * u)} {round(4 * u)} "
                    f"l {round(9 * u)} {round(30 * u)}")
            col = GOLD if r % 2 == 0 else "&H0050A0D8&"
            _ev(cv, 21, a + t0, b, rf"\move({round(px)},{round(py + 18 * u)},{round(px)},{round(py)},0,220)\p1\bord0"
                rf"\1c{col}\shad0\fad(120,250)", body)
            _ev(cv, 22, a + t0, b, rf"\move({round(px)},{round(py + 18 * u)},{round(px)},{round(py)},0,220)\p1\bord0"
                rf"\1c{col}\shad0\fad(120,250)", circle(6 * u))
            _ev(cv, 22, a + t0, b, rf"\move({round(px + 11 * u)},{round(py - 12 * u + 18 * u)},{round(px + 11 * u)},"
                rf"{round(py - 12 * u)},0,220)\p1\bord0\1c{WHITE}\1a&H40&\shad0\fad(120,250)", rrect(2 * u, 44 * u, 1))


def _magnifier(cv, a, b, ox, oy, u):
    for k in range(5):  # a page of writing
        lw = (190 - (60 if k == 4 else 0)) * u
        _ev(cv, 20, a + .1, b, rf"\pos({round(ox - 95 * u)},{round(oy - 70 * u + k * 34 * u)})\p1\bord0\1c{WHITE}\1a&H70&"
            r"\shad0\fad(150,250)", rrect(lw, 10 * u, 5 * u))
    R = 52 * u
    dur = max(900, round((b - a - .5) * 1000))
    path = rf"\move({round(ox - 70 * u)},{round(oy - 50 * u)},{round(ox + 50 * u)},{round(oy + 30 * u)},0,{dur})"
    _ev(cv, 22, a + .2, b, rf"{path}\p1\bord0\1c&H00F0E8C0&\1a&HB0&\shad0\fad(150,250)", circle(R))
    _ev(cv, 23, a + .2, b, rf"{path}\p1\1a&HFF&\bord{max(3, round(7 * u))}\3c{GOLD}\shad{max(1, round(2 * u))}\fad(150,250)",
        circle(R))
    handle = (f"m {round(R * 0.68)} {round(R * 0.62)} l {round(R * 0.80)} {round(R * 0.50)} "
              f"l {round(R * 1.85)} {round(R * 1.55)} l {round(R * 1.62)} {round(R * 1.78)}")
    _ev(cv, 23, a + .2, b, rf"{path}\p1\bord0\1c{WOOD}\shad0\fad(150,250)", handle)


def _bars(cv, a, b, ox, oy, u):
    n, gap = 5, 44 * u
    x0 = ox - gap * (n - 1) / 2
    for k in range(n):
        px = x0 + k * gap - 7 * u
        _ev(cv, 21, a + .12, b, rf"\move({round(px)},{round(oy - 260 * u)},{round(px)},{round(oy - 110 * u)},0,240)\p1"
            rf"\bord{max(1, round(2 * u))}\3c{INK}\1c&H00909090&\shad{max(1, round(2 * u))}\fad(80,250)",
            rrect(14 * u, 220 * u, 7 * u))
    for yy in (-70, 60):
        _ev(cv, 22, a + .36, b, rf"\pos({round(ox - 112 * u)},{round(oy + yy * u)})\p1\bord{max(1, round(2 * u))}\3c{INK}"
            r"\1c&H00787878&\shad0\fad(80,250)", rrect(224 * u, 14 * u, 6 * u))
    _ev(cv, 23, a + .5, b, rf"\pos({round(ox - 24 * u)},{round(oy - 10 * u)})\p1\bord{max(1, round(2 * u))}\3c{INK}\1c{GOLD}"
        r"\shad0\fscx40\fscy40\t(0,160,\fscx100\fscy100)\fad(0,250)", rrect(48 * u, 40 * u, 6 * u))


def _quill(cv, a, b, ox, oy, u):
    _ev(cv, 20, a + .05, b, rf"\pos({round(ox - 110 * u)},{round(oy - 80 * u)})\p1\bord0\1c{PARCH}\1a&H20&\shad0"
        r"\fad(150,250)", rrect(220 * u, 160 * u, 8 * u))
    y = oy + 10 * u
    pts = [(ox - 90 * u + 10 * u * i, y + 10 * u * math.sin(i * 1.3) - (6 * u if i % 3 == 0 else 0)) for i in range(19)]
    line = f"m {round(pts[0][0])} {round(pts[0][1])} l " + " ".join(f"{round(px)} {round(py)}" for px, py in pts[1:])
    line += " " + " ".join(f"{round(px)} {round(py + 4 * u)}" for px, py in reversed(pts))
    dur = 1100
    _ev(cv, 21, a + .3, b, rf"\pos(0,0)\p1\bord0\1c{WOOD}\shad0\clip({round(pts[0][0])},{round(y - 40 * u)},"
        rf"{round(pts[0][0])},{round(y + 40 * u)})\t(0,{dur},\clip({round(pts[0][0])},{round(y - 40 * u)},"
        rf"{round(pts[-1][0] + 6 * u)},{round(y + 40 * u)}))\fad(0,250)", line)
    feather = (f"m 0 0 b {round(20 * u)} {round(-40 * u)} {round(60 * u)} {round(-110 * u)} {round(90 * u)} {round(-140 * u)} "
               f"b {round(70 * u)} {round(-90 * u)} {round(40 * u)} {round(-40 * u)} 0 0")
    _ev(cv, 22, a + .3, b, rf"\move({round(pts[0][0])},{round(pts[0][1])},{round(pts[-1][0])},{round(pts[-1][1])},0,{dur})"
        rf"\p1\bord{max(1, round(2 * u))}\3c{INK}\1c{WHITE}\shad{max(1, round(2 * u))}\fad(150,250)", feather)


def _bell(cv, a, b, ox, oy, u):
    bell = (f"m {round(-16 * u)} {round(-70 * u)} b {round(-60 * u)} {round(-60 * u)} {round(-60 * u)} {round(20 * u)} "
            f"{round(-80 * u)} {round(50 * u)} l {round(80 * u)} {round(50 * u)} b {round(60 * u)} {round(20 * u)} "
            f"{round(60 * u)} {round(-60 * u)} {round(16 * u)} {round(-70 * u)}")
    swing = r"\frz14\t(0,400,\frz-12)\t(400,800,\frz9)\t(800,1200,\frz-6)\t(1200,1600,\frz3)\t(1600,1900,\frz0)"
    org = rf"\org({round(ox)},{round(oy - 90 * u)})"
    _ev(cv, 22, a + .15, b, rf"\pos({round(ox)},{round(oy)}){org}\p1\bord{max(1, round(2 * u))}\3c&H00106090&\1c{GOLD}"
        rf"\shad{max(1, round(3 * u))}{swing}\fad(150,250)", bell)
    _ev(cv, 23, a + .15, b, rf"\pos({round(ox)},{round(oy + 62 * u)}){org}\p1\bord0\1c&H00106090&\shad0{swing}\fad(150,250)",
        circle(13 * u))
    _ev(cv, 21, a + .15, b, rf"\pos({round(ox - 4 * u)},{round(oy - 100 * u)})\p1\bord0\1c{WOOD}\shad0\fad(150,250)",
        rrect(8 * u, 32 * u, 3 * u))
    for k in range(3):
        t0 = .35 + .45 * k
        _ev(cv, 20, a + t0, a + t0 + .9, rf"\pos({round(ox)},{round(oy + 10 * u)})\p1\1a&HFF&\bord{max(2, round(3 * u))}"
            rf"\3c{GOLD}\shad0\fscx60\fscy60\t(0,900,\fscx160\fscy160\3a&HFF&)", circle(90 * u))


def _stamp(cv, a, b, ox, oy, u, label=""):
    word = _safe(label or "", 12)
    fs = round(64 * u * 300 / 300)
    tw = max(150 * u, text_width(word, fs) + 50 * u)
    th = 96 * u
    slam = r"\frz-12\fscx240\fscy240\alpha&HFF&\t(0,180,\fscx100\fscy100\alpha&H00&)"
    _ev(cv, 22, a + .3, b, rf"\pos({round(ox)},{round(oy)})\org({round(ox)},{round(oy)})\p1\1a&HFF&"
        rf"\bord{max(3, round(7 * u))}\3c{RED_INK}\shad0{slam}\fad(0,250)",
        f"m {round(-tw / 2)} {round(-th / 2)} l {round(tw / 2)} {round(-th / 2)} l {round(tw / 2)} {round(th / 2)} "
        f"l {round(-tw / 2)} {round(th / 2)}")
    if word:
        cv.ev(23, a + .3, b, "XText", rf"\an5\pos({round(ox)},{round(oy)})\org({round(ox)},{round(oy)})\fs{fs}\c{RED_INK}"
              rf"\3c&H00F0F0F0&\bord{max(1, round(2 * u))}\shad0{slam}\fad(0,250)", word)


def _fort(cv, a, b, ox, oy, u):
    """v5.2: a hill fort rises out of the ground, then its saffron flag waves."""
    hill = (f"m {round(-140 * u)} {round(80 * u)} b {round(-90 * u)} {round(20 * u)} {round(-40 * u)} {round(30 * u)} "
            f"0 {round(28 * u)} b {round(50 * u)} {round(26 * u)} {round(100 * u)} {round(16 * u)} {round(140 * u)} "
            f"{round(80 * u)}")
    _ev(cv, 20, a + .1, b, rf"\pos({round(ox)},{round(oy)})\p1\bord0\1c&H00305848&\shad0\fad(150,250)", hill)
    wall = [(-100, 30), (-100, -40), (-80, -40), (-80, -55), (-62, -55), (-62, -40), (-30, -40), (-30, -78),
            (-12, -78), (-12, -92), (12, -92), (12, -78), (30, -78), (30, -40), (62, -40), (62, -55), (80, -55),
            (80, -40), (100, -40), (100, 30)]
    clip = rf"\clip({round(ox - 150 * u)},{round(oy - 200 * u)},{round(ox + 150 * u)},{round(oy + 30 * u)})"
    rise = rf"\move({round(ox)},{round(oy + 120 * u)},{round(ox)},{round(oy)},0,420)"
    _ev(cv, 21, a + .15, b, rf"{rise}{clip}\p1\bord{max(1, round(2 * u))}\3c&H00203848&\1c&H005888B0&"
        rf"\shad{max(1, round(2 * u))}\fad(80,250)", _poly([(px * u, py * u) for px, py in wall]))
    gate = (f"m {round(-18 * u)} {round(30 * u)} l {round(-18 * u)} {round(-4 * u)} b {round(-18 * u)} {round(-26 * u)} "
            f"{round(18 * u)} {round(-26 * u)} {round(18 * u)} {round(-4 * u)} l {round(18 * u)} {round(30 * u)}")
    _ev(cv, 22, a + .15, b, rf"{rise}{clip}\p1\bord0\1c{INK}\shad0\fad(80,250)", gate)
    pole = rrect(4 * u, 60 * u, 1)
    _ev(cv, 22, a + .55, b, rf"\pos({round(ox - 2 * u)},{round(oy - 152 * u)})\p1\bord0\1c{WOOD}\shad0\fad(150,250)", pole)
    org = rf"\org({round(ox)},{round(oy - 150 * u)})"
    wave = "".join(rf"\t({k * 450},{k * 450 + 450},\fscy{88 if k % 2 else 104})" for k in range(7))
    flag = _poly([(2 * u, -150 * u), (52 * u, -138 * u), (2 * u, -124 * u)])
    _ev(cv, 23, a + .6, b, rf"\pos({round(ox)},{round(oy)}){org}\p1\bord0\1c&H002080F0&\shad0\fscx20"
        rf"\t(0,260,\fscx100){wave}\fad(80,250)", flag)


def _diya(cv, a, b, ox, oy, u):
    """v5.2: a clay oil lamp; a flame catches and keeps flickering, with a soft glow."""
    bowl = (f"m {round(-90 * u)} {round(10 * u)} b {round(-70 * u)} {round(70 * u)} {round(70 * u)} {round(70 * u)} "
            f"{round(90 * u)} {round(10 * u)} l {round(110 * u)} {round(-6 * u)} l {round(60 * u)} {round(10 * u)}")
    _ev(cv, 21, a + .1, b, rf"\pos({round(ox)},{round(oy + 30 * u)})\p1\bord{max(1, round(2 * u))}\3c&H00184070&"
        rf"\1c&H002E6AB0&\shad{max(1, round(3 * u))}\fad(150,250)", bowl)
    _ev(cv, 21, a + .1, b, rf"\pos({round(ox - 40 * u)},{round(oy + 98 * u)})\p1\bord0\1c&H00184070&\shad0"
        r"\fad(150,250)", rrect(80 * u, 14 * u, 7 * u))
    fx, fy = ox + 92 * u, oy + 24 * u
    flame = (f"m 0 0 b {round(-22 * u)} {round(-14 * u)} {round(-14 * u)} {round(-50 * u)} 0 {round(-78 * u)} "
             f"b {round(14 * u)} {round(-50 * u)} {round(22 * u)} {round(-14 * u)} 0 0")
    flick = "".join(rf"\t({k * 180},{k * 180 + 180},\fscx{92 if k % 2 else 106}\fscy{108 if k % 3 else 94})"
                    for k in range(14))
    org = rf"\org({round(fx)},{round(fy)})"
    _ev(cv, 20, a + .45, b, rf"\pos({round(fx)},{round(fy - 34 * u)})\p1\bord0\1c{GOLD}\1a&HA0&\shad0"
        rf"\blur{round(14 * u)}\fscx20\fscy20\t(0,500,\fscx100\fscy100)\fad(200,250)", circle(70 * u))
    _ev(cv, 22, a + .45, b, rf"\pos({round(fx)},{round(fy)}){org}\p1\bord0\1c&H0030A0FF&\shad0\blur{max(1, round(2 * u))}"
        rf"\fscx10\fscy10\t(0,260,\fscx100\fscy100){flick}\fad(120,250)", flame)
    _ev(cv, 23, a + .5, b, rf"\pos({round(fx)},{round(fy - 4 * u)}){org}\p1\bord0\1c&H00C8F0FF&\shad0"
        rf"\fscx6\fscy6\t(0,260,\fscx50\fscy50){flick}\fad(120,250)", flame)


_ICONS = {"fort": _fort, "diya": _diya, "calendar": _calendar, "hourglass": _hourglass, "scales": _scales, "scroll": _scroll, "seal": _seal,
          "crown": _crown, "ship": _ship, "army": _army, "magnifier": _magnifier, "bars": _bars, "quill": _quill,
          "bell": _bell}


def draw_stamp(cv: Canvas, item: dict, a: float, b: float, x: int, y: int, scale: float = 1.0) -> None:
    """The stamp carries its word inside, so it has no label strip."""
    S = round(cv.W * CARD * scale)
    _glass(cv, a, b, x, y, S, S)
    _stamp(cv, a, b, x + S / 2, y + S / 2, S / 300, item.get("label", ""))


# ------------------------------------------------------------------ screen effects (final pass)
def _since(a: float) -> str:
    """Seconds since an effect started, clamped to 0..2. Every exp() below uses this, so a late effect can
    never turn into exp(+1000) = infinity before it starts; 0 x infinity is NaN and FFmpeg's scale filter
    then refuses to size the frame (v4.3 bug on punches after ~20 s)."""
    return f"clip(t-{a:.3f},0,2)"


def expression_ok(expr: str, duration: float, step: float = 0.05) -> bool:
    """Evaluates one FFmpeg time expression in Python over the whole video and says whether it stays finite.
    Used by the tests and by the render guard before a filter reaches FFmpeg."""
    import math
    import re as _re
    py = expr.replace("PI", "math.pi")
    py = _re.sub(r"\bbetween\(", "_between(", py)
    py = _re.sub(r"\bclip\(", "_clip(", py)
    py = _re.sub(r"\b(exp|sin|cos|pow|trunc)\(", lambda m: {"exp": "_exp(", "sin": "math.sin(", "cos": "math.cos(",
                                                         "pow": "math.pow(", "trunc": "math.trunc("}[m.group(1)], py)
    env = {"math": math, "_between": lambda x, lo, hi: 1.0 if lo <= x <= hi else 0.0,
           "_clip": lambda x, lo, hi: min(max(x, lo), hi), "abs": abs,
           "_exp": lambda x: math.exp(x) if x < 700 else math.inf}
    n = int(duration / step) + 2
    for i in range(n):
        env["t"] = i * step
        try:
            v = eval(py, env)  # noqa: S307 - our own generated formula, never user text
        except (OverflowError, ValueError, ZeroDivisionError):
            return False
        if not math.isfinite(v):
            return False
    return True


def _item_parts(it: dict) -> dict:
    """The formulas one screen effect adds: zoom, x and y shake, flash brightness and plain extra filters."""
    zoom, sx, sy, flash, extra = [], [], [], [], []
    k, a, b = it["type"], float(it["start"]), float(it["end"])
    if k == "punch":
        # a quick push in on the word, easing back out
        u = _since(a)
        zoom.append(f"0.12*between(t,{a:.3f},{a + .7:.3f})*(1-exp(-{u}*38))*exp(-{u}*5)")
    elif k == "cannon":
        zoom.append(f"0.06*between(t,{a:.3f},{a + .8:.3f})")
        amp = f"between(t,{a:.3f},{a + .8:.3f})*exp(-{_since(a)}*4.5)"
        sx.append(f"26*{amp}*sin(t*97)")
        sy.append(f"20*{amp}*cos(t*83)")
        flash.append(f"0.55*between(t,{a:.3f},{a + .3:.3f})*exp(-pow(clip(t-{a + .02:.3f},-1,1)/0.05,2))")
    elif k == "shake":
        zoom.append(f"0.04*between(t,{a:.3f},{b:.3f})")
        amp = f"between(t,{a:.3f},{b:.3f})"
        sx.append(f"12*{amp}*sin(t*61)")
        sy.append(f"9*{amp}*cos(t*53)")
    elif k == "heartbeat":
        extra.append(f"vignette=angle='PI/4+0.22*abs(sin(PI*1.2*(t-{a:.3f})))':eval=frame:"
                     f"enable='between(t,{a:.3f},{b:.3f})'")
        extra.append(f"colorchannelmixer=rr=1.08:gg=0.9:bb=0.9:enable='between(t,{a:.3f},{b:.3f})'")
    elif k == "flashback":
        extra.append(f"colorchannelmixer=.757:.308:.076:0:.14:.874:.067:0:.109:.214:.652:0:"
                     f"enable='between(t,{a:.3f},{b:.3f})'")
        extra.append(f"vignette=angle=PI/4.5:enable='between(t,{a:.3f},{b:.3f})'")
        extra.append(f"noise=alls=10:allf=t:enable='between(t,{a:.3f},{b:.3f})'")
    return {"zoom": zoom, "sx": sx, "sy": sy, "flash": flash, "extra": extra}


def safe_screen_items(items: list[dict], duration: float) -> tuple[list[dict], list[dict]]:
    """Keeps only the screen effects whose formulas stay finite over the whole video, so one bad effect is
    dropped on its own instead of stopping the render. Returns (kept, dropped)."""
    kept, dropped = [], []
    for it in items:
        try:
            parts = _item_parts(it)
        except (KeyError, TypeError, ValueError):
            dropped.append(it)
            continue
        exprs = parts["zoom"] + parts["sx"] + parts["sy"] + parts["flash"]
        if all(expression_ok(e, duration + 1) for e in exprs):
            kept.append(it)
        else:
            dropped.append(it)
    return kept, dropped


def screen_filter(items: list[dict], W: int, H: int) -> str:
    """FFmpeg filter chain (no labels) for punch-ins, camera shake, flashes, a heartbeat vignette and a
    flashback grade. Empty string when there is nothing to do."""
    zoom, sx, sy, flash, extra = [], [], [], [], []
    for it in items:
        p = _item_parts(it)
        zoom += p["zoom"]
        sx += p["sx"]
        sy += p["sy"]
        flash += p["flash"]
        extra += p["extra"]
    chain = []
    if zoom or sx:
        z = "+".join(zoom) or "0"
        chain.append(f"scale=w='trunc({W}*(1+{z})/2)*2':h='trunc({H}*(1+{z})/2)*2':eval=frame:flags=bicubic")
        x = "+".join(sx) or "0"
        y = "+".join(sy) or "0"
        chain.append(f"crop={W}:{H}:'(iw-{W})/2+{x}':'(ih-{H})/2+{y}'")
    if flash:
        chain.append(f"eq=brightness='{'+'.join(flash)}':eval=frame")
    chain += extra
    return ",".join(chain)
