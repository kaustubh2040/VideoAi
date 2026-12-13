"""v4.1 Weather and atmosphere overlays, generated frame by frame (no stock footage, no licence).

Each effect is a transparent (RGBA) clip rendered at half resolution and scaled up in the final
FFmpeg pass, where it is laid over the picture for one scene and faded in and out:

  rain       slanted streaks + a cool, darker sky tone
  storm      rain + one or two lightning strikes
  lightning  branching bolt, glow and a full-frame flash
  snow       drifting flakes with sway
  embers     glowing sparks rising, warm light from below
  dust       a warm haze with grains blowing across (sandstorm, cavalry dust)
  fog        slow drifting mist banks
  smoke      grey plumes rising
  sunrays    soft rays of light from a top corner, gently breathing
  motes      a few specks of dust floating in the light (calm, neutral atmosphere)

v4.3 word-triggered overlays (asset library, short windows on the spoken word):
  coins      gold coins tumbling down and glinting (treasure, gold, wealth)
  petals     marigold and rose petals drifting down (celebration, welcome, victory)
  arrows     two volleys of arrows streaking across the sky (archers)
  slash      one bright sword-swipe arc with sparks (sword, battle)

Clips are cached by (effect, length, seed) so rebuilding a video does not render them again.
"""
from __future__ import annotations

import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

EFFECTS = ("rain", "storm", "lightning", "snow", "embers", "dust", "fog", "smoke", "sunrays", "motes",
           "coins", "petals", "arrows", "slash")
WORD_OVERLAYS = ("coins", "petals", "arrows", "slash")  # v4.3: asset library, not weather
W2, H2 = 540, 960  # half resolution; soft effects scale up cleanly


def _bolt(rng, x0, y0, y1, spread):
    pts = [(x0, y0)]
    x, y = x0, y0
    while y < y1:
        y += rng.uniform(18, 42)
        x += rng.uniform(-spread, spread)
        pts.append((x, min(y, y1)))
    return pts


def _soft_texture(rng, w, h, blobs, radius, blur):
    im = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(im)
    for _ in range(blobs):
        cx, cy = rng.uniform(0, w), rng.uniform(0, h)
        r = rng.uniform(radius * 0.5, radius * 1.3)
        d.ellipse((cx - r, cy - r * 0.6, cx + r, cy + r * 0.6), fill=int(rng.uniform(90, 200)))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(blur)), dtype=np.float32) / 255.0


