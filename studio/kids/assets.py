"""58 animated cartoon assets for the Kids section, drawn as ASS vector shapes (sharp at any size, no files).

Each asset has: a kind, where it goes (sky / head / speaker / ground / card / full), a sound, Hindi trigger words
and a draw function that writes animated ASS events. The renderer places them at the right spot: emotions next to
the speaking character's head, weather in the sky, celebrations over the whole screen, quiz cards in the middle.
The three screen transitions (iris_wipe, star_wipe, cloud_puff) are drawn by the animator as picture masks.
"""
from __future__ import annotations

import math
import random
import re
from dataclasses import dataclass, field
from typing import Callable


def C(rgb: str) -> str:
    """'#RRGGBB' -> ASS colour &HBBGGRR&."""
    rgb = rgb.lstrip("#")
    return f"&H{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}&".upper()


YELLOW, ORANGE, RED, PINK = C("#FFD23F"), C("#FF8C1A"), C("#FF4F5E"), C("#FF7EB6")
GREEN, LIME, BLUE, SKY = C("#3BC45A"), C("#A8E063"), C("#3A86FF"), C("#8FD3FF")
PURPLE, WHITE, INK, BROWN = C("#9B5DE5"), C("#FFFFFF"), C("#2B2140"), C("#8B5A2B")
GREY, GOLD, NAVY, TEAL = C("#B8C0CC"), C("#FFC300"), C("#1B2A5E"), C("#21C7B7")
RAINBOW = [C(x) for x in ("#FF4F5E", "#FF8C1A", "#FFD23F", "#3BC45A", "#3A86FF", "#5B4BE0", "#9B5DE5")]
PARTY = [RED, ORANGE, YELLOW, GREEN, BLUE, PURPLE, PINK, TEAL]


def _t(t: float) -> str:
    t = max(0.0, t)
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


EMOJI = re.compile("[\U00010000-\U0010FFFF\u2600-\u27BF\uFE0F\u200D]")


def safe_text(s: str, limit: int = 60) -> str:
    """Text libass can draw: no override braces, no colour emoji (they would show as empty boxes)."""
    s = EMOJI.sub("", re.sub(r"[{}\\]", "", str(s or ""))).replace("\n", " ")
    return re.sub(r"\s+", " ", s).strip()[:limit]


def text_width(s: str, size: float) -> float:
    """Rough drawn width of bold Hindi/Latin text (Nirmala UI / Mukta): about half the font size per letter,
    vowel signs and the virama take almost no room."""
    narrow = sum(1 for ch in s if "\u093E" <= ch <= "\u094D" or ch in "\u0901\u0902\u0903\u093C")
    return (len(s) - narrow * .75) * size * .52


def fit(s: str, size: float, width: float, lines: int = 2, min_size: float = .62) -> tuple[list[str], float]:
    """Split text into at most `lines` balanced lines no wider than `width`, shrinking the font if needed."""
    words = s.split()
    size0 = size
    while True:
        rows: list[str] = []
        for w in words:
            if rows and text_width(rows[-1] + " " + w, size) <= width:
                rows[-1] += " " + w
            else:
                rows.append(w)
        if len(rows) > 1 and len(rows) <= lines:  # balance: move words down while the top line is much longer
            while len(rows) == 2 and len(rows[0].split()) > 1 and \
                    text_width(rows[0], size) - text_width(rows[1], size) > text_width(rows[0].split()[-1], size) * 1.5:
                head, last = rows[0].rsplit(" ", 1)
                rows = [head, last + " " + rows[1]]
        if (len(rows) <= lines and all(text_width(r, size) <= width for r in rows)) or size <= size0 * min_size:
            return rows[:lines], size
        size *= .92


# ---------------------------------------------------------------- shapes (centred on 0,0)
def _n(v: float) -> str:
    return str(round(v))


def poly(pts) -> str:
    pts = list(pts)
    return "m " + " ".join(f"{_n(x)} {_n(y)}" + (" l" if i == 0 else "") for i, (x, y) in enumerate(pts))


def circle(r: float, cx: float = 0, cy: float = 0) -> str:
    k = r * 0.5523
    return (f"m {_n(cx)} {_n(cy - r)} b {_n(cx + k)} {_n(cy - r)} {_n(cx + r)} {_n(cy - k)} {_n(cx + r)} {_n(cy)} "
            f"b {_n(cx + r)} {_n(cy + k)} {_n(cx + k)} {_n(cy + r)} {_n(cx)} {_n(cy + r)} "
            f"b {_n(cx - k)} {_n(cy + r)} {_n(cx - r)} {_n(cy + k)} {_n(cx - r)} {_n(cy)} "
            f"b {_n(cx - r)} {_n(cy - k)} {_n(cx - k)} {_n(cy - r)} {_n(cx)} {_n(cy - r)}")


def ellipse(rx: float, ry: float, cx: float = 0, cy: float = 0) -> str:
    kx, ky = rx * 0.5523, ry * 0.5523
    return (f"m {_n(cx)} {_n(cy - ry)} b {_n(cx + kx)} {_n(cy - ry)} {_n(cx + rx)} {_n(cy - ky)} {_n(cx + rx)} {_n(cy)} "
            f"b {_n(cx + rx)} {_n(cy + ky)} {_n(cx + kx)} {_n(cy + ry)} {_n(cx)} {_n(cy + ry)} "
            f"b {_n(cx - kx)} {_n(cy + ry)} {_n(cx - rx)} {_n(cy + ky)} {_n(cx - rx)} {_n(cy)} "
            f"b {_n(cx - rx)} {_n(cy - ky)} {_n(cx - kx)} {_n(cy - ry)} {_n(cx)} {_n(cy - ry)}")


def rrect(w: float, h: float, r: float, cx: float = 0, cy: float = 0) -> str:
    x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    r = min(r, w / 2, h / 2)
    return (f"m {_n(x0 + r)} {_n(y0)} l {_n(x1 - r)} {_n(y0)} b {_n(x1)} {_n(y0)} {_n(x1)} {_n(y0)} {_n(x1)} {_n(y0 + r)} "
            f"l {_n(x1)} {_n(y1 - r)} b {_n(x1)} {_n(y1)} {_n(x1)} {_n(y1)} {_n(x1 - r)} {_n(y1)} "
            f"l {_n(x0 + r)} {_n(y1)} b {_n(x0)} {_n(y1)} {_n(x0)} {_n(y1)} {_n(x0)} {_n(y1 - r)} "
            f"l {_n(x0)} {_n(y0 + r)} b {_n(x0)} {_n(y0)} {_n(x0)} {_n(y0)} {_n(x0 + r)} {_n(y0)}")


def star(ro: float, ri: float | None = None, n: int = 5, rot: float = -90) -> str:
    ri = ro * 0.45 if ri is None else ri
    pts = []
    for i in range(n * 2):
        r = ro if i % 2 == 0 else ri
        a = math.radians(rot + i * 180 / n)
        pts.append((r * math.cos(a), r * math.sin(a)))
    return poly(pts)


def heart(s: float) -> str:
    return (f"m 0 {_n(s * 0.95)} b {_n(-s * 1.15)} {_n(s * 0.15)} {_n(-s * 0.75)} {_n(-s * 0.85)} 0 {_n(-s * 0.3)} "
            f"b {_n(s * 0.75)} {_n(-s * 0.85)} {_n(s * 1.15)} {_n(s * 0.15)} 0 {_n(s * 0.95)}")


def drop(s: float) -> str:
    return (f"m 0 {_n(-s)} b {_n(s * 0.25)} {_n(-s * 0.45)} {_n(s * 0.62)} {_n(s * 0.05)} {_n(s * 0.62)} {_n(s * 0.38)} "
            f"b {_n(s * 0.62)} {_n(s * 0.8)} {_n(-s * 0.62)} {_n(s * 0.8)} {_n(-s * 0.62)} {_n(s * 0.38)} "
            f"b {_n(-s * 0.62)} {_n(s * 0.05)} {_n(-s * 0.25)} {_n(-s * 0.45)} 0 {_n(-s)}")


def cloud(w: float) -> str:
    r = w / 4
    parts = [circle(r * 1.05, -r * 1.1, r * 0.25), circle(r * 1.45, -r * 0.1, -r * 0.35),
             circle(r * 1.15, r * 1.05, r * 0.05), circle(r * 0.9, r * 1.9, r * 0.45),
             rrect(w * 1.05, r * 1.25, r * 0.6, r * 0.35, r * 0.55)]
    return " ".join(parts)


