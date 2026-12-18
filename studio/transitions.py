"""v4.1 Motivated transitions with matching, licence-free sounds.

Each boundary between two scenes gets one transition style. The style comes from the edit
template (edit_templates.py) and from what the narration says:

  * a time jump ("सालों बाद", "अगली सुबह") -> dip to black
  * lightning or a sudden reveal                -> white flash
  * a journey / movement                         -> push or whip in the direction of travel
  * the ending question                         -> soft dissolve or zoom-through
  * otherwise a weighted random pick, never the same style three times in a row

Rendering never chains xfade filters (that truncated long Shorts in v3.x). Every scene is split
into head, body and tail; each transition blends only one tail with the next head; everything
is then joined with one concat. The result is checked against the expected length and falls
back to the classic clean-cut join if anything is off.
"""
from __future__ import annotations

import random
import re
from pathlib import Path

# name: (ffmpeg xfade transition, default seconds, extra filter on the transition, sound, sound gain dB)
STYLES: dict[str, dict] = {
    "cut":           {"xfade": None,         "sec": 0.0,  "post": "",                    "sfx": None,         "db": 0},
    "dissolve":      {"xfade": "fade",       "sec": 0.30, "post": "",                    "sfx": "air",        "db": -26},
    "blur_dissolve": {"xfade": "hblur",      "sec": 0.40, "post": "",                    "sfx": "air",        "db": -24},
    "whip_left":     {"xfade": "slideleft",  "sec": 0.26, "post": "tmix=frames=4",       "sfx": "whip",       "db": -17},
    "whip_right":    {"xfade": "slideright", "sec": 0.26, "post": "tmix=frames=4",       "sfx": "whip",       "db": -17},
    "push_left":     {"xfade": "smoothleft", "sec": 0.36, "post": "tmix=frames=3",       "sfx": "swoosh_low", "db": -18},
    "push_up":       {"xfade": "slideup",    "sec": 0.30, "post": "tmix=frames=4",       "sfx": "swish",      "db": -19},
    "smooth_left":   {"xfade": "smoothleft", "sec": 0.45, "post": "",                    "sfx": "swoosh_low", "db": -20},
    "zoom_through":  {"xfade": "zoomin",     "sec": 0.34, "post": "tmix=frames=3",       "sfx": "swish",      "db": -17},
    "flash":         {"xfade": "fadewhite",  "sec": 0.36, "post": "",                    "sfx": "shimmer",    "db": -18},
    "dip_black":     {"xfade": "fadeblack",  "sec": 0.50, "post": "",                    "sfx": "dip",        "db": -20},
    "light_leak":    {"xfade": "fade",       "sec": 0.42,
                      "post": "eq=brightness='0.22*sin(PI*min(t/{d},1))':saturation=1.15:eval=frame,"
                              "colorbalance=rm=0.10:gm=0.04:bm=-0.08:rh=0.08:bh=-0.06",
                      "sfx": "air",        "db": -22},
}
FANCY = [k for k in STYLES if k not in ("cut",)]
MIN_SEC, MAX_SEC = 0.15, 0.60
# v5.2 calm pace: quick slides and whips made the pictures look like they were always moving. A calm edit keeps
# cuts, dissolves, the slow smooth slide, flashes and dips for real events, and no fast slides.
FAST_SLIDES = {"whip_left", "whip_right", "push_up", "push_left", "zoom_through"}

TIME_JUMP = re.compile(r"(साल(?:ों)? बाद|सालों|बरसों|वर्षों बाद|सदियों|अगले दिन|अगली सुबह|अगली रात|कुछ दिन|कई दिन|"
                       r"महीनों|हफ़्तों|हफ्तों|years later|next morning|next day|decades|centuries)", re.I)
FLASH_WORDS = re.compile(r"(बिजली (?:गिरी|कड़की|कड़कड़ाई|चमकी|कौंधी)|अचानक|धमाका|विस्फोट|lightning|suddenly|explosion)", re.I)
MOVE_WORDS = re.compile(r"(निकल|चल पड़|रवाना|कूच|भेजा|पहुँच|पहुंच|यात्रा|सफ़र|सफर|भागा|दौड़|travel|marched|sailed|rode)", re.I)


