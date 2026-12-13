"""Cheerful kids' sounds and music, made on the computer (no downloads, no copyright, no internet).

Sound effects: pop, boing, chime, sparkle, ding, tada, clap, splash, buzz, tweet, rain, wind, snore, tick,
correct, magic, bubble, whoosh, step, rumble, crickets, thud.
Music: a soft marimba band in a happy major pentatonic, with bass and a light shaker; four moods
(happy, adventure, curious, bedtime). Every piece is generated to the exact length of the video.
"""
from __future__ import annotations

import math
import random
import wave
from pathlib import Path

import numpy as np

from . import config as kc

SR = 48000


def _write(path: Path, x: np.ndarray):
    x = np.asarray(x, dtype=np.float32)
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    peak = float(np.max(np.abs(x))) or 1.0
    x = x / max(1.0, peak / 0.95)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())


def _t(d):
    return np.arange(int(SR * d)) / SR


def _env(n, a=0.005, rel=None):
    e = np.ones(n)
    k = max(1, int(a * SR))
    e[:k] = np.linspace(0, 1, k)
    if rel:
        r = min(n, int(rel * SR))
        e[-r:] *= np.linspace(1, 0, r)
    return e


def _decay(n, tau):
    return np.exp(-np.arange(n) / (tau * SR))


def _sweep(f0, f1, d, wave_="sine"):
    t = _t(d)
    f = f0 * (f1 / f0) ** (t / d)
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) if wave_ == "sine" else np.sign(np.sin(ph)) * 0.5


def _bell(f, d, tau=0.35):
    t = _t(d)
    x = sum(a * np.sin(2 * np.pi * f * m * t) for m, a in ((1, 1), (2.76, .35), (5.4, .18)))
    return x * _decay(len(t), tau) * _env(len(t), .002)


def _noise(d, seed=0):
    return np.random.default_rng(seed).uniform(-1, 1, int(SR * d))




def _band(x, lo, hi):
    f = np.fft.rfft(x)
    fr = np.fft.rfftfreq(len(x), 1 / SR)
    f[(fr < lo) | (fr > hi)] = 0
    return np.fft.irfft(f, len(x))


def _concat(*parts, gap=0.0):
    g = np.zeros(int(gap * SR))
    out = []
    for p in parts:
        out += [p, g]
    return np.concatenate(out)


def _mix(*items):
    n = max(int(off * SR) + len(x) for off, x in items)
    y = np.zeros(n)
    for off, x in items:
        i = int(off * SR)
        y[i:i + len(x)] += x
    return y