def leaf(s: float) -> str:
    return (f"m 0 {_n(-s)} b {_n(s * 0.75)} {_n(-s * 0.55)} {_n(s * 0.6)} {_n(s * 0.55)} 0 {_n(s)} "
            f"b {_n(-s * 0.6)} {_n(s * 0.55)} {_n(-s * 0.75)} {_n(-s * 0.55)} 0 {_n(-s)}")


def bolt(s: float) -> str:
    return poly([(0.15 * s, -s), (-0.45 * s, 0.1 * s), (-0.02 * s, 0.1 * s), (-0.25 * s, s),
                 (0.45 * s, -0.15 * s), (0.02 * s, -0.15 * s)])


def tick(s: float) -> str:
    return poly([(-0.55 * s, 0), (-0.32 * s, -0.22 * s), (-0.12 * s, 0.0), (0.42 * s, -0.55 * s),
                 (0.62 * s, -0.32 * s), (-0.12 * s, 0.45 * s)])


def ring_arc(ro: float, ri: float, a0: float = 180, a1: float = 360, steps: int = 28) -> str:
    out = [(ro * math.cos(math.radians(a0 + (a1 - a0) * i / steps)), ro * math.sin(math.radians(a0 + (a1 - a0) * i / steps)))
           for i in range(steps + 1)]
    inn = [(ri * math.cos(math.radians(a1 - (a1 - a0) * i / steps)), ri * math.sin(math.radians(a1 - (a1 - a0) * i / steps)))
           for i in range(steps + 1)]
    return poly(out + inn)


def crescent(r: float) -> str:
    pts = [(r * math.cos(math.radians(a)), r * math.sin(math.radians(a))) for a in range(60, 301, 8)]
    pts += [(r * 0.35 + r * 0.82 * math.cos(math.radians(a)), r * 0.82 * math.sin(math.radians(a)))
            for a in range(280, 79, -8)]
    return poly(pts)


# ---------------------------------------------------------------- the event writer
@dataclass
class Board:
    W: int = 1080
    H: int = 1920
    font: str = "Nirmala UI"
    lines: list[str] = field(default_factory=list)
    clip_top: float = 0.0  # v4.8: screen-wide effects are drawn only below this line (under the captions)

    @property
    def z(self) -> float:
        return self.H / 1920

    def ev(self, layer: int, a: float, b: float, tags: str, body: str, style: str = "K"):
        if b - a < 0.04:
            return
        if self.clip_top > 0 and r"\clip" not in tags:
            tags += rf"\clip(0,{_n(self.clip_top)},{self.W},{self.H})"
        self.lines.append(f"Dialogue: {layer},{_t(a)},{_t(b)},{style},,0,0,0,,{{{tags}}}{body}")

    def shape(self, layer, a, b, x, y, path, colour, *, extra="", alpha="&H00&", bord=0, bcol=INK, fad=(120, 160)):
        self.ev(layer, a, b, rf"\an7\pos({_n(x)},{_n(y)})\p1\bord{bord}\shad0\3c{bcol}\1c{colour}\1a{alpha}"
                             rf"\fad({fad[0]},{fad[1]}){extra}", path + r"{\p0}")

    def moving(self, layer, a, b, x0, y0, x1, y1, path, colour, *, extra="", alpha="&H00&", bord=0, bcol=INK,
               fad=(100, 200), t0=0, t1=None):
        t1 = int((b - a) * 1000) if t1 is None else t1
        self.ev(layer, a, b, rf"\an7\move({_n(x0)},{_n(y0)},{_n(x1)},{_n(y1)},{t0},{t1})\p1\bord{bord}\shad0\3c{bcol}"
                             rf"\1c{colour}\1a{alpha}\fad({fad[0]},{fad[1]}){extra}", path + r"{\p0}")

    def text(self, layer, a, b, x, y, txt, size, colour=WHITE, *, outline=6, ocol=INK, extra="", an=5, fad=(140, 180),
             width=None, lines=2):
        """Text centred on (x, y). With `width`, long text wraps onto up to `lines` lines and shrinks to fit."""
        body = safe_text(txt, 200)
        if width:
            rows, size = fit(body, size, width, lines)
            body = r"\N".join(rows)
        else:
            body = body[:60]
        self.ev(layer, a, b, rf"\an{an}\pos({_n(x)},{_n(y)})\fn{self.font}\fs{_n(size)}\b1\bord{outline}\shad2"
                             rf"\1c{colour}\3c{ocol}\4c&H50000000&\fad({fad[0]},{fad[1]}){extra}", body)


def pop(ms: int = 260, over: int = 118) -> str:
    """Cartoon pop-in: from 0 to overshoot to 100 %."""
    return rf"\fscx0\fscy0\t(0,{int(ms * .65)},\fscx{over}\fscy{over})\t({int(ms * .65)},{ms},\fscx100\fscy100)"


def wobble(dur: float, deg: float = 8, period: float = .5) -> str:
    out, t, sgn = [], 0.0, 1
    while t < dur:
        out.append(rf"\t({int(t * 1000)},{int((t + period / 2) * 1000)},\frz{deg * sgn})")
        t += period / 2
        sgn = -sgn
    return "".join(out)


def pulse(dur: float, lo: int = 92, hi: int = 108, period: float = .6, start: float = 0.0) -> str:
    out, t, up = [], start, True
    while t < dur:
        v = hi if up else lo
        out.append(rf"\t({int(t * 1000)},{int((t + period / 2) * 1000)},\fscx{v}\fscy{v})")
        t += period / 2
        up = not up
    return "".join(out)


# ---------------------------------------------------------------- the assets
@dataclass
class Asset:
    id: str
    kind: str        # nature | emotion | magic | interaction | object | frame
    place: str       # sky | head | speaker | ground | card | full | transition
    sound: str
    triggers: tuple
    draw: Callable | None
    label: str


CATALOG: dict[str, Asset] = {}


def asset(id_, kind, place, sound, triggers, label):
    def deco(fn):
        CATALOG[id_] = Asset(id_, kind, place, sound, tuple(triggers), fn, label)
        return fn
    return deco


# ---- nature (12)
@asset("sun", "nature", "sky", "chime", ("सूरज", "धूप", "सुबह"), "Smiling sun with turning rays")
def _sun(B, a, b, x, y, R):
    z = B.z
    rays = " ".join(poly([(math.cos(math.radians(k * 30)) * 150 * z - math.sin(math.radians(k * 30)) * 14 * z,
                           math.sin(math.radians(k * 30)) * 150 * z + math.cos(math.radians(k * 30)) * 14 * z),
                          (math.cos(math.radians(k * 30)) * 100 * z, math.sin(math.radians(k * 30)) * 100 * z),
                          (math.cos(math.radians(k * 30)) * 150 * z + math.sin(math.radians(k * 30)) * 14 * z,
                           math.sin(math.radians(k * 30)) * 150 * z - math.cos(math.radians(k * 30)) * 14 * z)])
                    for k in range(12))
    B.shape(31, a, b, x, y, rays, ORANGE, extra=pop(400) + rf"\t(400,{int((b - a) * 1000)},\frz-60)")
    B.shape(32, a, b, x, y, circle(92 * z), YELLOW, bord=5 * z, bcol=ORANGE, extra=pop(350))
    for dx in (-30, 30):
        B.shape(33, a, b, x + dx * z, y - 14 * z, ellipse(9 * z, 13 * z), INK, extra=pop(350))
    B.shape(33, a, b, x, y + 22 * z, ring_arc(40 * z, 30 * z, 20, 160, 12), INK, extra=pop(350))


@asset("moon", "nature", "sky", "chime", ("चाँद", "चंदा", "चांद"), "Sleepy crescent moon")
def _moon(B, a, b, x, y, R):
    z = B.z
    B.shape(31, a, b, x, y, circle(130 * z), C("#FFF6C8"), alpha="&HC0&", extra=r"\blur18" + pulse(b - a, 90, 110, 1.6))
    B.shape(32, a, b, x, y, crescent(100 * z), C("#FFE680"), bord=4 * z, bcol=C("#E0B000"),
            extra=pop(400) + wobble(b - a, 5, 2.4))


@asset("star_twinkle", "nature", "sky", "sparkle", ("तारे", "तारा", "सितारे"), "Twinkling stars")
def _stars(B, a, b, x, y, R):
    z = B.z
    for k in range(9):
        sx, sy = R.uniform(80, B.W - 80), y + R.uniform(-220, 220) * z
        d = R.uniform(0, 1.2)
        B.shape(31, a + d * .3, b, sx, sy, star(R.uniform(16, 34) * z, None, 5), C("#FFF3A0"),
                extra=pop(300) + pulse(b - a, 60, 120, R.uniform(.5, 1.0)))


