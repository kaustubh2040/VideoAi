"""v5.0 Full-screen map stage (History).

Successful history Shorts cut to a full-screen map whenever a place or a journey is named: the
camera starts on the whole subcontinent, glides in to the place, a pin lands with a glow, and for a
journey a dashed line draws itself from A to B with a glowing marker. This replaces the small
v4.2 inset card for those moments (the inset is still used if this stage cannot be rendered).

The background is a real shaded-relief map (Natural Earth, public domain) graded to the channel
look. The clip is opaque, so it is a normal overlay in render.assemble. Place names are NOT
drawn here: they are drawn by ASS in effects.graphic_events, in Devanagari, copied from the
narration, at the pin positions this module returns (the camera holds still before they appear).
"""
from __future__ import annotations

import math
import subprocess
from functools import lru_cache
from pathlib import Path

from .config import ROOT

RELIEF = ROOT / "assets" / "maps" / "south_asia_relief.jpg"
LON0, LAT1, PPD = 55.0, 42.0, 60.0     # the relief image: lon 55..105, lat -2..42, 60 px per degree
INDIA = (78.5, 22.0)                    # centre of the opening wide shot
WIDE_LAT = 30.0                         # the opening shot shows about 30 degrees of latitude
CLOSE_LAT = 9.0                         # the closing shot (one place)


def available() -> bool:
    return RELIEF.is_file()


def to_px(lon: float, lat: float) -> tuple[float, float]:
    return (lon - LON0) * PPD, (LAT1 - lat) * PPD


@lru_cache(maxsize=2)
def graded(look: str = "atlas"):
    """The relief image graded once per run: 'atlas' (deep blue sea, warm land) or 'parchment'."""
    import cv2
    import numpy as np
    im = cv2.imread(str(RELIEF), cv2.IMREAD_COLOR)
    if im is None:
        raise RuntimeError("map relief image missing")
    f = im.astype(np.float32) / 255.0
    b, g, r = f[..., 0], f[..., 1], f[..., 2]
    water = np.clip((b - r - 0.10) / 0.12, 0, 1)
    water = cv2.GaussianBlur(water, (0, 0), 1.2)[..., None]
    lum = (0.30 * r + 0.55 * g + 0.15 * b)[..., None]
    if look == "parchment":
        land = np.concatenate([lum * 0.62 + 0.08, lum * 0.80 + 0.07, lum * 0.92 + 0.10], axis=2)  # BGR sepia
        sea = np.concatenate([lum * 0.20 + 0.10, lum * 0.28 + 0.14, lum * 0.34 + 0.18], axis=2)
    else:
        warm = np.stack([b * 0.78, g * 0.92, np.clip(r * 1.02 + 0.03, 0, 1)], axis=2)
        land = warm * 0.55 + lum * np.array([0.62, 0.80, 0.95], dtype=np.float32) * 0.45
        land = np.clip((land - 0.5) * 1.12 + 0.48, 0, 1)
        sea = np.concatenate([0.30 + lum * 0.22, 0.17 + lum * 0.14, 0.07 + lum * 0.08], axis=2)
    out = land * (1 - water) + sea * water
    # bring out the hills and coasts (the relief is soft once the camera is close)
    out = out + 0.7 * (out - cv2.GaussianBlur(out, (0, 0), 6))
    out = (out - 0.5) * 1.08 + 0.48
    return (np.clip(out, 0, 1) * 255).astype(np.uint8)


