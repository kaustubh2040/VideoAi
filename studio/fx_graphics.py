"""v4.1 Animated explainer graphics drawn as ASS vectors (crisp, no extra video encode):

  map       a coastline map of the region (no modern borders), the camera eases in, a pin drops on
            the place, two rings pulse, the name appears; regions glow instead of a pin
  route     the same map with an animated dotted route and a travelling marker from A to B
  clock     an antique clock whose hands sweep to the time said in the narration ("रात नौ बजे")
  timelapse the clock hands spin for a duration ("बारह घंटे"), with ticking
  timeline  a horizontal time line; a marker slides and lands on the year said in the narration
  skydial   v5.2: for old eras (no wall clocks yet): the sun or the moon travels along the sky arc to
            the time of day said ("भोर", "दोपहर", "आधी रात", "रात नौ बजे")
  battle    v5.2: on a map of a battle, two army arrows sweep in and crossed swords land on the place
  ink       v5.2: an old-ink look for the small map in old eras (sepia sea, inked coast)

Every label is copied from the narration (the effects director checks this). Only the map's
coastline/river data (Natural Earth, public domain) and the place coordinates are added.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

from .config import ROOT
from .explainer import Canvas, GOLD, INK, WHITE, _safe, circle, rrect, text_width

MAP_FILE = ROOT / "assets" / "maps" / "asia_land.json"
SEA = "&H00302314&"       # deep blue-black
LAND = "&H006A93B8&"      # parchment / sand (BGR)
LAND_EDGE = "&H00A9CBE4&"
RIVER = "&H00D8A86A&"
RED = "&H003030E0&"


@lru_cache(maxsize=1)
def map_data() -> dict:
    try:
        return json.loads(MAP_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"land": [], "rivers": {}}


class Projection:
    """Equirectangular projection of a lon/lat box into a square card."""

    def __init__(self, places: list[dict], x0: float, y0: float, size: float, min_span: float = 18.0):
        lats = [p["lat"] for p in places]
        lons = [p["lon"] for p in places]
        self.lat_c = (max(lats) + min(lats)) / 2
        self.k_lon = math.cos(math.radians(self.lat_c))
        span_lat = max(lats) - min(lats)
        span_lon = (max(lons) - min(lons)) * self.k_lon
        span = max(min_span, span_lat * 1.45, span_lon * 1.45)
        self.lon_c = (max(lons) + min(lons)) / 2
        self.scale = size / span
        self.cx, self.cy = x0 + size / 2, y0 + size / 2

    def xy(self, lon: float, lat: float) -> tuple[float, float]:
        return (self.cx + (lon - self.lon_c) * self.k_lon * self.scale,
                self.cy - (lat - self.lat_c) * self.scale)


def _path(points: list[tuple[float, float]], closed: bool = True) -> str:
    pts = [(round(x), round(y)) for x, y in points]
    clean = [pts[0]] + [p for i, p in enumerate(pts[1:], 1) if p != pts[i - 1]]
    if len(clean) < 2:
        return ""
    body = f"m {clean[0][0]} {clean[0][1]} l " + " ".join(f"{x} {y}" for x, y in clean[1:])
    if not closed:  # zero-area there-and-back path: drawn by its border as a line
        body += " " + " ".join(f"{x} {y}" for x, y in reversed(clean[:-1]))
    return body


INK_LOOK = {"sea": "&H00406A8A&", "land": "&H0090C4DC&", "edge": "&H00203040&", "river": "&H00806040&"}


def _card(cv: Canvas, a: float, b: float, x: int, y: int, w: int, h: int, sea: str = SEA):
    z = cv.z
    # v4.2: see-through glass, so the picture stays visible behind the map
    cv.ev(18, a, b, "XPanel", rf"\an7\pos({x},{y})\p1\bord{max(1, round(2 * z))}\3c{GOLD}\3a&H50&\1c{sea}\1a&H88&"
          rf"\shad0\blur1\fscx92\fscy92\t(0,240,\fscx100\fscy100)\fad(200,260)", rrect(w, h, 22 * z) + r"{\p0}")


MAP_SIZE = 0.40    # v4.2: a small inset map (share of the screen width)
CLOCK_R = 150     # clock radius in px at 1920 high (v4.3: was 112, too small on a phone)


def map_size(W: int) -> int:
    return round(W * MAP_SIZE)


def place_label(p: dict) -> str:
    """v5.1: the place as spoken, with the spoken year when the map took that scene ("पुणे • 1663")."""
    name = str(p.get("name", "")).strip()
    year = str(p.get("year", "")).strip()
    return f"{name} • {year}" if name and year else name


def map_events(cv: Canvas, a: float, b: float, places: list[dict], *, route: bool = False,
               caption: str = "", pos: tuple[int, int] | None = None, size: int | None = None,
               battle: bool = False, style: str = "") -> None:
    """places: [{'name','lat','lon','kind'}] (1 = pin, 2 with route=True = journey).
    pos = top-left of the square card (chosen by layout.best_spot), size = its side in px."""
    W, H, z = cv.W, cv.H, cv.z
    size = int(size or map_size(W))
    x0, y0 = pos if pos else (round((W - size) / 2), round(H * 0.145))
    z = z * 0.72 * max(0.75, min(1.25, size / max(1, map_size(W))))  # pins and labels sized to the card
    ink = style == "ink"
    land_c, edge_c, river_c = ((INK_LOOK["land"], INK_LOOK["edge"], INK_LOOK["river"]) if ink
                               else (LAND, LAND_EDGE, RIVER))
    _card(cv, a, b, x0, y0, size, size, sea=INK_LOOK["sea"] if ink else SEA)
    pad = round(8 * z)
    clip = rf"\clip({x0 + pad},{y0 + pad},{x0 + size - pad},{y0 + size - pad})"
    # zoomed out far enough to recognise the coastline of the subcontinent around the pin
    proj = Projection(places, x0, y0, size, min_span=24.0 if not route else 16.0)
    data = map_data()
    # land: one drawing per coastline ring, slowly "breathing in" (a gentle camera push)
    land_tags = rf"\an7\pos(0,0){clip}\p1\bord{max(1, round(1.4 * z))}\3c{edge_c}\3a&H30&\1c{land_c}\1a&H58&\shad0\fad(260,260)"
    for ring in data.get("land", []):
        pts = [proj.xy(lon, lat) for lon, lat in ring]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        if max(xs) < x0 or min(xs) > x0 + size or max(ys) < y0 or min(ys) > y0 + size:
            continue
        d = _path(pts)
        if d:
            cv.ev(19, a + .08, b, "XPanel", land_tags, d + r"{\p0}")
    for name, lines in (data.get("rivers") or {}).items():
        for line in lines:
            pts = [proj.xy(lon, lat) for lon, lat in line]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            if max(xs) < x0 or min(xs) > x0 + size or max(ys) < y0 or min(ys) > y0 + size:
                continue
            d = _path(pts, closed=False)
            if d:
                cv.ev(19, a + .2, b, "XPanel", rf"\an7\pos(0,0){clip}\p1\1a&HFF&\bord{max(1, round(1.4 * z))}"
                      rf"\3c{river_c}\3a&H40&\shad0\fad(300,260)", d + r"{\p0}")
    pins = [proj.xy(p["lon"], p["lat"]) for p in places]
    if route and len(places) >= 2:
        (ax, ay), (bx, by) = pins[0], pins[1]
        # gentle arc: control point lifted perpendicular to the chord
        mx, my = (ax + bx) / 2, (ay + by) / 2
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy) or 1
        lift = min(0.22 * L, 160 * z)
        cx_, cy_ = mx - dy / L * lift, my + dx / L * lift
        if cy_ > my:  # always arc upwards on screen
            cx_, cy_ = mx + dy / L * lift, my - dx / L * lift
        steps = 22
        pts = [((1 - t) ** 2 * ax + 2 * (1 - t) * t * cx_ + t * t * bx,
                (1 - t) ** 2 * ay + 2 * (1 - t) * t * cy_ + t * t * by) for t in (k / steps for k in range(steps + 1))]
        start, travel = a + .55, min(1.6, max(0.9, (b - a) * 0.45))
        for k in range(steps):
            if k % 2:  # dashed
                continue
            t0 = start + travel * k / steps
            seg = _path([pts[k], pts[k + 1]], closed=False)
            cv.ev(22, t0, b, "XPanel", rf"\an7\pos(0,0){clip}\p1\1a&HFF&\bord{max(2, round(3.2 * z))}\3c{GOLD}\shad0"
                  r"\fad(80,260)", seg + r"{\p0}")
        # travelling marker
        for k in range(steps):
            t0 = start + travel * k / steps
            t1 = start + travel * (k + 1) / steps
            cv.ev(24, t0, t1 if k < steps - 1 else b, "XPanel",
                  rf"\an7\move({round(pts[k][0])},{round(pts[k][1])},{round(pts[k + 1][0])},{round(pts[k + 1][1])})"
                  rf"\p1\bord{max(2, round(3 * z))}\3c{INK}\1c{WHITE}\shad0" + (r"\fad(0,260)" if k == steps - 1 else ""),
                  circle(13 * z) + r"{\p0}")
    for k, ((px, py), p) in enumerate(zip(pins, places)):
        t_pin = a + .35 + (0 if k == 0 else (.55 + min(1.6, max(0.9, (b - a) * 0.45)) if route else .25 * k))
        if battle and k == 0 and not route:  # v5.2: two armies converge, swords land instead of a pin
            battle_marks(cv, t_pin, b, px, py, z)
        elif p.get("kind") == "region":
            for r, alpha, delay in ((95, "&H90&", 0), (60, "&H70&", .1)):
                cv.ev(20, t_pin + delay, b, "XPanel", rf"\an7\pos({round(px)},{round(py)}){clip}\p1\bord0\shad0"
                      rf"\1c{GOLD}\1a{alpha}\blur{round(18 * z)}\fscx40\fscy40\t(0,450,\fscx100\fscy100)\fad(150,260)",
                      circle(r * z) + r"{\p0}")
        else:
            pin = (f"m 0 0 b {round(-26 * z)} {round(-30 * z)} {round(-24 * z)} {round(-70 * z)} 0 {round(-70 * z)} "
                   f"b {round(24 * z)} {round(-70 * z)} {round(26 * z)} {round(-30 * z)} 0 0")
            cv.ev(25, t_pin, b, "XPanel",
                  rf"\an7\move({round(px)},{round(py - 140 * z)},{round(px)},{round(py)},0,280)\p1"
                  rf"\bord{max(2, round(2.5 * z))}\3c{INK}\1c{RED}\shad{max(1, round(2 * z))}\fad(60,260)", pin + r"{\p0}")
            cv.ev(26, t_pin + .28, b, "XPanel", rf"\an7\pos({round(px)},{round(py - 46 * z)})\p1\bord0\shad0\1c{WHITE}"
                  r"\fad(60,260)", circle(9 * z) + r"{\p0}")
            for r_, d0 in ((1, 0.30), (2, 0.80)):  # two pulse rings
                cv.ev(23, t_pin + d0, min(b, t_pin + d0 + .9), "XPanel",
                      rf"\an7\pos({round(px)},{round(py)})\p1\1a&HFF&\bord{max(2, round(3 * z))}\3c{GOLD}\shad0"
                      rf"\fscx20\fscy20\t(0,800,\fscx100\fscy100\3a&HFF&)", circle(70 * z) + r"{\p0}")
        # label: the place name exactly as spoken
        label = _safe(place_label(p), 30)
        if label:
            fs = round(max(48 * cv.z, 62 * z))  # readable on a phone even on the small card
            tw = text_width(label, fs) + 36 * cv.z
            lx = max(x0 + 10 * cv.z, min(x0 + size - 10 * cv.z - tw, px - tw / 2))
            ly = py + 18 * z if py < y0 + size * 0.72 else py - 70 * z - fs * 1.35
            if battle and k == 0 and not route:  # v5.2: keep the name clear of the swords and arrows
                ly = py + 112 * z if py < y0 + size * 0.6 else py - 118 * z - fs * 1.35
            cv.panel(t_pin + .3, b, round(lx), round(ly), round(tw), round(fs * 1.35), alpha="&H30&", accent=False, slide=0)
            cv.text(t_pin + .3, b, lx + 18 * cv.z, ly + fs * 0.08, label, "XSmall", extra=rf"\fs{fs}")
    if caption:
        cap = _safe(caption, 40)
        tw = text_width(cap, 56 * z) + 60 * z
        cv.panel(a + .45, b, round((W - tw) / 2), round(y0 + size + 18 * z), round(tw), round(84 * z), alpha="&H40&")
        cv.text(a + .5, b, (W - tw) / 2 + 30 * z, y0 + size + 24 * z, cap, "XSmall", extra=rf"\fs{round(56 * z)}")


def clock_events(cv: Canvas, a: float, b: float, *, hour: float | None = None, minute: float = 0.0,
                 spin_hours: float | None = None, label: str = "", centre: tuple[int, int] | None = None,
                 radius: int | None = None) -> list[float]:
    """Antique clock. Either sweeps to hour:minute, or spins through spin_hours. Returns tick times.
    centre = clock centre in px (layout.best_spot), radius in px."""
    W, H, z = cv.W, cv.H, cv.z
    R = int(radius or round(CLOCK_R * z))
    cx, cy = centre if centre else (round(W / 2), round(H * 0.25))
    z = z * R / max(1, round(170 * cv.z))  # marks and hands sized to the clock
    ticks: list[float] = []
    # face
    cv.ev(19, a, b, "XPanel", rf"\an7\pos({cx},{cy})\p1\bord{max(3, round(7 * z))}\3c{GOLD}\1c{INK}\1a&H58&"
          rf"\shad{max(1, round(3 * z))}\fscx60\fscy60\t(0,260,\fscx100\fscy100)\fad(150,260)", circle(R) + r"{\p0}")
    cv.ev(20, a + .05, b, "XPanel", rf"\an7\pos({cx},{cy})\p1\1a&HFF&\bord{max(1, round(2 * z))}\3c{GOLD}\3a&H60&\shad0"
          rf"\fscx60\fscy60\t(0,260,\fscx100\fscy100)\fad(150,260)", circle(R * 0.86) + r"{\p0}")
    for k in range(12):  # hour marks
        ang = math.radians(k * 30)
        r0, r1 = R * (0.70 if k % 3 == 0 else 0.76), R * 0.84
        w = (7 if k % 3 == 0 else 4) * z
        x1, y1 = cx + r0 * math.sin(ang), cy - r0 * math.cos(ang)
        x2, y2 = cx + r1 * math.sin(ang), cy - r1 * math.cos(ang)
        nx, ny = -math.cos(ang) * w / 2, -math.sin(ang) * w / 2
        quad = [(x1 + nx, y1 + ny), (x2 + nx, y2 + ny), (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)]
        cv.ev(21, a + .15, b, "XPanel", r"\an7\pos(0,0)\p1\bord0\shad0" + rf"\1c{GOLD}\fad(200,260)",
              _path(quad) + r"{\p0}")
    start_m = 0.0
    if spin_hours is not None:
        total_m = max(60.0, min(12 * 60.0, float(spin_hours) * 60.0))
        end_m = start_m + total_m
        sweep = max(1.0, min(b - a - .9, 2.4))
    else:
        h = float(hour or 12) % 12
        end_m = h * 60 + float(minute)
        start_m = end_m - 180.0  # start three hours earlier, sweep forward
        sweep = max(0.8, min(b - a - 1.0, 1.4))
    t0 = a + .35
    ms = round(sweep * 1000)

    def hand(length, width, minutes_per_turn, colour, layer):
        a0 = -(start_m / minutes_per_turn) * 360.0
        a1 = -(end_m / minutes_per_turn) * 360.0
        w = width * z
        shape = (f"m {round(-w / 2)} {round(R * 0.12)} l {round(w / 2)} {round(R * 0.12)} "
                 f"l {round(w / 3)} {round(-length)} l 0 {round(-length - 10 * z)} l {round(-w / 3)} {round(-length)}")
        cv.ev(layer, t0, b, "XPanel", rf"\an7\pos({cx},{cy})\org({cx},{cy})\frz{a0:.1f}\p1\bord0"
              rf"\shad{max(1, round(2 * z))}\1c{colour}\t(0,{ms},0.6,\frz{a1:.1f})\fad(120,260)", shape + r"{\p0}")

    hand(R * 0.50, 16, 720.0, WHITE, 23)   # hour hand
    hand(R * 0.74, 9, 60.0, GOLD, 24)      # minute hand
    cv.ev(25, t0, b, "XPanel", rf"\an7\pos({cx},{cy})\p1\bord0\shad0\1c{GOLD}\fad(120,260)", circle(14 * z) + r"{\p0}")
    step = 0.12 if spin_hours is not None else 0.2
    t = t0
    while t < t0 + sweep:
        ticks.append(round(t, 3))
        t += step
    if label:
        lab = _safe(label, 30)
        fs = round(max(64 * cv.z, R * 0.54))  # v4.3: label grows with the clock
        tw = text_width(lab, fs) + 60 * cv.z
        lx = max(30 * cv.z, min(W - 30 * cv.z - tw, cx - tw / 2))
        cv.panel(a + .3, b, round(lx), round(cy + R + 18 * cv.z), round(tw), round(fs * 1.4), alpha="&H40&",
                 accent=False, slide=0)
        cv.text(a + .38, b, lx + tw / 2, cy + R + 18 * cv.z + fs * 0.7, lab, "XText", an=5, extra=rf"\fs{fs}")
    return ticks


def clock_box(cv: Canvas, label: str = "") -> tuple[int, int]:
    """Width and height of the clock with its label, for layout."""
    R = round(CLOCK_R * cv.z)
    fs = max(64 * cv.z, R * 0.54)
    w = max(2 * R, (text_width(_safe(label, 30), fs) + 60 * cv.z) if label else 0)
    return round(w + 20 * cv.z), round(2 * R + (fs * 1.4 + 30 * cv.z if label else 0) + 20 * cv.z)


TIMELINE_ABOVE, TIMELINE_BELOW = 190, 64   # px (at 1920 high) above and below the line


def timeline_events(cv: Canvas, a: float, b: float, year: int, label: str = "", *,
                    other_years: list[int] | None = None, line_y: int | None = None) -> float:
    """A marker slides along a time line and lands on `year`. Returns the landing time."""
    W, H, z = cv.W, cv.H, cv.z
    years = sorted({int(year), *[int(y) for y in (other_years or []) if 300 <= int(y) <= 2100]})
    lo = (min(years) // 100) * 100 - 100
    hi = ((max(years) + 99) // 100) * 100 + 100
    if hi - lo < 300:
        hi = lo + 300
    x0, x1 = round(90 * z), round(W - 90 * z)
    y = int(line_y or round(H * 0.26))
    span = hi - lo

    def X(yr):
        return x0 + (x1 - x0) * (yr - lo) / span

    # base line, drawn left to right
    cv.ev(20, a, b, "XPanel", rf"\an7\pos({x0},{y})\p1\bord0\shad{max(1, round(2 * z))}\1c{GOLD}"
          rf"\clip({x0},{y - 20},{x0},{y + 20})\t(0,420,\clip({x0},{y - 20},{x1},{y + 20}))\fad(0,260)",
          rrect(x1 - x0, 8 * z, 4 * z) + r"{\p0}")
    for k, yr in enumerate(range(lo, hi + 1, 100)):  # century ticks (unlabelled: no new facts)
        tx = round(X(yr))
        cv.ev(21, a + .15 + .03 * k, b, "XPanel", rf"\an7\pos({tx - round(2 * z)},{y - round(16 * z)})\p1\bord0\shad0"
              rf"\1c{WHITE}\1a&H60&\fad(120,260)", rrect(4 * z, 40 * z, 2 * z) + r"{\p0}")
    land = a + .55 + 0.9
    target = round(X(year))
    start_x = x0
    if len(years) == 2:  # v5.0 H11: two spoken years: the bar fills from one to the other
        other = years[0] if years[1] == year else years[1]
        sx, l_, r_ = round(X(other)), round(min(X(other), target)), round(max(X(other), target))
        start_x = sx
        grow = (rf"\clip({l_},{y - 30},{l_},{y + 30})\t(550,1450,\clip({l_},{y - 30},{r_},{y + 30}))" if sx <= target
                else rf"\clip({r_},{y - 30},{r_},{y + 30})\t(550,1450,\clip({l_},{y - 30},{r_},{y + 30}))")
        cv.ev(22, a, b, "XPanel", rf"\an7\pos({l_},{y - round(6 * z)})\p1\bord0\shad0\1c&H2E5BFF&{grow}\fad(0,260)",
              rrect(max(4, r_ - l_), 20 * z, 10 * z) + r"{\p0}")
        sl = _safe(str(other), 8)
        sw = text_width(sl, 54 * z)
        cv.text(a + .5, b, max(30 * z, min(W - 30 * z - sw, sx - sw / 2)), y + 34 * z, sl, "XSmall",
                extra=rf"\fs{round(54 * z)}")
    cv.ev(24, a + .55, b, "XPanel",
          rf"\an7\move({start_x},{y - round(6 * z)},{target},{y - round(6 * z)},0,900)\p1\bord{max(2, round(3 * z))}"
          rf"\3c{INK}\1c{GOLD}\shad{max(1, round(2 * z))}\fad(100,260)",
          f"m 0 0 l {round(-24 * z)} {round(-40 * z)} l {round(24 * z)} {round(-40 * z)}" + r"{\p0}")
    cv.ev(23, land, b, "XPanel", rf"\an7\pos({target},{y + round(4 * z)})\p1\1a&HFF&\bord{max(2, round(3 * z))}\3c{GOLD}"
          rf"\shad0\fscx20\fscy20\t(0,700,\fscx100\fscy100\3a&HFF&)", circle(60 * z) + r"{\p0}")
    for oy in years:  # other years from the same narration: faint dots
        if oy != year:
            cv.ev(22, a + .5, b, "XPanel", rf"\an7\pos({round(X(oy))},{y + round(4 * z)})\p1\bord0\shad0\1c{WHITE}"
                  r"\1a&H50&\fad(150,260)", circle(9 * z) + r"{\p0}")
    txt = _safe(label or str(year), 30)
    tw = text_width(txt, 100 * z) + 80 * z
    lx = max(40 * z, min(W - 40 * z - tw, target - tw / 2))
    cv.panel(land - .05, b, round(lx), round(y - 190 * z), round(tw), round(130 * z), alpha="&H38&", accent=False, slide=0)
    cv.text(land, b, lx + 40 * z, y - 180 * z, txt, "XBig",
            extra=rf"\fs{round(100 * z)}\fscx80\fscy80\t(0,200,\fscx100\fscy100)")
    return land


# ------------------------------------------------------------------ v5.2 battle marks
def _sword(L: float, w: float) -> str:
    """A straight sword pointing up from the origin (hilt at the origin)."""
    return (f"m {round(-w / 2)} 0 l {round(-w / 2)} {round(-L * 0.86)} l 0 {round(-L)} l {round(w / 2)} {round(-L * 0.86)} "
            f"l {round(w / 2)} 0 l {round(w * 2.2)} 0 l {round(w * 2.2)} {round(w * 0.9)} l {round(w / 2)} {round(w * 0.9)} "
            f"l {round(w / 2)} {round(w * 3.2)} l {round(-w / 2)} {round(w * 3.2)} l {round(-w / 2)} {round(w * 0.9)} "
            f"l {round(-w * 2.2)} {round(w * 0.9)} l {round(-w * 2.2)} 0")


def battle_marks(cv: Canvas, t0: float, b: float, px: float, py: float, z: float) -> float:
    """Two army arrows (red and blue) sweep in from both sides and meet at (px, py); crossed swords
    slam down there with a ring. Returns the time the swords land (for the clash sound)."""
    t_land = t0 + 0.75
    for side, colour in ((-1, RED), (1, "&H00D08040&")):
        sx, sy = px + side * 190 * z, py + 120 * z
        steps = 8
        pts = [(sx + (px - side * 34 * z - sx) * k / steps,
                sy + (py + 10 * z - sy) * k / steps - math.sin(math.pi * k / steps) * 60 * z) for k in range(steps + 1)]
        for k in range(steps):
            seg = _path([pts[k], pts[k + 1]], closed=False)
            cv.ev(22, t0 + 0.06 * k, b, "XPanel", rf"\an7\pos(0,0)\p1\1a&HFF&\bord{max(3, round(7 * z))}\3c{colour}"
                  rf"\3a&H20&\shad0\fad(60,260)", seg + r"{\p0}")
        (hx, hy), (qx, qy) = pts[-1], pts[-2]
        ang = math.atan2(hy - qy, hx - qx)
        head = [(hx + 26 * z * math.cos(ang), hy + 26 * z * math.sin(ang)),
                (hx + 22 * z * math.cos(ang + 2.4), hy + 22 * z * math.sin(ang + 2.4)),
                (hx + 22 * z * math.cos(ang - 2.4), hy + 22 * z * math.sin(ang - 2.4))]
        cv.ev(23, t0 + 0.48, b, "XPanel", rf"\an7\pos(0,0)\p1\bord0\shad0\1c{colour}\fad(60,260)", _path(head) + r"{\p0}")
    L, w = 92 * z, 9 * z
    for ang in (-40, 40):
        cv.ev(25, t_land, b, "XPanel", rf"\an7\pos({round(px)},{round(py + 30 * z)})\org({round(px)},{round(py + 30 * z)})"
              rf"\frz{ang}\p1\bord{max(1, round(2 * z))}\3c{INK}\1c&H00E8E8F0&\shad{max(1, round(2 * z))}"
              rf"\fscx170\fscy170\t(0,160,\fscx100\fscy100)\fad(0,260)", _sword(L, w) + r"{\p0}")
    cv.ev(24, t_land + 0.12, min(b, t_land + 1.0), "XPanel",
          rf"\an7\pos({round(px)},{round(py - 10 * z)})\p1\1a&HFF&\bord{max(2, round(4 * z))}\3c{GOLD}\shad0"
          rf"\fscx30\fscy30\t(0,800,\fscx120\fscy120\3a&HFF&)", circle(80 * z) + r"{\p0}")
    return t_land


# ------------------------------------------------------------------ v5.2 sky dial
SKY_R = 170   # arc radius in px at 1920 high


def skydial_box(cv: Canvas, label: str = "") -> tuple[int, int]:
    """Width and height of the sky dial with its label, for layout."""
    R = round(SKY_R * cv.z)
    fs = max(64 * cv.z, R * 0.42)
    w = max(2 * R + 80 * cv.z, (text_width(_safe(label, 30), fs) + 60 * cv.z) if label else 0)
    return round(w + 20 * cv.z), round(R + 70 * cv.z + (fs * 1.4 + 24 * cv.z if label else 0) + 20 * cv.z)


def _sky_pos(hour: float) -> tuple[float, bool]:
    """Angle along the arc (0 = left horizon, 180 = right horizon) and whether it is night."""
    h = float(hour) % 24
    if 6 <= h <= 18:
        return (h - 6) / 12 * 180, False
    return ((h - 18) % 24) / 12 * 180, True


def skydial_events(cv: Canvas, a: float, b: float, *, hour: float, label: str = "", start_hour: float | None = None,
                   centre: tuple[int, int] | None = None, radius: int | None = None) -> float:
    """The sun (day) or the moon (night) rises along the sky arc and settles at `hour`.
    centre = middle of the horizon line in px. Returns the time it settles."""
    W, H = cv.W, cv.H
    R = int(radius or round(SKY_R * cv.z))
    z = cv.z * R / max(1, round(SKY_R * cv.z))
    w_box, h_box = 2 * R + round(80 * z), R + round(70 * z)
    cx, cy = centre if centre else (round(W / 2), round(H * 0.3))
    x0, y0 = cx - w_box // 2, cy - R - round(40 * z)
    end_ang, night = _sky_pos(hour)
    if start_hour is not None:
        st_ang, st_night = _sky_pos(start_hour)
        if st_night != night:
            st_ang = 0.0
    else:
        st_ang = max(0.0, end_ang - 70.0)
    sky = "&H00402010&" if night else "&H0080A0C8&"
    cv.ev(18, a, b, "XPanel", rf"\an7\pos({x0},{y0})\p1\bord{max(1, round(2 * z))}\3c{GOLD}\3a&H50&\1c{sky}\1a&H78&"
          rf"\shad0\blur1\fscx92\fscy92\t(0,240,\fscx100\fscy100)\fad(200,260)", rrect(w_box, h_box, 22 * z) + r"{\p0}")
    clip = rf"\clip({x0},{y0},{x0 + w_box},{cy})"
    # dotted arc
    for k in range(0, 19):
        ang = math.radians(180 - k * 10)
        dx, dy = cx + R * 0.9 * math.cos(ang), cy - R * 0.9 * math.sin(ang)
        cv.ev(19, a + .1 + .015 * k, b, "XPanel", rf"\an7\pos({round(dx)},{round(dy)})\p1\bord0\shad0\1c{WHITE}"
              rf"\1a&H70&\fad(120,260)", circle(3.2 * z) + r"{\p0}")
    # horizon with low hills
    hills = (f"m {x0 + round(6 * z)} {cy} l {x0 + round(6 * z)} {cy - round(18 * z)} "
             f"b {cx - round(R * 0.7)} {cy - round(46 * z)} {cx - round(R * 0.3)} {cy - round(6 * z)} {cx} {cy - round(22 * z)} "
             f"b {cx + round(R * 0.3)} {cy - round(40 * z)} {cx + round(R * 0.7)} {cy - round(4 * z)} "
             f"{x0 + w_box - round(6 * z)} {cy - round(20 * z)} l {x0 + w_box - round(6 * z)} {cy}")
    cv.ev(21, a + .05, b, "XPanel", rf"\an7\pos(0,0)\p1\bord0\shad0\1c&H00203828&\1a&H10&\fad(150,260)",
          hills + r"{\p0}")
    cv.ev(21, a + .05, b, "XPanel", rf"\an7\pos({x0 + round(6 * z)},{cy})\p1\bord0\shad0\1c{GOLD}\fad(150,260)",
          rrect(w_box - round(12 * z), 4 * z, 2 * z) + r"{\p0}")
    if night:  # a few stars twinkle
        for k, (sx, sy) in enumerate(((-0.62, 0.55), (-0.3, 0.82), (0.2, 0.9), (0.55, 0.62), (0.78, 0.35), (-0.8, 0.28))):
            cv.ev(19, a + .3 + .1 * k, b, "XPanel", rf"\an7\pos({round(cx + sx * R)},{round(cy - sy * R)})\p1\bord0\shad0"
                  rf"\1c{WHITE}\fad(200,260)" + "".join(rf"\t({j * 500 + k * 90},{j * 500 + k * 90 + 250},\1a&H90&)"
                                                       rf"\t({j * 500 + k * 90 + 250},{j * 500 + k * 90 + 500},\1a&H00&)"
                                                       for j in range(6)), circle(3.5 * z) + r"{\p0}")
    # the body travels along the arc
    steps = 12
    t0 = a + .4
    travel = max(0.8, min(1.5, (b - a) * 0.4))
    body_r = 30 * z
    if night:
        body = (f"m 0 {round(-body_r)} b {round(-body_r * 1.35)} {round(-body_r)} {round(-body_r * 1.35)} {round(body_r)} "
                f"0 {round(body_r)} b {round(-body_r * 0.6)} {round(body_r * 0.55)} {round(-body_r * 0.6)} {round(-body_r * 0.55)} "
                f"0 {round(-body_r)}")
        colour, glow = "&H00D8F0FF&", "&H00C0D8E8&"
    else:
        body = circle(body_r)
        colour, glow = "&H0040D0FF&", GOLD
    pts = []
    for k in range(steps + 1):
        ang = math.radians(180 - (st_ang + (end_ang - st_ang) * (k / steps)))
        pts.append((cx + R * 0.9 * math.cos(ang), cy - R * 0.9 * math.sin(ang)))
    for k in range(steps):
        a_k = t0 + travel * k / steps
        b_k = t0 + travel * (k + 1) / steps if k < steps - 1 else b
        mv = rf"\move({round(pts[k][0])},{round(pts[k][1])},{round(pts[k + 1][0])},{round(pts[k + 1][1])},0,{round(travel / steps * 1000)})"
        fade = r"\fad(150,0)" if k == 0 else (r"\fad(0,260)" if k == steps - 1 else "")
        cv.ev(20, a_k, b_k, "XPanel", rf"\an7{mv}{clip}\p1\bord0\shad0\1c{glow}\1a&HA8&\blur{round(12 * z)}{fade}",
              circle(body_r * 2.0) + r"{\p0}")
        cv.ev(22, a_k, b_k, "XPanel", rf"\an7{mv}{clip}\p1\bord0\shad0\1c{colour}{fade}", body + r"{\p0}")
    land = t0 + travel
    if label:
        lab = _safe(label, 30)
        fs = round(max(64 * cv.z, R * 0.42))
        tw = text_width(lab, fs) + 60 * cv.z
        lx = max(30 * cv.z, min(W - 30 * cv.z - tw, cx - tw / 2))
        ly = y0 + h_box + 14 * cv.z
        cv.panel(a + .3, b, round(lx), round(ly), round(tw), round(fs * 1.4), alpha="&H40&", accent=False, slide=0)
        cv.text(a + .38, b, lx + tw / 2, ly + fs * 0.7, lab, "XText", an=5, extra=rf"\fs{fs}")
    return land