@asset("clouds", "nature", "sky", "whoosh", ("बादल",), "Drifting fluffy clouds")
def _clouds(B, a, b, x, y, R):
    z = B.z
    for k in range(3):
        w = R.uniform(200, 300) * z
        yy = y + (k - 1) * 120 * z
        x0 = R.uniform(-100, B.W * .6)
        B.moving(30, a, b, x0, yy, x0 + 160 * z * (1 if k % 2 else -1), yy, cloud(w), WHITE, alpha="&H10&",
                 bord=3 * z, bcol=SKY, fad=(300, 400))


@asset("rain", "nature", "full", "rain", ("बारिश", "बरसा", "बरसने", "बूँद"), "Gentle rain")
def _rain(B, a, b, x, y, R):
    z, dur = B.z, b - a
    for k in range(46):
        sx = R.uniform(0, B.W)
        t0 = a + R.uniform(0, max(.1, dur - .8))
        B.moving(35, t0, t0 + .85, sx, R.uniform(150, 600) * z, sx - 60 * z, (R.uniform(1300, 1700)) * z,
                 drop(16 * z), C("#7EC8FF"), alpha="&H20&", fad=(60, 120), extra=r"\frz-8")


@asset("snow", "nature", "full", "chime", ("बर्फ", "बर्फ़", "ठंड"), "Soft falling snow")
def _snow(B, a, b, x, y, R):
    z, dur = B.z, b - a
    for k in range(40):
        sx = R.uniform(0, B.W)
        t0 = a + R.uniform(0, max(.1, dur - 2.2))
        B.moving(35, t0, t0 + 2.4, sx, R.uniform(100, 500) * z, sx + R.uniform(-90, 90) * z, R.uniform(1200, 1750) * z,
                 circle(R.uniform(7, 14) * z), WHITE, alpha="&H18&", extra=r"\blur1.5", fad=(200, 300))


@asset("rainbow", "nature", "sky", "magic", ("इंद्रधनुष", "सतरंगी"), "Rainbow that paints itself in")
def _rainbow(B, a, b, x, y, R):
    z = B.z
    ro = 400 * z
    for k, col in enumerate(RAINBOW):
        B.ev(30, a, b, rf"\an7\pos({_n(x)},{_n(y + 200 * z)})\p1\bord0\shad0\1c{col}\1a&H18&\fad(200,300)"
                       rf"\clip({_n(x - ro)},0,{_n(x - ro)},{B.H})\t(0,900,\clip({_n(x - ro)},0,{_n(x + ro)},{B.H}))",
             ring_arc(ro - k * 30 * z, ro - (k + 1) * 30 * z, 180, 360) + r"{\p0}")


@asset("wind_swirl", "nature", "full", "wind", ("हवा", "आँधी", "हवाएँ"), "Swirling wind streaks")
def _wind(B, a, b, x, y, R):
    z, dur = B.z, b - a
    for k in range(6):
        yy = R.uniform(500, 1400) * z
        t0 = a + R.uniform(0, max(.1, dur - 1.1))
        B.moving(34, t0, t0 + 1.1, -300 * z, yy, B.W + 300 * z, yy - 60 * z, rrect(260 * z, 10 * z, 5 * z), WHITE,
                 alpha="&H40&", fad=(150, 300))
        B.moving(34, t0, t0 + 1.1, -160 * z, yy - 18 * z, B.W + 440 * z, yy - 78 * z, circle(22 * z), WHITE,
                 alpha="&HFF&", bord=6 * z, bcol=WHITE, fad=(150, 300))


@asset("leaves_fall", "nature", "full", "whoosh", ("पत्ते", "पत्ती", "पतझड़"), "Leaves floating down")
def _leaves(B, a, b, x, y, R):
    z, dur = B.z, b - a
    for k in range(14):
        sx = R.uniform(0, B.W)
        t0 = a + R.uniform(0, max(.1, dur - 2.4))
        col = R.choice([C("#7BC950"), C("#F4A259"), C("#E76F51"), C("#F6D55C")])
        B.moving(35, t0, t0 + 2.6, sx, R.uniform(150, 500) * z, sx + R.uniform(-200, 200) * z, R.uniform(1100, 1600) * z,
                 leaf(22 * z), col, extra=wobble(2.6, 50, .9), fad=(200, 300))


@asset("flowers_bloom", "nature", "ground", "pop", ("फूल", "बगीचा", "बगिया"), "Flowers popping up")
def _flowers(B, a, b, x, y, R):
    z = B.z
    for k in range(7):
        fx, fy = R.uniform(60, B.W - 60), y + R.uniform(-30, 60) * z
        d = a + k * .12
        col = R.choice([PINK, RED, YELLOW, PURPLE, ORANGE])
        petals = " ".join(circle(17 * z, math.cos(math.radians(p * 72)) * 22 * z, math.sin(math.radians(p * 72)) * 22 * z)
                          for p in range(5))
        B.shape(36, d, b, fx, fy, rrect(6 * z, 60 * z, 3 * z, 0, 34 * z), GREEN, extra=pop(300))
        B.shape(37, d, b, fx, fy, petals, col, bord=3 * z, extra=pop(320) + wobble(b - d, 6, 1.4))
        B.shape(38, d, b, fx, fy, circle(12 * z), YELLOW, bord=2 * z, extra=pop(320))


@asset("lightning_soft", "nature", "sky", "rumble", ("बिजली चमकी", "गरज", "कड़क"), "Soft cartoon lightning")
def _lightning(B, a, b, x, y, R):
    z = B.z
    B.ev(29, a, a + .35, rf"\an7\pos(0,0)\p1\bord0\shad0\1c{WHITE}\1a&H90&\fad(40,250)",
         poly([(0, 0), (B.W, 0), (B.W, B.H), (0, B.H)]) + r"{\p0}")
    B.shape(32, a, min(b, a + 1.2), x, y, bolt(120 * z), YELLOW, bord=5 * z, bcol=ORANGE, extra=pop(160), fad=(40, 300))


@asset("night_sky", "nature", "full", "crickets", ("रात", "रात को", "अंधेरा"), "Starry night glow")
def _night(B, a, b, x, y, R):
    z = B.z
    B.ev(28, a, b, rf"\an7\pos(0,0)\p1\bord0\shad0\1c{NAVY}\1a&H90&\fad(500,500)",
         poly([(0, 0), (B.W, 0), (B.W, B.H * .55), (0, B.H * .55)]) + r"{\p0}")
    _stars(B, a, b, x, 560 * z, R)


# ---- emotions (12), placed next to the speaking character's head
@asset("hearts", "emotion", "head", "chime", ("प्यार", "दोस्त", "प्यारा", "प्यारी"), "Floating hearts")
def _hearts(B, a, b, x, y, R):
    z = B.z
    for k in range(5):
        t0 = a + k * .22
        sx = x + R.uniform(-110, 110) * z
        B.moving(40, t0, min(b, t0 + 1.8), sx, y, sx + R.uniform(-40, 40) * z, y - 260 * z, heart(R.uniform(26, 40) * z),
                 R.choice([RED, PINK]), bord=3 * z, bcol=C("#C2185B"), extra=pop(240) + wobble(1.8, 10, .6))


@asset("happy_burst", "emotion", "head", "boing", ("खुश", "वाह", "मज़ा", "मजा"), "Happy burst lines")
def _burst(B, a, b, x, y, R):
    z = B.z
    for k in range(10):
        ang = math.radians(k * 36)
        p = rrect(44 * z, 12 * z, 6 * z)
        B.ev(40, a, min(b, a + 1.0), rf"\an7\move({_n(x + math.cos(ang) * 90 * z)},{_n(y + math.sin(ang) * 90 * z)},"
                                     rf"{_n(x + math.cos(ang) * 170 * z)},{_n(y + math.sin(ang) * 170 * z)},0,500)"
                                     rf"\frz{-math.degrees(ang):.0f}\p1\bord0\shad0\1c{YELLOW}\fad(60,400)", p + r"{\p0}")


@asset("surprise_marks", "emotion", "head", "boing", ("अरे", "अरे!", "ओह", "हैरान", "अचानक"), "Surprise marks !")
def _surprise(B, a, b, x, y, R):
    z = B.z
    for k, dx in enumerate((-60, 0, 60)):
        B.text(41, a + k * .08, min(b, a + 1.6), x + dx * z, y - 40 * z - (20 if k == 1 else 0) * z, "!", 120 * z, YELLOW,
               outline=7 * z, extra=pop(220, 130) + rf"\frz{(-14, 0, 14)[k]}")