def frames(effect: str, seconds: float, fps: int = 30, seed: int = 1, *, strikes: list[float] | None = None):
    """Yield RGBA uint8 frames (H2 x W2 x 4)."""
    rng = np.random.default_rng(seed)
    n = max(2, int(round(seconds * fps)))
    w, h = W2, H2
    if effect in ("rain", "storm"):
        N = 260 if effect == "storm" else 200
        xs, ys = rng.uniform(-80, w + 80, N), rng.uniform(-h, h, N)
        lens, speeds = rng.uniform(16, 38, N), rng.uniform(26, 44, N)
        alphas = rng.uniform(50, 125, N)
        slant = 0.22
    if effect in ("storm", "lightning"):
        strikes = strikes or [min(seconds * 0.35, 1.0)] + ([seconds * 0.72] if seconds > 2.6 else [])
        bolts = [(_bolt(rng, rng.uniform(w * 0.2, w * 0.8), -10, rng.uniform(h * 0.35, h * 0.55), 22),
                  float(t)) for t in strikes]
    if effect == "snow":
        N = 170
        xs, ys = rng.uniform(0, w, N), rng.uniform(-h, h, N)
        sizes, speeds = rng.uniform(1.2, 3.6, N), rng.uniform(1.0, 3.2, N)
        phase = rng.uniform(0, 6.28, N)
    if effect == "embers":
        N = 70
        xs, ys = rng.uniform(0, w, N), rng.uniform(h * 0.2, h * 1.2, N)
        sizes, speeds = rng.uniform(1.2, 3.2, N), rng.uniform(2.0, 5.0, N)
        phase = rng.uniform(0, 6.28, N)
        glow = np.linspace(0, 1, h, dtype=np.float32)[:, None] ** 3
    if effect == "dust":
        N = 140
        xs, ys = rng.uniform(-w, w, N), rng.uniform(0, h, N)
        sizes, speeds = rng.uniform(0.8, 2.4, N), rng.uniform(9, 20, N)
        haze = _soft_texture(rng, w * 2, h, 16, 180, 60)
    if effect in ("fog", "smoke"):
        tex = _soft_texture(rng, w * 2, h * 2, 22 if effect == "fog" else 14, 150, 45 if effect == "fog" else 30)
    if effect == "motes":
        N = 45
        xs, ys = rng.uniform(0, w, N), rng.uniform(0, h * 0.8, N)
        sizes = rng.uniform(1.0, 2.6, N)
        phase = rng.uniform(0, 6.28, N)
    if effect == "sunrays":
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        ox, oy = (w * 0.85, -h * 0.08) if seed % 2 else (w * 0.15, -h * 0.08)
        ang = np.arctan2(yy - oy, xx - ox)
        dist = np.hypot(xx - ox, yy - oy)
        falloff = np.clip(1.0 - dist / (h * 1.05), 0, 1) ** 1.6
    if effect == "coins":
        N = 38
        xs, ys = rng.uniform(20, w - 20, N), rng.uniform(-h * 0.6, h * 0.25, N)
        sizes, speeds = rng.uniform(10, 18, N), rng.uniform(9, 15, N)
        phase, spin = rng.uniform(0, 6.28, N), rng.uniform(5, 11, N)
    if effect == "petals":
        N = 46
        xs, ys = rng.uniform(-20, w + 20, N), rng.uniform(-h * 0.35, h * 0.85, N)
        sizes, speeds = rng.uniform(10, 17, N), rng.uniform(3.0, 5.5, N)
        phase, spin = rng.uniform(0, 6.28, N), rng.uniform(1.5, 4.0, N)
        cols = [(255, 150, 20), (250, 190, 40), (220, 40, 70), (255, 110, 30)]
        pick = rng.integers(0, len(cols), N)
    if effect == "arrows":
        N = 22
        starts = np.concatenate([rng.uniform(0.0, 0.25, N // 2), rng.uniform(0.75, 1.0, N - N // 2)])
        xs, ys = rng.uniform(-w * 0.35, w * 0.15, N), rng.uniform(h * 0.04, h * 0.40, N)
        speeds = rng.uniform(26, 36, N)
    for f in range(n):
        t = f / fps
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img, "RGBA")
        if effect == "coins":
            yy_ = ys + speeds * f
            for x, y, s_, p, sp in zip(xs, yy_, sizes, phase, spin):
                if y > h + 30:
                    continue
                squash = abs(math.cos(p + t * sp))  # a coin turning over as it falls
                rx = max(1.5, s_ * squash)
                d.ellipse((x - rx, y - s_, x + rx, y + s_), fill=(214, 160, 40, 235), outline=(120, 80, 10, 235))
                d.ellipse((x - rx * 0.55, y - s_ * 0.55, x + rx * 0.55, y + s_ * 0.55), outline=(255, 222, 120, 200))
                if squash > 0.93:  # glint when the face turns to the light
                    d.line((x - s_ * 1.6, y, x + s_ * 1.6, y), fill=(255, 250, 220, 200), width=1)
                    d.line((x, y - s_ * 1.6, x, y + s_ * 1.6), fill=(255, 250, 220, 200), width=1)
        if effect == "petals":
            yy_ = ys + speeds * f
            xx_ = xs + 22 * np.sin(phase + t * 1.6)
            for x, y, s_, p, sp, c in zip(xx_, yy_, sizes, phase, spin, pick):
                if y > h + 20:
                    continue
                a_ = p + t * sp
                dx, dy = math.cos(a_) * s_, math.sin(a_) * s_ * 0.45
                col = cols[int(c)]
                d.polygon([(x - dx, y - dy), (x - dy * 0.6, y + dx * 0.3), (x + dx, y + dy), (x + dy * 0.6, y - dx * 0.3)],
                          fill=(*col, 225))
        if effect == "arrows":
            for x0, y0, st, sp in zip(xs, ys, starts * max(0.1, seconds - 0.8), speeds):
                k = f - st * fps
                if k < 0:
                    continue
                x = x0 + sp * k
                y = y0 + sp * 0.32 * k + 0.05 * k * k
                if x > w + 80 or y > h:
                    continue
                ang = math.atan2(sp * 0.32 + 0.1 * k, sp)
                L = 70
                tx, ty = x - math.cos(ang) * L, y - math.sin(ang) * L
                d.line((x - math.cos(ang) * 130, y - math.sin(ang) * 130, tx, ty), fill=(255, 245, 225, 90), width=3)
                d.line((tx, ty, x, y), fill=(60, 40, 25, 240), width=4)
                d.polygon([(x + math.cos(ang) * 8, y + math.sin(ang) * 8),
                           (x - math.sin(ang) * 5, y + math.cos(ang) * 5),
                           (x + math.sin(ang) * 5, y - math.cos(ang) * 5)], fill=(200, 200, 205, 245))
        if effect == "slash":
            life = min(0.45, seconds * 0.4)
            if t < life:
                prog = t / life
                g = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                gd = ImageDraw.Draw(g)
                box = (-w * 0.05, h * 0.12, w * 1.05, h * 0.62)
                end_ = 200 + 150 * min(1.0, prog * 1.6)
                start_ = 200 + 150 * max(0.0, prog * 1.6 - 0.6)
                fade = int(255 * (1 - prog) ** 0.7)
                gd.arc(box, start_, end_, fill=(255, 210, 140, fade), width=30)
                g = g.filter(ImageFilter.GaussianBlur(8))
                img.alpha_composite(g)
                d = ImageDraw.Draw(img, "RGBA")
                d.arc(box, start_, end_, fill=(255, 255, 245, fade), width=7)
                srng = np.random.default_rng(seed + f)
                ang = math.radians(end_)
                cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
                px, py = cx + (box[2] - box[0]) / 2 * math.cos(ang), cy + (box[3] - box[1]) / 2 * math.sin(ang)
                for _ in range(10):
                    vx, vy = srng.uniform(-40, 40), srng.uniform(-40, 30)
                    d.line((px, py, px + vx, py + vy), fill=(255, 220, 120, fade), width=2)
        if effect in ("rain", "storm"):
            tint = Image.new("RGBA", (w, h), (12, 22, 40, 46 if effect == "storm" else 34))
            img.alpha_composite(tint)
            yy_ = (ys + speeds * f) % (h + 120) - 60
            xx_ = xs + slant * speeds * f
            xx_ = (xx_ + 80) % (w + 160) - 80
            for x, y, L, a in zip(xx_, yy_, lens, alphas):
                d.line((x, y, x + slant * L, y + L), fill=(200, 215, 235, int(a)), width=1)
        if effect in ("storm", "lightning"):
            for pts, ts in bolts:
                dt = t - ts
                for k, (on, life) in enumerate(((0.0, 0.10), (0.16, 0.08))):
                    if on <= dt < on + life:
                        level = 1.0 - (dt - on) / life
                        flash = Image.new("RGBA", (w, h), (225, 230, 255, int(150 * level)))
                        img.alpha_composite(flash)
                        g = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                        gd = ImageDraw.Draw(g)
                        gd.line(pts, fill=(170, 190, 255, int(210 * level)), width=13)
                        g = g.filter(ImageFilter.GaussianBlur(7))
                        img.alpha_composite(g)
                        d = ImageDraw.Draw(img, "RGBA")
                        d.line(pts, fill=(255, 255, 255, int(255 * level)), width=3)
                        mid = pts[len(pts) // 2]
                        d.line(_bolt(np.random.default_rng(seed + k), mid[0], mid[1], mid[1] + 120, 18),
                               fill=(240, 240, 255, int(200 * level)), width=1)
        if effect == "snow":
            yy_ = (ys + speeds * f) % (h + 20) - 10
            xx_ = xs + 14 * np.sin(phase + t * 1.3)
            for x, y, s in zip(xx_, yy_, sizes):
                d.ellipse((x - s, y - s, x + s, y + s), fill=(255, 255, 255, 190))
        if effect == "embers":
            warm = (np.clip(glow * 70 * (0.85 + 0.15 * math.sin(t * 7)), 0, 255)).astype(np.uint8)
            layer = np.zeros((h, w, 4), np.uint8)
            layer[..., 0], layer[..., 1], layer[..., 2] = 255, 120, 30
            layer[..., 3] = np.broadcast_to(warm, (h, w))
            img.alpha_composite(Image.fromarray(layer, "RGBA"))
            yy_ = (ys - speeds * f) % (h * 1.1)
            xx_ = xs + 10 * np.sin(phase + t * 2.2)
            for x, y, s, p in zip(xx_, yy_, sizes, phase):
                a = int(140 + 110 * (0.5 + 0.5 * math.sin(p + t * 9)))
                d.ellipse((x - s * 2.2, y - s * 2.2, x + s * 2.2, y + s * 2.2), fill=(255, 120, 20, a // 4))
                d.ellipse((x - s, y - s, x + s, y + s), fill=(255, 200, 90, a))
        if effect == "dust":
            off = int(f * 3) % w
            band = haze[:, off:off + w]
            layer = np.zeros((h, w, 4), np.uint8)
            layer[..., 0], layer[..., 1], layer[..., 2] = 196, 160, 110
            layer[..., 3] = (band * 105).astype(np.uint8)
            img.alpha_composite(Image.fromarray(layer, "RGBA"))
            xx_ = (xs + speeds * f) % (w * 2) - w * 0.5
            yy_ = ys + 6 * np.sin(xs + t * 2)
            for x, y, s in zip(xx_, yy_, sizes):
                d.ellipse((x - s, y - s, x + s * 2.5, y + s), fill=(230, 205, 160, 120))
        if effect in ("fog", "smoke"):
            if effect == "fog":
                ox, oy = int(f * 1.4) % w, int(h * 0.5 + 18 * math.sin(t * 0.4))
                band = tex[oy:oy + h, ox:ox + w]
                col, amax = (215, 220, 228), 210
            else:
                ox, oy = int(w * 0.5 + 10 * math.sin(t * 0.6)), int(h - (f * 2.2) % h)
                band = tex[oy:oy + h, ox:ox + w]
                col, amax = (120, 118, 115), 190
            band = np.pad(band, ((0, max(0, h - band.shape[0])), (0, max(0, w - band.shape[1]))))[:h, :w]
            layer = np.zeros((h, w, 4), np.uint8)
            layer[..., 0], layer[..., 1], layer[..., 2] = col
            vertical = np.linspace(0.35, 1.0, h, dtype=np.float32)[:, None] if effect == "fog" else 1.0
            layer[..., 3] = np.clip(band * amax * vertical, 0, 255).astype(np.uint8)
            img.alpha_composite(Image.fromarray(layer, "RGBA"))
        if effect == "sunrays":
            rays = (0.5 + 0.5 * np.sin(ang * 26 + t * 0.35)) ** 6 + 0.35 * (0.5 + 0.5 * np.sin(ang * 11 - t * 0.2)) ** 4
            breath = 0.85 + 0.15 * math.sin(t * 1.1)
            alpha = np.clip(rays * falloff * 85 * breath, 0, 255).astype(np.uint8)
            layer = np.zeros((h, w, 4), np.uint8)
            layer[..., 0], layer[..., 1], layer[..., 2] = 255, 226, 170
            layer[..., 3] = alpha
            img.alpha_composite(Image.fromarray(layer, "RGBA").filter(ImageFilter.GaussianBlur(9)))
        if effect == "motes":
            xx_ = xs + 12 * np.sin(phase + t * 0.7)
            yy_ = ys + 10 * np.cos(phase * 1.3 + t * 0.5) - t * 4
            for x, y, s, p in zip(xx_, yy_, sizes, phase):
                a = int(70 + 80 * (0.5 + 0.5 * math.sin(p + t * 2.0)))
                d.ellipse((x - s, y - s, x + s, y + s), fill=(255, 240, 210, a))
        yield np.asarray(img, dtype=np.uint8)


def render(effect: str, seconds: float, out: Path, *, fps: int = 30, seed: int = 1,
           strikes: list[float] | None = None) -> Path:
    """Write a transparent .mov (PNG codec keeps the alpha channel) and return its path."""
    if effect not in EFFECTS:
        raise ValueError(f"Unknown effect {effect!r}")
    out = Path(out)
    if out.is_file() and out.stat().st_size > 1000:
        return out
    tmp = out.with_suffix(".part.mov")
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W2}x{H2}",
           "-r", str(fps), "-i", "-", "-c:v", "png", "-pix_fmt", "rgba", "-f", "mov", str(tmp)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for frame in frames(effect, seconds, fps, seed, strikes=strikes):
            p.stdin.write(frame.tobytes())
        p.stdin.close()
        err = p.stderr.read().decode("utf-8", "replace")
        if p.wait() != 0:
            raise RuntimeError("Effect render failed: " + err[-400:])
    except Exception:
        p.kill()
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(out)
    return out