def plan_boundaries(scenes: list[dict], template: dict, *, plan_scenes: list[dict] | None = None) -> dict:
    """A continuity-compatible plan: {'scene_count', 'boundaries': [{after_scene, style, duration, reason}]}"""
    rng = random.Random(int(template.get("seed", 1)))
    weights = {k: float(v) for k, v in (template.get("transitions") or {}).items() if k in STYLES}
    if not weights:
        weights = {"cut": 1.0}
    if template.get("calm"):
        weights = {k: v for k, v in weights.items() if k not in FAST_SLIDES}
        weights.setdefault("dissolve", 1.0)
        weights.setdefault("cut", 1.0)
    narr = [str((plan_scenes or [{}] * len(scenes))[i].get("narration", "")) if plan_scenes and i < len(plan_scenes)
            else str(scenes[i].get("narration", "")) for i in range(len(scenes))]
    out, history = [], []
    n = len(scenes)
    for i in range(max(0, n - 1)):
        nxt = narr[i + 1]
        reason = "template mix"
        if TIME_JUMP.search(nxt):
            style, reason = "dip_black", "time passes in the next line"
        elif FLASH_WORDS.search(nxt):
            style, reason = "flash", "sudden event in the next line"
        elif i == n - 2:
            style = "zoom_through" if weights.get("zoom_through", 0) >= weights.get("dissolve", 0) else "dissolve"
            reason = "lead into the ending question"
        elif i == 0:
            # the first change after the hook must feel energetic
            energetic = [k for k in ("whip_left", "whip_right", "zoom_through", "push_left", "push_up",
                                     "smooth_left") if k in weights]
            style = rng.choice(energetic) if energetic else "cut"
            reason = "keep the hook moving"
        elif MOVE_WORDS.search(nxt) and any(k in weights for k in ("push_left", "whip_left", "smooth_left")):
            style = next(k for k in ("push_left", "whip_left", "smooth_left") if k in weights)
            reason = "movement in the next line"
        else:
            pool = dict(weights)
            # never three of the same in a row, and no back-to-back fancy repeats
            if len(history) >= 1 and history[-1] != "cut":
                pool.pop(history[-1], None)
            if len(history) >= 2 and history[-1] == history[-2]:
                pool.pop(history[-1], None)
            if "flash" in history:  # a white flash is for real sudden events; one by chance at most
                pool.pop("flash", None)
            keys = list(pool) or ["cut"]
            style = rng.choices(keys, weights=[pool.get(k, 1.0) for k in keys])[0]
        sec = STYLES[style]["sec"]
        if sec:
            sec = round(max(MIN_SEC, min(MAX_SEC, sec * rng.uniform(0.9, 1.12))), 3)
        out.append({"after_scene": i + 1, "style": style, "duration": sec, "reason": reason})
        history.append(style)
    return {"schema_version": 1, "scene_count": n, "boundaries": out}


def _cap(d: float, a: float, b: float, fps: int) -> float:
    """A transition may use at most 40 % of either neighbouring shot."""
    d = min(d, a * 0.4, b * 0.4)
    frames = max(2, round(d * fps))
    return frames / fps


def join(clips: list[Path], lengths: list[float], styles: list[str], fades: list[float], out: Path,
         crf: int, fps: int, run, encoder) -> None:
    """Head/body/tail join: one xfade per boundary, never chained. Raises on failure."""
    n = len(clips)
    if len(styles) != n - 1 or len(fades) != n - 1:
        raise ValueError("One transition is required per boundary")
    graph, order = [], []
    eps = 1 / fps
    for i in range(n):
        L = float(lengths[i])
        head = float(fades[i - 1]) if i > 0 and styles[i - 1] != "cut" else 0.0
        tail_d = float(fades[i]) if i < n - 1 else 0.0
        tail_is_cut = i < n - 1 and styles[i] == "cut"
        body_end = L - (max(eps, tail_d) if i < n - 1 else 0.0)
        if body_end - head < eps:
            raise ValueError(f"Scene {i + 1} is too short for its transitions")
        outs = ["b"]
        if i < n - 1 and not tail_is_cut:
            outs.append("t")
        if head:
            outs.append("h")
        split = f"[{i}:v]fps={fps},format=yuv420p,setsar=1,settb=AVTB"
        if len(outs) > 1:
            graph.append(split + f",split={len(outs)}" + "".join(f"[s{i}{o}]" for o in outs))
        else:
            graph.append(split + f"[s{i}b]")
        graph.append(f"[s{i}b]trim=start={head:.6f}:end={body_end:.6f},setpts=PTS-STARTPTS[body{i}]")
        if "t" in outs:
            graph.append(f"[s{i}t]trim=start={L - tail_d:.6f}:end={L:.6f},setpts=PTS-STARTPTS[tail{i}]")
        if "h" in outs:
            graph.append(f"[s{i}h]trim=start=0:end={head:.6f},setpts=PTS-STARTPTS[head{i}]")
    for i in range(n):
        order.append(f"[body{i}]")
        if i < n - 1 and styles[i] != "cut":
            st = STYLES[styles[i]]
            d = float(fades[i])
            post = st["post"].replace("{d}", f"{d:.4f}")
            graph.append(f"[tail{i}][head{i + 1}]xfade=transition={st['xfade']}:duration={d:.6f}:offset=0"
                         + (f",{post}" if post else "") + f",trim=duration={d:.6f},setpts=PTS-STARTPTS[tr{i}]")
            order.append(f"[tr{i}]")
    graph.append("".join(order) + f"concat=n={len(order)}:v=1:a=0,fps={fps},format=yuv420p[v]")
    inputs = [arg for c in clips for arg in ("-i", str(c))]
    run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(graph),
         "-map", "[v]", *encoder(False, crf), "-pix_fmt", "yuv420p", out])


def sfx_cues(styles: list[str], fades: list[float], scene_durations: list[float], synth: dict,
             template: dict | None = None) -> list[dict]:
    """One sound per transition, timed so its loudest moment lands on the visual change."""
    peak = {"whip": 0.14, "swish": 0.22, "swoosh_low": 0.32, "shimmer": 0.05, "dip": 0.02, "air": 0.4}
    shift = float((template or {}).get("sfx_db", -16)) + 16  # template makes the kit louder or softer
    cues, t = [], 0.0
    for i, style in enumerate(styles):
        t += float(scene_durations[i])
        st = STYLES.get(style) or {}
        name = st.get("sfx")
        if not name or name not in synth:
            continue
        mid = t + float(fades[i]) / 2
        cues.append({"path": synth[name], "start": max(0.0, mid - peak.get(name, 0.1)),
                     "gain_db": float(st["db"]) + shift, "kind": "transition", "style": style})
    return cues