@asset("question_bounce", "emotion", "head", "boing", ("क्यों", "कैसे", "क्या करें", "सोचा"), "Bouncing question mark")
def _question(B, a, b, x, y, R):
    z = B.z
    dur = b - a
    bounce = "".join(rf"\t({int(t * 1000)},{int((t + .25) * 1000)},\fscy88\fscx110)\t({int((t + .25) * 1000)},"
                     rf"{int((t + .5) * 1000)},\fscy106\fscx96)" for t in [i * .5 for i in range(int(dur / .5))])
    B.text(41, a, b, x + 40 * z, y - 50 * z, "?", 150 * z, SKY, outline=8 * z, extra=pop(260) + bounce)


@asset("idea_bulb", "emotion", "head", "ding", ("आइडिया", "तरकीब", "उपाय", "सूझा", "समझ गया"), "Glowing idea bulb")
def _bulb(B, a, b, x, y, R):
    z = B.z
    yy = y - 80 * z
    B.shape(40, a, b, x, yy, circle(95 * z), C("#FFF59D"), alpha="&H90&", extra=r"\blur20" + pulse(b - a, 85, 115, .7))
    for k in range(8):
        ang = math.radians(k * 45)
        B.shape(41, a + .15, b, x + math.cos(ang) * 92 * z, yy + math.sin(ang) * 92 * z, rrect(26 * z, 9 * z, 4 * z),
                YELLOW, extra=rf"\frz{-math.degrees(ang):.0f}" + pop(240))
    B.shape(42, a, b, x, yy, circle(52 * z), YELLOW, bord=5 * z, extra=pop(300))
    B.shape(42, a, b, x, yy + 62 * z, rrect(44 * z, 30 * z, 6 * z), GREY, bord=4 * z, extra=pop(300))


@asset("sweat_drop", "emotion", "head", "boing", ("घबरा", "पसीना", "उफ़", "उफ्फ"), "Nervous sweat drop")
def _sweat(B, a, b, x, y, R):
    z = B.z
    B.moving(41, a, min(b, a + 1.6), x + 90 * z, y - 30 * z, x + 96 * z, y + 40 * z, drop(34 * z), C("#9ED8FF"),
             bord=4 * z, bcol=BLUE, extra=pop(220))


@asset("tears", "emotion", "head", "boing", ("रोने", "रो पड़ा", "उदास", "दुखी"), "Little tear drops")
def _tears(B, a, b, x, y, R):
    z = B.z
    for k, dx in enumerate((-40, 40)):
        for j in range(3):
            t0 = a + j * .5 + k * .15
            B.moving(41, t0, min(b, t0 + .8), x + dx * z, y + 20 * z, x + dx * 1.6 * z, y + 110 * z, drop(16 * z),
                     C("#8FD3FF"), bord=2 * z, bcol=BLUE, fad=(80, 200))


@asset("anger_puff", "emotion", "head", "boing", ("गुस्सा", "नाराज़", "नाराज"), "Grumpy steam puffs")
def _anger(B, a, b, x, y, R):
    z = B.z
    for k in range(4):
        t0 = a + k * .3
        side = -1 if k % 2 else 1
        B.moving(41, t0, min(b, t0 + 1.0), x + side * 70 * z, y - 40 * z, x + side * 140 * z, y - 140 * z,
                 cloud(70 * z), GREY, alpha="&H30&", extra=pop(200), fad=(60, 400))


@asset("zzz_sleep", "emotion", "head", "snore", ("सो", "सोने", "नींद", "सपने", "सो गया", "सो गई"), "Floating Zzz")
def _zzz(B, a, b, x, y, R):
    z = B.z
    t = a
    while t < b - .3:
        for k in range(3):
            t0 = t + k * .35
            B.text(42, t0, min(b, t0 + 1.6), x + (70 + k * 40) * z, y - (60 + k * 60) * z, "Z", (54 + k * 14) * z,
                   SKY, outline=5 * z, extra=pop(200) + r"\t(\frz14)")
        t += 1.6


@asset("music_notes", "emotion", "head", "chime", ("गाना", "गाने", "गाया", "गुनगुना", "नाच"), "Dancing music notes")
def _notes(B, a, b, x, y, R):
    z = B.z
    for k in range(6):
        t0 = a + k * .28
        sx = x + R.uniform(-140, 140) * z
        note = ellipse(20 * z, 15 * z, 0, 34 * z) + " " + rrect(7 * z, 66 * z, 3 * z, 17 * z, 0) + " " + \
            poly([(14 * z, -33 * z), (44 * z, -20 * z), (44 * z, -6 * z), (14 * z, -18 * z)])
        B.moving(41, t0, min(b, t0 + 1.8), sx, y, sx + R.uniform(-60, 60) * z, y - 240 * z, note,
                 R.choice([PURPLE, BLUE, PINK, GREEN]), bord=3 * z, extra=pop(200) + wobble(1.8, 14, .5))


@asset("laugh_lines", "emotion", "head", "boing", ("हा हा", "हाहा", "हँस", "हंस", "हँसी"), "Ha-ha laugh text")
def _laugh(B, a, b, x, y, R):
    z = B.z
    for k, (dx, dy) in enumerate(((-110, -40), (100, -80), (-60, -150))):
        B.text(41, a + k * .2, min(b, a + 1.8), x + dx * z, y + dy * z, "हा!", 72 * z, ORANGE, outline=6 * z,
               extra=pop(200) + wobble(1.6, 12, .3))


@asset("dizzy_stars", "emotion", "head", "boing", ("चक्कर", "धप्प", "धड़ाम", "गिर गया", "गिर गई"), "Stars circling the head")
def _dizzy(B, a, b, x, y, R):
    z = B.z
    steps = 24
    span = min(2.4, b - a)
    for k in range(3):
        for i in range(steps):
            ang = math.radians(i * 360 * 2 / steps + k * 120)
            t0 = a + span * i / steps
            B.shape(41, t0, t0 + span / steps + .02, x + math.cos(ang) * 95 * z, y - 30 * z + math.sin(ang) * 28 * z,
                    star(24 * z), YELLOW, bord=3 * z, bcol=ORANGE, fad=(0, 0))


# ---- magic and celebration (10)
@asset("sparkle", "magic", "speaker", "sparkle", ("चमक", "चमका", "चमकी", "चमकने"), "Sparkles")
def _sparkle(B, a, b, x, y, R):
    z = B.z
    for k in range(8):
        t0 = a + R.uniform(0, min(1.2, b - a - .3))
        B.shape(45, t0, min(b, t0 + .7), x + R.uniform(-200, 200) * z, y + R.uniform(-250, 150) * z,
                star(R.uniform(22, 40) * z, R.uniform(5, 8) * z, 4), WHITE, bord=2 * z, bcol=YELLOW,
                extra=pop(200, 140) + r"\t(300,700,\fscx0\fscy0\frz90)", fad=(0, 100))


@asset("magic_trail", "magic", "speaker", "magic", ("जादू", "जादुई", "छू मंतर", "छूमंतर"), "Magic sparkle trail")
def _magic(B, a, b, x, y, R):
    z = B.z
    for i in range(18):
        t = i / 17
        px = x - 320 * z + 640 * z * t
        py = y - 120 * z - math.sin(t * math.pi) * 260 * z
        t0 = a + t * .9
        B.shape(45, t0, min(b, t0 + .9), px, py, star(28 * z, 7 * z, 4), R.choice([YELLOW, PINK, SKY, WHITE]),
                extra=pop(160, 150) + r"\t(200,900,\fscx20\fscy20)", fad=(0, 300))


@asset("confetti", "magic", "full", "tada", ("जश्न", "बधाई", "हुर्रे", "हुर्रे!", "जीत गए"), "Confetti shower")
def _confetti(B, a, b, x, y, R):
    z = B.z
    for k in range(60):
        sx = R.uniform(0, B.W)
        t0 = a + R.uniform(0, .6)
        B.moving(46, t0, min(b, t0 + 2.4), sx, -40, sx + R.uniform(-160, 160) * z, R.uniform(1100, 1800) * z,
                 rrect(R.uniform(14, 22) * z, R.uniform(26, 36) * z, 3 * z), R.choice(PARTY),
                 extra=rf"\frz{R.randint(0, 360)}\t(\frz{R.randint(400, 900)}\frx{R.randint(180, 720)})", fad=(0, 300))