def _sfx() -> dict:
    rng = random.Random(7)
    S = {}
    S["pop"] = _sweep(900, 260, .09) * _decay(int(SR * .09), .03) * .9
    S["boing"] = _sweep(180, 420, .45) * (1 + .35 * np.sin(2 * np.pi * 18 * _t(.45))) * _decay(int(SR * .45), .2) * .7
    S["chime"] = _mix((0, _bell(1318, .9)), (.09, _bell(1568, .9)), (.18, _bell(2093, 1.1))) * .45
    S["sparkle"] = _mix(*[(i * .045, _bell(rng.choice([2093, 2349, 2637, 3136, 3520]), .4, .12) * .35) for i in range(9)])
    S["ding"] = _bell(1760, 1.2, .5) * .6
    S["correct"] = _mix((0, _bell(1047, .5, .25)), (.13, _bell(1568, .9, .4))) * .6
    S["tada"] = _mix(*[(i * .08, _bell(f, 1.0, .45) * .4) for i, f in enumerate((523, 659, 784, 1047))],
                     (.36, _bell(1319, 1.2, .5) * .4))
    S["magic"] = _mix(*[(i * .03, _bell(523 * 2 ** (i / 7), .5, .2) * .25) for i in range(20)])
    clap = _band(_noise(.12, 3), 800, 6000) * _decay(int(SR * .12), .02)
    S["clap"] = _mix(*[(i * .32 + rng.uniform(0, .02), clap * .8) for i in range(6)])
    S["splash"] = _band(_noise(.6, 4), 300, 5000) * _decay(int(SR * .6), .15) * .7
    t = _t(.9)
    S["buzz"] = np.sign(np.sin(2 * np.pi * (180 + 12 * np.sin(2 * np.pi * 5 * t)) * t)) * _env(len(t), .05, .2) * .12
    S["tweet"] = _mix(*[(i * .22, _sweep(2600, 4200, .09) * _env(int(SR * .09), .01, .03) * .35) for i in range(4)])
    S["rain"] = _band(_noise(4.0, 5), 1500, 9000) * _env(int(SR * 4), .8, 1.0) * .18
    S["wind"] = _band(_noise(3.0, 6), 200, 1200) * (0.6 + .4 * np.sin(2 * np.pi * .4 * _t(3.0))) * _env(int(SR * 3), .8, 1.2) * .5
    sn = _band(_noise(1.6, 7), 80, 700) * np.sin(np.pi * np.linspace(0, 1, int(SR * 1.6))) ** 2
    S["snore"] = _concat(sn * .5, _sweep(700, 500, .5) * _env(int(SR * .5), .1, .3) * .15)
    S["tick"] = _bell(2400, .12, .02) * .6
    S["bubble"] = _mix(*[(i * .13, _sweep(400 + i * 80, 1300 + i * 120, .07) * _env(int(SR * .07), .005, .02) * .35)
                         for i in range(6)])
    S["whoosh"] = _band(_noise(.5, 8), 300, 4000) * np.sin(np.pi * np.linspace(0, 1, int(SR * .5))) ** 2 * .6
    step = _band(_noise(.07, 9), 100, 900) * _decay(int(SR * .07), .02)
    S["step"] = _mix(*[(i * .28, step * .7) for i in range(5)])
    S["rumble"] = _band(_noise(1.8, 10), 30, 160) * _env(int(SR * 1.8), .05, 1.2) * .8
    cr = np.sin(2 * np.pi * 4300 * _t(.05)) * _env(int(SR * .05), .005, .02)
    S["crickets"] = _mix(*[(i * .09 + (i // 4) * .5, cr * .18) for i in range(20)])
    S["thud"] = _sweep(140, 50, .25) * _decay(int(SR * .25), .08) * .9
    return S


SFX_DIR = kc.DATA / "sfx"


def sfx_library() -> dict[str, Path]:
    out = {}
    lib = None
    for name in ("pop", "boing", "chime", "sparkle", "ding", "correct", "tada", "magic", "clap", "splash", "buzz", "tweet",
                 "rain", "wind", "snore", "tick", "bubble", "whoosh", "step", "rumble", "crickets", "thud"):
        p = SFX_DIR / f"{name}.wav"
        if not p.exists():
            lib = lib or _sfx()
            _write(p, lib[name])
        out[name] = p
    return out


# ---------------------------------------------------------------- music
MOODS = {  # bpm, root (Hz), progression (scale degrees of chord roots in major), swing, brightness
    "happy": (112, 261.63, [0, 4, 5, 3], .12, 1.0),
    "adventure": (124, 293.66, [0, 3, 4, 4], .0, 1.0),
    "curious": (96, 246.94, [0, 5, 3, 4], .08, .8),
    "bedtime": (68, 220.0, [0, 3, 0, 4], .0, .55),
}
MAJOR = [0, 2, 4, 5, 7, 9, 11]
PENTA = [0, 2, 4, 7, 9]


def _marimba(f, d, amp):
    n = int(SR * d)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * f * t) + .28 * np.sin(2 * np.pi * f * 3.93 * t) * np.exp(-t * 18)
    return x * np.exp(-t * 5.5) * _env(n, .003) * amp


def mood_for(story: dict) -> str:
    fmt = story.get("format", "")
    return {"bedtime": "bedtime", "adventure": "adventure", "why": "curious", "clever": "curious"}.get(fmt, "happy")


def music(out: Path, seconds: float, mood: str = "happy", seed: int = 0) -> Path:
    bpm, root, prog, swing, bright = MOODS.get(mood, MOODS["happy"])
    rng = random.Random(f"{mood}{seed}")
    beat = 60 / bpm
    n = int(SR * (seconds + 2))
    y = np.zeros(n)

    def put(t0, x):
        i = int(t0 * SR)
        if i < n:
            y[i:i + len(x)] += x[: n - i]

    melody_pattern = [rng.choice(PENTA) for _ in range(8)]
    bar, t = 0, 0.0
    while t < seconds + 1:
        deg = prog[bar % len(prog)]
        chord_root = root * 2 ** (MAJOR[deg % 7] / 12)
        put(t, _marimba(chord_root / 2, beat * 3.5, .32))  # bass
        for k in range(8):  # eighth notes
            tt = t + k * beat / 2 + (swing * beat / 2 if k % 2 else 0)
            if k % 2 == 0 or rng.random() < .55 * bright:
                p = melody_pattern[k] if bar % 2 == 0 else rng.choice(PENTA)
                octave = 2 if rng.random() < .25 * bright else 1
                f = root * 2 ** ((p + MAJOR[deg % 7] * (k == 0)) / 12) * octave
                put(tt, _marimba(f, beat * 1.2, .22 if k % 2 == 0 else .14))
            if mood != "bedtime":
                put(tt, _band(_noise(.05, bar * 8 + k), 5000, 12000) * _decay(int(SR * .05), .012) * (.05 if k % 2 else .03))
        for k, interval in enumerate((0, 4, 7)):  # soft pad chord
            f = chord_root * 2 ** (interval / 12)
            m = int(SR * beat * 4)
            tt = np.arange(m) / SR
            pad = np.sin(2 * np.pi * f * tt) * np.sin(np.pi * np.linspace(0, 1, m)) * .045
            put(t, pad)
        t += beat * 4
        bar += 1
    y = y[: int(SR * seconds)]
    fade = min(int(SR * 1.5), len(y))
    y[-fade:] *= np.linspace(1, 0, fade)
    left = y
    right = np.roll(y, int(SR * .012))
    _write(out, np.stack([left, right], 1))
    return out