def _fit_view(points: list[tuple[float, float]], lat_span: float, aspect: float, H_img: int, W_img: int):
    """Camera box (centre x, centre y, view width, view height) in image pixels."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    vh = lat_span * PPD
    need_h = (max(ys) - min(ys)) * 1.9
    need_w = (max(xs) - min(xs)) * 1.9
    vh = max(vh, need_h, need_w / aspect)
    vh = min(vh, H_img * 0.98, W_img / aspect * 0.98)
    vw = vh * aspect
    cx = min(max((max(xs) + min(xs)) / 2, vw / 2), W_img - vw / 2)
    cy = min(max((max(ys) + min(ys)) / 2, vh / 2), H_img - vh / 2)
    return cx, cy, vw, vh


def _ease(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t) if t < 1 else 1.0


def plan_camera(places: list[dict], length: float, W: int, H: int) -> dict:
    """Where the camera starts and stops, when it stops, and where each pin lands on screen."""
    img = graded("atlas") if available() else None
    Hi, Wi = (img.shape[0], img.shape[1]) if img is not None else (2640, 3000)
    aspect = W / H
    pts = [to_px(p["lon"], p["lat"]) for p in places]
    wide = _fit_view(pts + [to_px(*INDIA)], WIDE_LAT, aspect, Hi, Wi)
    close = _fit_view(pts, CLOSE_LAT if len(pts) == 1 else 7.0, aspect, Hi, Wi)
    move_end = round(min(2.1, max(1.0, length * 0.5)), 2)
    s = W / close[2]
    screen = [((x - close[0]) * s + W / 2, (y - close[1]) * s + H / 2) for x, y in pts]
    return {"wide": wide, "close": close, "move_end": move_end, "screen": screen, "scale": s}


def _view_at(cam: dict, t: float):
    e = _ease(t / max(0.01, cam["move_end"]))
    w0, c0 = cam["wide"], cam["close"]
    # interpolate the zoom in log space so the push feels even, the centre linearly
    vw = math.exp(math.log(w0[2]) * (1 - e) + math.log(c0[2]) * e)
    vh = vw * (c0[3] / c0[2])
    return w0[0] + (c0[0] - w0[0]) * e, w0[1] + (c0[1] - w0[1]) * e, vw, vh


def _arc(a: tuple[float, float], b: tuple[float, float], steps: int = 60) -> list[tuple[float, float]]:
    (ax, ay), (bx, by) = a, b
    mx, my = (ax + bx) / 2, (ay + by) / 2
    dx, dy = bx - ax, by - ay
    L = math.hypot(dx, dy) or 1.0
    lift = 0.22 * L
    cx, cy = mx - dy / L * lift, my + dx / L * lift
    if cy > my:
        cx, cy = mx + dy / L * lift, my - dx / L * lift
    return [((1 - t) ** 2 * ax + 2 * (1 - t) * t * cx + t * t * bx,
             (1 - t) ** 2 * ay + 2 * (1 - t) * t * cy + t * t * by) for t in (k / steps for k in range(steps + 1))]


def pin_times(places: list[dict], length: float, route: bool, move_end: float) -> list[float]:
    """Seconds (from the clip start) when each pin lands."""
    if route and len(places) >= 2:
        travel = min(1.6, max(0.9, length * 0.35))
        start = max(0.35, move_end - 0.35)
        return [round(start, 2), round(min(length - 0.4, start + travel), 2)]
    return [round(max(0.35, move_end - 0.25) + 0.25 * k, 2) for k in range(len(places))]


def render(places: list[dict], length: float, out: Path, *, W: int, H: int, fps: int, route: bool = False,
           look: str = "atlas", crf: int = 18) -> dict:
    """Write the opaque map clip. Returns the camera plan with pin screen positions and land times."""
    import cv2
    import numpy as np
    from . import fx_graphics
    from .render import encoder
    img = graded(look)
    cam = plan_camera(places, length, W, H)
    times = pin_times(places, length, route, cam["move_end"])
    cam["pin_times"] = times
    out = Path(out)
    if out.is_file() and out.stat().st_size > 1000:
        return cam
    out.parent.mkdir(parents=True, exist_ok=True)
    data = fx_graphics.map_data()
    rings = [np.array([to_px(lon, lat) for lon, lat in ring], dtype=np.float32) for ring in data.get("land", [])]
    rivers = [np.array([to_px(lon, lat) for lon, lat in line], dtype=np.float32)
              for lines in (data.get("rivers") or {}).values() for line in lines]
    pts = [to_px(p["lon"], p["lat"]) for p in places]
    arc = _arc(pts[0], pts[1]) if route and len(pts) >= 2 else []
    z = H / 1920
    gold, white, red = (70, 200, 255), (255, 255, 255), (60, 60, 230)
    # vignette, made once
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    vig = 1.0 - 0.55 * np.clip(((xx / W - .5) ** 2 * 1.6 + (yy / H - .5) ** 2 * 1.1) * 2.2, 0, 1)
    vig = vig[..., None]
    n = max(2, int(round(length * fps)))
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", *encoder(False, crf), "-pix_fmt", "yuv420p", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for k in range(n):
            t = k / fps
            cx, cy, vw, vh = _view_at(cam, t)
            s = W / vw
            M = np.array([[s, 0, W / 2 - cx * s], [0, s, H / 2 - cy * s]], dtype=np.float32)
            frame = cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)

            def scr(p):
                return np.stack([p[:, 0] * s + M[0, 2], p[:, 1] * s + M[1, 2]], axis=1)

            over = frame.copy()
            for ring in rings:  # a soft glowing coastline
                q = scr(ring)
                if q[:, 0].max() < 0 or q[:, 0].min() > W or q[:, 1].max() < 0 or q[:, 1].min() > H:
                    continue
                cv2.polylines(over, [np.round(q * 4).astype(np.int32)], True, (150, 215, 240),
                              max(1, round(2.2 * z)), cv2.LINE_AA, shift=2)
            for line in rivers:
                q = scr(line)
                if q[:, 0].max() < 0 or q[:, 0].min() > W or q[:, 1].max() < 0 or q[:, 1].min() > H:
                    continue
                cv2.polylines(over, [np.round(q * 4).astype(np.int32)], False, (215, 170, 105),
                              max(1, round(2.6 * z)), cv2.LINE_AA, shift=2)
            frame = cv2.addWeighted(over, 0.55, frame, 0.45, 0)
            glow = np.zeros_like(frame)
            if arc:  # a dashed journey line that draws itself, with a glowing marker
                t0, t1 = times[0], times[1]
                done = _ease((t - t0) / max(0.1, t1 - t0)) if t >= t0 else 0.0
                last = int(done * (len(arc) - 1))
                q = scr(np.array(arc, dtype=np.float32))
                for width, colour in ((round(15 * z), (25, 20, 15)), (round(9 * z), gold)):
                    for i in range(0, last, 3):
                        a_, b_ = q[i], q[min(i + 2, last)]
                        cv2.line(frame, (int(a_[0]), int(a_[1])), (int(b_[0]), int(b_[1])), colour, max(2, width),
                                 cv2.LINE_AA)
                if 0 < done < 1 or (done >= 1 and t < t1 + 0.3):
                    m = q[last]
                    cv2.circle(glow, (int(m[0]), int(m[1])), round(34 * z), gold, -1, cv2.LINE_AA)
                    cv2.circle(frame, (int(m[0]), int(m[1])), round(13 * z), white, -1, cv2.LINE_AA)
            for (px, py), tp in zip(pts, times):
                if t < tp:
                    continue
                x, y = int(px * s + M[0, 2]), int(py * s + M[1, 2])
                age = t - tp
                drop = max(0.0, 1 - age / 0.25)
                y_pin = int(y - 90 * z * drop * drop)
                cv2.circle(glow, (x, y), round(70 * z * (1.0 + 0.12 * math.sin(age * 5))), gold, -1, cv2.LINE_AA)
                for r0 in (0.0, 0.5):  # pulse rings
                    ph = (age + r0) % 1.0
                    rr = round((20 + 110 * ph) * z)
                    tmp = frame.copy()
                    cv2.circle(tmp, (x, y), rr, gold, max(2, round(4 * z)), cv2.LINE_AA)
                    frame = cv2.addWeighted(tmp, 0.75 * (1 - ph), frame, 1 - 0.75 * (1 - ph), 0)
                cv2.circle(frame, (x, y_pin), round(17 * z), (30, 20, 15), -1, cv2.LINE_AA)
                cv2.circle(frame, (x, y_pin), round(13 * z), red, -1, cv2.LINE_AA)
                cv2.circle(frame, (x - round(4 * z), y_pin - round(4 * z)), round(4 * z), white, -1, cv2.LINE_AA)
            if glow.any():
                glow = cv2.GaussianBlur(glow, (0, 0), 18 * z)
                frame = cv2.add(frame, (glow.astype(np.float32) * 0.55).astype(np.uint8))
            frame = (frame.astype(np.float32) * vig).astype(np.uint8)
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        err = proc.stderr.read().decode(errors="ignore")
        if proc.wait() != 0:
            raise RuntimeError(f"map stage encode failed: {err[-300:]}")
    except BaseException:
        proc.kill()
        out.unlink(missing_ok=True)
        raise
    return cam