@asset("balloons", "magic", "full", "pop", ("गुब्बारे", "गुब्बारा", "जन्मदिन", "पार्टी"), "Rising balloons")
def _balloons(B, a, b, x, y, R):
    z = B.z
    for k in range(7):
        sx = R.uniform(80, B.W - 80)
        t0 = a + k * .15
        col = R.choice(PARTY)
        body = ellipse(52 * z, 64 * z) + " " + poly([(0, 60 * z), (-10 * z, 76 * z), (10 * z, 76 * z)])
        B.moving(46, t0, min(b, t0 + 3.2), sx, B.H + 100 * z, sx + R.uniform(-80, 80) * z, -200 * z, body, col,
                 bord=3 * z, extra=wobble(3.2, 6, 1.0), fad=(0, 0))
        B.moving(45, t0, min(b, t0 + 3.2), sx, B.H + 100 * z, sx + R.uniform(-80, 80) * z, -200 * z,
                 rrect(3 * z, 110 * z, 1, 0, 132 * z), INK, fad=(0, 0))


@asset("fireworks", "magic", "sky", "tada", ("आतिशबाज़ी", "दिवाली", "रोशनी"), "Gentle fireworks bursts")
def _fireworks(B, a, b, x, y, R):
    z = B.z
    for burst in range(3):
        cx, cy = R.uniform(200, B.W - 200), y + R.uniform(-150, 150) * z
        t0 = a + burst * .5
        col = R.choice(PARTY)
        for k in range(14):
            ang = math.radians(k * 360 / 14)
            B.moving(44, t0, min(b, t0 + 1.0), cx, cy, cx + math.cos(ang) * 170 * z, cy + math.sin(ang) * 170 * z,
                     circle(9 * z), col, extra=r"\blur1", fad=(0, 500))


@asset("glitter_rain", "magic", "full", "sparkle", ("सुनहरा", "सुनहरी", "चमचमा"), "Glitter rain")
def _glitter(B, a, b, x, y, R):
    z = B.z
    for k in range(36):
        sx = R.uniform(0, B.W)
        t0 = a + R.uniform(0, max(.1, b - a - 1.4))
        B.moving(46, t0, t0 + 1.5, sx, R.uniform(0, 400) * z, sx, R.uniform(1000, 1500) * z, star(12 * z, 3 * z, 4),
                 R.choice([GOLD, WHITE, YELLOW]), extra=r"\t(\frz180)", fad=(100, 300))


@asset("star_burst", "magic", "card", "tada", ("शाबाश", "बहुत बढ़िया", "कमाल"), "Spinning star burst")
def _starburst(B, a, b, x, y, R):
    z = B.z
    rays = " ".join(poly([(0, 0), (math.cos(math.radians(k * 30 - 4)) * 520 * z, math.sin(math.radians(k * 30 - 4)) * 520 * z),
                          (math.cos(math.radians(k * 30 + 4)) * 520 * z, math.sin(math.radians(k * 30 + 4)) * 520 * z)])
                    for k in range(12))
    B.shape(27, a, b, x, y, rays, YELLOW, alpha="&HB0&", extra=pop(300) + rf"\t(\frz{-45 * (b - a):.0f})")
    B.shape(44, a, min(b, a + 1.4), x, y, star(110 * z), GOLD, bord=6 * z, bcol=ORANGE, extra=pop(300, 130),
            fad=(0, 300))


@asset("trophy", "magic", "card", "tada", ("इनाम", "जीत", "जीता", "जीती", "विजेता"), "Golden trophy")
def _trophy(B, a, b, x, y, R):
    z = B.z
    cup = poly([(-80 * z, -90 * z), (80 * z, -90 * z), (60 * z, 10 * z), (20 * z, 40 * z), (20 * z, 80 * z),
                (-20 * z, 80 * z), (-20 * z, 40 * z), (-60 * z, 10 * z)])
    B.shape(44, a, b, x - 92 * z, y - 50 * z, circle(34 * z), GOLD, alpha="&HFF&", bord=12 * z, bcol=GOLD, extra=pop(300))
    B.shape(44, a, b, x + 92 * z, y - 50 * z, circle(34 * z), GOLD, alpha="&HFF&", bord=12 * z, bcol=GOLD, extra=pop(300))
    B.shape(45, a, b, x, y, cup, GOLD, bord=5 * z, bcol=ORANGE, extra=pop(300))
    B.shape(45, a, b, x, y + 100 * z, rrect(120 * z, 34 * z, 8 * z), BROWN, bord=4 * z, extra=pop(300))
    B.shape(46, a + .2, b, x, y - 40 * z, star(28 * z), WHITE, extra=pop(260))
    _sparkle(B, a + .3, b, x, y - 40 * z, R)


@asset("medal", "magic", "card", "ding", ("मेडल", "पदक", "सबसे अच्छा"), "Gold medal")
def _medal(B, a, b, x, y, R):
    z = B.z
    B.shape(44, a, b, x, y - 120 * z, poly([(-60 * z, -80 * z), (-20 * z, -80 * z), (10 * z, 20 * z), (-30 * z, 20 * z)]),
            BLUE, extra=pop(260))
    B.shape(44, a, b, x, y - 120 * z, poly([(60 * z, -80 * z), (20 * z, -80 * z), (-10 * z, 20 * z), (30 * z, 20 * z)]),
            RED, extra=pop(260))
    B.shape(45, a, b, x, y, circle(80 * z), GOLD, bord=6 * z, bcol=ORANGE, extra=pop(300) + wobble(b - a, 8, 1.2))
    B.shape(46, a, b, x, y, star(44 * z), WHITE, alpha="&H30&", extra=pop(300) + wobble(b - a, 8, 1.2))


@asset("gift_pop", "magic", "card", "pop", ("तोहफ़ा", "तोहफा", "उपहार", "गिफ्ट"), "Gift box that pops open")
def _gift(B, a, b, x, y, R):
    z = B.z
    B.shape(44, a, b, x, y + 20 * z, rrect(180 * z, 140 * z, 14 * z), RED, bord=5 * z, extra=pop(280))
    B.shape(45, a, b, x, y + 20 * z, rrect(34 * z, 140 * z, 4 * z), YELLOW, extra=pop(280))
    lid = rrect(210 * z, 46 * z, 10 * z) + " " + circle(28 * z, -30 * z, -40 * z) + " " + circle(28 * z, 30 * z, -40 * z)
    B.ev(46, a, b, rf"\an7\move({_n(x)},{_n(y - 70 * z)},{_n(x + 40 * z)},{_n(y - 210 * z)},600,900)\p1\bord5\shad0"
                   rf"\3c{INK}\1c{YELLOW}\fad(100,200)\t(600,900,\frz-18)", lid + r"{\p0}")
    _sparkle(B, a + .7, b, x, y - 120 * z, R)


# ---- interaction (10): drawn by the renderer at the pause of an "ask" scene
@asset("countdown_3_2_1", "interaction", "card", "tick", (), "3-2-1 thinking timer")
def _countdown(B, a, b, x, y, R):
    z = B.z
    step = (b - a) / 3
    for k, n in enumerate(("3", "2", "1")):
        t0 = a + k * step
        B.shape(66, t0, t0 + step, x, y, circle(70 * z), (ORANGE, YELLOW, GREEN)[k], bord=7 * z, bcol=WHITE,
                extra=pop(220, 125), fad=(0, 80))
        B.text(67, t0, t0 + step, x, y + 2 * z, n, 96 * z, WHITE, outline=6 * z, extra=pop(220, 125), fad=(0, 80))


@asset("quiz_card", "interaction", "card", "pop", (), "Question card with answer options")
def _quiz(B, a, b, x, y, R, prompt="", options=(), right=-1, reveal_at=None):
    z = B.z
    w, h = 900 * z, (330 if options else 230) * z
    breathe = pulse(b - a, 98, 102, 1.0, start=.4)  # the card gently breathes while the child thinks
    B.shape(62, a, b, x, y, rrect(w, h, 42 * z), WHITE, bord=8 * z, bcol=PURPLE, extra=pop(300, 108) + breathe)
    B.shape(63, a, b, x, y - h / 2, rrect(150 * z, 56 * z, 28 * z), PURPLE, extra=pop(300, 108))
    B.text(64, a, b, x, y - h / 2, "सवाल", 40 * z, WHITE, outline=0, extra=pop(300, 108))
    B.text(64, a, b, x, y - (60 if options else 10) * z, prompt, 66 * z, INK, outline=0, extra=pop(320, 108),
           width=820 * z, lines=1 if options else 2)
    for k, opt in enumerate(list(options)[:2]):
        ox = x + (-215 if k == 0 else 215) * z
        oy = y + 85 * z
        col = (SKY, PINK)[k]
        B.shape(63, a + .2, b, ox, oy, rrect(390 * z, 96 * z, 48 * z), col, bord=5 * z, bcol=INK, extra=pop(260))
        B.text(64, a + .2, b, ox, oy, f"{'AB'[k]}. {opt}", 52 * z, INK, outline=0, extra=pop(260), width=350 * z, lines=1)
        if reveal_at is not None and k == right:
            B.shape(65, reveal_at, b, ox, oy, rrect(400 * z, 106 * z, 53 * z), GREEN, alpha="&HFF&", bord=9 * z,
                    bcol=GREEN, extra=pulse(b - reveal_at, 96, 106, .4), fad=(0, 100))


@asset("count_numbers", "interaction", "full", "pop", ("गिनो", "गिनती", "कितने"), "Numbers popping as kids count")
def _count(B, a, b, x, y, R, n=3, spots=None, step=None):
    z = B.z
    spots = spots or [(B.W * (k + 1) / (n + 1), y) for k in range(n)]
    step = step or min(.7, (b - a) / max(1, n + 1))
    for k in range(n):
        sx, sy = spots[k % len(spots)]
        t0 = a + k * step
        B.shape(66, t0, b, sx, sy, circle(56 * z), PARTY[k % len(PARTY)], bord=6 * z, bcol=WHITE, extra=pop(220, 130))
        B.text(67, t0, b, sx, sy + 2 * z, str(k + 1), 76 * z, WHITE, outline=5 * z, extra=pop(220, 130))


# things a child can count on screen; the writer names one, or we guess it from the question's words
COUNT_ITEMS = ("pebble", "apple", "star", "fish", "flower", "balloon", "ball", "banana", "egg", "heart", "leaf", "mango")
ITEM_WORDS = {"कंकड़": "pebble", "पत्थर": "pebble", "सेब": "apple", "तार": "star", "मछ": "fish", "फूल": "flower",
              "गुब्बार": "balloon", "गेंद": "ball", "केल": "banana", "अंड": "egg", "दिल": "heart", "पत्त": "leaf",
              "आम": "mango"}


def guess_item(*texts: str) -> str:
    """The countable thing a Hindi question talks about ("कितने कंकड़?" -> pebble); a star when unsure."""
    for t in texts:
        for w, item in ITEM_WORDS.items():
            if t and _hit(w, t):
                return item
    return "star"


def _item(B, layer, a, b, x, y, item, k, extra):
    """One countable thing, about 110 px tall at 1080x1920, sitting on (x, y)."""
    z = B.z
    s = 52 * z
    if item == "pebble":
        B.shape(layer, a, b, x, y - s * .55, ellipse(s * 1.05, s * .62), (GREY, C("#9AA3B0"), C("#C9CED6"))[k % 3],
                bord=4 * z, extra=extra)
        B.shape(layer + 1, a, b, x - s * .35, y - s * .8, ellipse(s * .28, s * .14), WHITE, alpha="&H70&", extra=extra)
    elif item in ("apple", "mango"):
        body = RED if item == "apple" else C("#FFB627")
        B.shape(layer, a, b, x, y - s, circle(s * .9), body, bord=4 * z, extra=extra)
        B.shape(layer + 1, a, b, x + s * .3, y - s * 2.0, leaf(s * .55), GREEN, bord=3 * z, extra=extra)
        B.shape(layer + 1, a, b, x - s * .35, y - s * 1.3, ellipse(s * .2, s * .12), WHITE, alpha="&H60&", extra=extra)
    elif item == "star":
        B.shape(layer, a, b, x, y - s, star(s * 1.0), YELLOW, bord=4 * z, bcol=ORANGE, extra=extra)
    elif item == "heart":
        B.shape(layer, a, b, x, y - s * 1.1, heart(s * 1.6), PINK, bord=4 * z, extra=extra)
    elif item == "fish":
        col = (ORANGE, SKY, PINK)[k % 3]
        B.shape(layer, a, b, x + s * .8, y - s * .7, poly([(0, 0), (s * .7, -s * .5), (s * .7, s * .5)]), col, bord=4 * z,
                extra=extra)
        B.shape(layer + 1, a, b, x, y - s * .7, ellipse(s * 1.0, s * .6), col, bord=4 * z, extra=extra)
        B.shape(layer + 2, a, b, x - s * .45, y - s * .85, circle(s * .13), INK, extra=extra)
    elif item == "flower":
        for j in range(5):
            ang = math.radians(j * 72 - 90)
            B.shape(layer, a, b, x + math.cos(ang) * s * .55, y - s * 1.1 + math.sin(ang) * s * .55, circle(s * .38),
                    (PINK, PURPLE, RED)[k % 3], bord=3 * z, extra=extra)
        B.shape(layer + 1, a, b, x, y - s * 1.1, circle(s * .32), YELLOW, bord=3 * z, extra=extra)
    elif item == "balloon":
        col = PARTY[k % len(PARTY)]
        B.shape(layer, a, b, x, y - s * .2, rrect(3 * z, s * 1.0, 1 * z), INK, extra=extra)
        B.shape(layer + 1, a, b, x, y - s * 1.5, ellipse(s * .75, s * .92), col, bord=4 * z, extra=extra)
    elif item == "ball":
        B.shape(layer, a, b, x, y - s * .85, circle(s * .85), PARTY[k % len(PARTY)], bord=4 * z, extra=extra)
        B.shape(layer + 1, a, b, x, y - s * .85, rrect(s * 1.7, s * .3, s * .15), WHITE, extra=extra)
    elif item == "banana":
        B.shape(layer, a, b, x, y - s * .7, crescent(s * .9), YELLOW, bord=4 * z, extra=extra + r"\frz-120")
    elif item == "egg":
        B.shape(layer, a, b, x, y - s * .95, ellipse(s * .68, s * .9), C("#FFF8E7"), bord=4 * z, extra=extra)
    else:  # leaf
        B.shape(layer, a, b, x, y - s * .9, leaf(s * 1.4), (GREEN, LIME, C("#2E9E4A"))[k % 3], bord=3 * z, extra=extra)


@asset("count_items", "interaction", "ground", "pop", (), "Things to count, popping in one by one")
def _count_items(B, a, b, x, y, R, n=3, item="star", spots=None):
    z = B.z
    spots = spots or item_spots(n, B.W, B.H)
    step = min(.45, max(.18, (b - a) * .25 / max(1, n)))
    for k in range(n):
        sx, sy = spots[k]
        _item(B, 64, a + k * step, b, sx, sy, item, k, pop(240, 126) + wobble(b - a, 7, .8 + .1 * (k % 3)))


def item_spots(n: int, W: int, H: int) -> list[tuple[float, float]]:
    """Where n countable things sit: one row low on the screen (two rows for more than five), clear of the captions."""
    rows = [list(range(n))] if n <= 5 else [list(range((n + 1) // 2)), list(range((n + 1) // 2, n))]
    out = []
    for r, row in enumerate(rows):
        for j, _ in enumerate(row):
            out.append((W * (j + 1) / (len(row) + 1), H * (.905 if len(rows) == 1 else (.88 + r * .075))))
    return out


@asset("find_circle", "interaction", "speaker", "ding", ("ढूँढो", "ढूंढो", "कहाँ है", "कहां है"), "Pulsing find-it circle")
def _find(B, a, b, x, y, R, radius=230):
    z = B.z
    B.shape(66, a, b, x, y, ellipse(radius * .8 * z, radius * z), WHITE, alpha="&HFF&", bord=14 * z, bcol=YELLOW,
            extra=pop(260) + pulse(b - a, 94, 108, .5))
    B.shape(65, a, b, x, y, ellipse(radius * .8 * z, radius * z), WHITE, alpha="&HFF&", bord=26 * z, bcol=ORANGE,
            extra=r"\blur8" + pop(260) + pulse(b - a, 94, 108, .5))


@asset("repeat_bubble", "interaction", "card", "pop", ("बोलो", "साथ में", "दोहराओ"), "Say-it-with-me bubble")
def _repeat(B, a, b, x, y, R, phrase=""):
    z = B.z
    B.shape(62, a, b, x, y, rrect(880 * z, 220 * z, 110 * z), C("#FFF4D6"), bord=8 * z, bcol=ORANGE, extra=pop(300, 108))
    B.shape(62, a, b, x - 260 * z, y + 120 * z, poly([(0, 0), (60 * z, 0), (-20 * z, 70 * z)]), C("#FFF4D6"), bord=0)
    B.text(64, a, b, x, y - 50 * z, "बोलो मेरे साथ!", 44 * z, ORANGE, outline=0, extra=pop(300, 108))
    B.text(64, a + .15, b, x, y + 30 * z, phrase, 64 * z, INK, outline=0, extra=pop(320, 112) + pulse(b - a - .2, 97, 104, .7),
           width=800 * z, lines=2)


@asset("think_cloud", "interaction", "head", "pop", ("सोचो", "सोचते", "सोच"), "Thought cloud")
def _think(B, a, b, x, y, R, text_="?"):
    z = B.z
    B.shape(60, a, b, x + 40 * z, y - 30 * z, circle(14 * z), WHITE, bord=4 * z, extra=pop(160))
    B.shape(60, a + .1, b, x + 80 * z, y - 80 * z, circle(22 * z), WHITE, bord=4 * z, extra=pop(160))
    B.shape(61, a + .2, b, x + 150 * z, y - 190 * z, cloud(200 * z), WHITE, bord=5 * z, extra=pop(240))
    B.text(62, a + .3, b, x + 160 * z, y - 205 * z, text_, 80 * z, PURPLE, outline=0, extra=pop(240) + wobble(b - a, 8, .8))


@asset("thumbs_up", "interaction", "card", "ding", ("बढ़िया", "अच्छा किया", "सही"), "Thumbs up")
def _thumbs(B, a, b, x, y, R):
    z = B.z
    fist = rrect(130 * z, 120 * z, 34 * z, 0, 30 * z)
    thumb = rrect(46 * z, 120 * z, 23 * z, -32 * z, -60 * z)
    cuff = rrect(52 * z, 140 * z, 10 * z, -88 * z, 30 * z)
    for p, col in ((cuff, BLUE), (fist, C("#FFC48C")), (thumb, C("#FFC48C"))):
        B.shape(66, a, b, x, y, p, col, bord=5 * z, extra=pop(260, 130) + wobble(b - a, 6, .8))


@asset("check_tick", "interaction", "card", "correct", (), "Big green tick")
def _check(B, a, b, x, y, R):
    z = B.z
    B.shape(66, a, b, x, y, circle(84 * z), GREEN, bord=7 * z, bcol=WHITE, extra=pop(240, 130))
    B.shape(67, a + .1, b, x, y, tick(120 * z), WHITE, extra=pop(220, 130))


@asset("clap_hands", "interaction", "card", "clap", ("ताली", "तालियाँ", "तालियां"), "Clapping hands")
def _clap(B, a, b, x, y, R):
    z = B.z
    hand = ellipse(46 * z, 70 * z)
    dur, t, sw = b - a, 0.0, ""
    while t < dur:
        sw += rf"\t({int(t * 1000)},{int((t + .18) * 1000)},\frz0)\t({int((t + .18) * 1000)},{int((t + .36) * 1000)},\frz-18)"
        t += .36
    B.shape(66, a, b, x - 50 * z, y, hand, C("#FFC48C"), bord=5 * z, extra=pop(200) + r"\frz-18" + sw)
    B.shape(66, a, b, x + 50 * z, y, hand, C("#FFC48C"), bord=5 * z, extra=pop(200) + r"\frz18" + sw.replace("frz-18", "frz18"))
    _burst(B, a, b, x, y - 40 * z, R)


@asset("sound_waves", "interaction", "head", "pop", ("आवाज़", "आवाज", "बोलो जोर से"), "Sound waves")
def _waves(B, a, b, x, y, R):
    z = B.z
    for k in range(5):
        t0 = a + k * .3
        B.shape(60, t0, min(b, t0 + 1.2), x + 90 * z, y, ring_arc(60 * z, 46 * z, -50, 50, 12), PURPLE,
                extra=r"\t(\fscx260\fscy260)", fad=(60, 600))


# ---- objects (8)
@asset("apple_drop", "object", "feet", "boing", ("सेब",), "Apple that bounces down")
def _apple(B, a, b, x, y, R):
    z = B.z
    apple = ellipse(46 * z, 42 * z) + " " + circle(30 * z, -18 * z, -10 * z) + " " + circle(30 * z, 18 * z, -10 * z)
    B.ev(44, a, b, rf"\an7\move({_n(x)},{_n(y - 700 * z)},{_n(x)},{_n(y - 45 * z)},0,600)\p1\bord5"
                   rf"\shad0\3c{INK}\1c{RED}\fad(0,200)\t(600,750,\fscy80\fscx118)\t(750,950,\fscy100\fscx100)",
         apple + r"{\p0}")
    B.ev(45, a, b, rf"\an7\move({_n(x)},{_n(y - 700 * z)},{_n(x)},{_n(y - 45 * z)},0,600)\p1\bord3"
                   rf"\shad0\3c{INK}\1c{GREEN}\fad(0,200)", leaf(16 * z).replace("m 0", "m 10", 1) + r"{\p0}")


@asset("butterfly", "object", "sky", "chime", ("तितली", "तितलियाँ"), "Fluttering butterfly")
def _butterfly(B, a, b, x, y, R):
    z = B.z
    wings = " ".join([ellipse(40 * z, 30 * z, -40 * z, -20 * z), ellipse(40 * z, 30 * z, 40 * z, -20 * z),
                      ellipse(28 * z, 22 * z, -30 * z, 22 * z), ellipse(28 * z, 22 * z, 30 * z, 22 * z)])
    flap, t = "", 0.0
    while t < b - a:
        flap += rf"\t({int(t * 1000)},{int((t + .12) * 1000)},\fscx30)\t({int((t + .12) * 1000)},{int((t + .24) * 1000)},\fscx100)"
        t += .24
    path = [(x - 300 * z, y + 80 * z), (x + 300 * z, y - 120 * z)]
    for c, al in ((R.choice([PINK, PURPLE, ORANGE]), "&H00&"),):
        B.moving(44, a, b, *path[0], *path[1], wings, c, bord=4 * z, extra=flap, alpha=al)
    B.moving(45, a, b, *path[0], *path[1], ellipse(7 * z, 34 * z), INK)


@asset("bird_flock", "object", "sky", "tweet", ("चिड़िया", "पंछी", "पक्षी", "चिड़ियाँ"), "Flying birds")
def _birds(B, a, b, x, y, R):
    z = B.z
    bird = poly([(-40 * z, -6 * z), (-18 * z, -16 * z), (0, 0), (18 * z, -16 * z), (40 * z, -6 * z), (18 * z, -6 * z),
                 (0, 10 * z), (-18 * z, -6 * z)])
    for k in range(4):
        flap, t = "", 0.0
        while t < b - a:
            flap += rf"\t({int(t * 1000)},{int((t + .18) * 1000)},\fscy-60)\t({int((t + .18) * 1000)},{int((t + .36) * 1000)},\fscy100)"
            t += .36
        yy = y + R.uniform(-120, 120) * z
        B.moving(44, a + k * .2, b, -80 - k * 70 * z, yy, B.W + 100, yy - 160 * z, bird, INK, extra=flap, fad=(0, 0))


@asset("bee_buzz", "object", "speaker", "buzz", ("मधुमक्खी", "भौंरा", "शहद"), "Buzzing bee")
def _bee(B, a, b, x, y, R):
    z = B.z
    steps = 14
    pts = [(x + math.sin(i * 1.3) * 230 * z, y - 200 * z + math.cos(i * 2.1) * 90 * z) for i in range(steps + 1)]
    seg = (b - a) / steps
    for i in range(steps):
        t0 = a + i * seg
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        B.moving(46, t0, t0 + seg + .02, x0, y0, x1, y1, ellipse(26 * z, 20 * z, 0, -26 * z) + " " + ellipse(20 * z, 16 * z, 18 * z, -28 * z),
                 WHITE, alpha="&H50&", bord=2 * z, fad=(0, 0))
        B.moving(47, t0, t0 + seg + .02, x0, y0, x1, y1, ellipse(36 * z, 26 * z), YELLOW, bord=4 * z, fad=(0, 0))
        B.moving(48, t0, t0 + seg + .02, x0, y0, x1, y1, rrect(10 * z, 46 * z, 4 * z, -8 * z) + " " + rrect(10 * z, 40 * z, 4 * z, 12 * z),
                 INK, fad=(0, 0))


@asset("fish_splash", "object", "ground", "splash", ("मछली", "मछलियाँ", "पानी में", "छपाक"), "Fish jumping with a splash")
def _fish(B, a, b, x, y, R):
    z = B.z
    fish = ellipse(56 * z, 30 * z) + " " + poly([(46 * z, 0), (90 * z, -30 * z), (90 * z, 30 * z)])
    arc = [(x - 200 * z + 400 * z * t, y - math.sin(t * math.pi) * 380 * z) for t in [i / 10 for i in range(11)]]
    seg = min(1.4, b - a) / 10
    for i in range(10):
        t0 = a + i * seg
        B.moving(46, t0, t0 + seg + .02, *arc[i], *arc[i + 1], fish, ORANGE, bord=4 * z,
                 extra=rf"\frz{25 - i * 5}", fad=(0, 0))
    for k in range(9):
        ang = math.radians(200 + k * 17)
        B.moving(46, a + 1.4, min(b, a + 2.1), x + 200 * z, y, x + 200 * z + math.cos(ang) * 120 * z,
                 y + math.sin(ang) * 120 * z, drop(14 * z), SKY, bord=2 * z, bcol=BLUE, fad=(0, 300))


@asset("bubbles", "object", "full", "bubble", ("बुलबुले", "बुलबुला", "साबुन"), "Floating bubbles")
def _bubbles(B, a, b, x, y, R):
    z = B.z
    for k in range(16):
        sx = R.uniform(60, B.W - 60)
        t0 = a + R.uniform(0, max(.1, b - a - 2))
        r = R.uniform(18, 46) * z
        B.moving(44, t0, t0 + 2.2, sx, R.uniform(1300, 1600) * z, sx + R.uniform(-80, 80) * z, R.uniform(300, 700) * z,
                 circle(r), WHITE, alpha="&HD0&", bord=3 * z, bcol=SKY, extra=wobble(2.2, 6, .8), fad=(100, 250))
        B.moving(45, t0, t0 + 2.2, sx - r * .35, R.uniform(1300, 1600) * z, sx - r * .35, R.uniform(300, 700) * z,
                 circle(r * .2), WHITE, fad=(100, 250))


@asset("footprints", "object", "ground", "step", ("पैरों के निशान", "निशान", "कदम"), "Footprints appearing")
def _footprints(B, a, b, x, y, R):
    z = B.z
    for k in range(8):
        t0 = a + k * .2
        fx = 120 * z + k * 115 * z
        fy = y + (20 if k % 2 else -20) * z
        B.shape(36, t0, b, fx, fy, ellipse(20 * z, 30 * z) + " " + circle(8 * z, 0, -40 * z) + " " + circle(7 * z, -16 * z, -34 * z)
                + " " + circle(7 * z, 16 * z, -34 * z), BROWN, alpha="&H50&", extra=r"\frz-90" + pop(150))


@asset("speed_lines", "object", "speaker", "whoosh", ("दौड़", "दौड़ा", "दौड़ी", "तेज़", "भागा"), "Zoom speed lines")
def _speed(B, a, b, x, y, R):
    z = B.z
    for k in range(9):
        yy = y + R.uniform(-300, 200) * z
        t0 = a + R.uniform(0, .6)
        B.moving(39, t0, min(b, t0 + .45), x + 380 * z, yy, x - 380 * z, yy, rrect(R.uniform(120, 260) * z, 8 * z, 4 * z),
                 WHITE, alpha="&H30&", fad=(40, 120))


# ---- frames and transitions (6)
@asset("title_ribbon", "frame", "card", "whoosh", (), "Story title ribbon")
def _ribbon(B, a, b, x, y, R, text_=""):
    z = B.z
    w = min(1000 * z, max(560 * z, text_width(safe_text(text_, 200), 64 * z) + 90 * z))  # v4.7: bigger for phones
    for side in (-1, 1):
        B.shape(70, a, b, x + side * (w / 2 + 10 * z), y + 22 * z,
                poly([(0, -44 * z), (side * 80 * z, -44 * z), (side * 50 * z, 0), (side * 80 * z, 44 * z), (0, 44 * z)]),
                C("#C2185B"), extra=pop(300))
    B.shape(71, a, b, x, y, rrect(w, 120 * z, 20 * z), PINK, bord=6 * z, bcol=C("#C2185B"), extra=pop(300, 106))
    B.text(72, a, b, x, y, text_, 64 * z, WHITE, outline=5 * z, ocol=C("#C2185B"), extra=pop(320, 106), width=w - 50 * z,
           lines=1)


@asset("moral_card", "frame", "card", "chime", ("सीख",), "Lesson card")
def _moral(B, a, b, x, y, R, text_=""):
    z = B.z
    B.shape(70, a, b, x, y, rrect(940 * z, 260 * z, 50 * z), C("#FFF8E1"), bord=9 * z, bcol=GOLD, extra=pop(320, 106))
    B.shape(71, a, b, x, y - 130 * z, rrect(220 * z, 70 * z, 35 * z), GOLD, extra=pop(320, 106))
    B.text(72, a, b, x, y - 130 * z, "सीख", 48 * z, WHITE, outline=4 * z, ocol=ORANGE, extra=pop(320, 106))
    B.text(72, a + .15, b, x, y + 25 * z, text_, 56 * z, INK, outline=0, extra=pop(340, 106), width=860 * z, lines=2)
    for dx in (-430, 430):
        B.shape(73, a + .3, b, x + dx * z, y - 110 * z, star(34 * z), YELLOW, bord=3 * z, bcol=ORANGE,
                extra=pop(240) + wobble(b - a, 12, 1.0))


@asset("the_end", "frame", "card", "tada", ("शुभ रात्रि", "फिर मिलेंगे"), "Goodbye card")
def _end(B, a, b, x, y, R, text_="फिर मिलेंगे!"):
    z = B.z
    B.text(72, a, b, x, y, text_, 96 * z, YELLOW, outline=9 * z, ocol=PURPLE, extra=pop(320, 112) + pulse(b - a, 96, 104, .8),
           width=900 * z, lines=2)
    for k in range(6):
        ang = math.radians(k * 60)
        B.shape(71, a + .2, b, x + math.cos(ang) * 330 * z, y + math.sin(ang) * 110 * z, star(28 * z),
                PARTY[k], extra=pop(240) + wobble(b - a, 14, .9))


for _id, _label in (("iris_wipe", "Circle wipe between places"), ("star_wipe", "Star-shaped wipe"),
                    ("cloud_puff", "Cloud puff transition")):
    CATALOG[_id] = Asset(_id, "frame", "transition", "whoosh", (), None, _label)


TRANSITIONS = ("iris_wipe", "star_wipe", "cloud_puff")
MOOD_ASSET = {"surprised": "surprise_marks", "funny": "laugh_lines", "sleepy": "zzz_sleep", "excited": "happy_burst",
              "sad": "sweat_drop", "curious": "question_bounce", "proud": "sparkle", "happy": "hearts"}


_LETTER = r"\w\u0900-\u097F"


def _hit(word: str, line: str) -> bool:
    """The trigger starts a word in the line (so "सो" does not fire inside "सोचो"). Words of 2 letters or fewer
    must also end there; longer ones may carry a Hindi ending ("चमक" fires on "चमकीले")."""
    w = re.escape(word)
    tail = rf"(?![{_LETTER}])" if len(word) <= 2 else ""
    return re.search(rf"(?<![{_LETTER}]){w}{tail}", line) is not None


def triggered(line: str) -> list[str]:
    """Assets whose Hindi trigger words appear in a spoken line, most specific first."""
    hits = []
    for a in CATALOG.values():
        for w in a.triggers:
            if w and _hit(w, line) and a.id not in hits:
                hits.append(a.id)
                break
    return hits


def count() -> dict:
    out: dict[str, int] = {}
    for a in CATALOG.values():
        out[a.kind] = out.get(a.kind, 0) + 1
    return out


def ass_header(W: int, H: int, font: str) -> str:
    return ("[Script Info]\nScriptType: v4.00+\nWrapStyle: 2\nScaledBorderAndShadow: yes\n"
            f"PlayResX: {W}\nPlayResY: {H}\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
            "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
            "MarginR, MarginV, Encoding\n"
            f"Style: K,{font},60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")


def draw(board: Board, asset_id: str, a: float, b: float, x: float, y: float, seed: int = 0, **kw) -> bool:
    a_ = CATALOG.get(asset_id)
    if not a_ or not a_.draw:
        return False
    a_.draw(board, a, b, x, y, random.Random(f"{asset_id}{seed}"), **kw)
    return True
