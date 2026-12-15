"""An automatic judge for finished kids videos: is it lively, easy to follow, and YouTube-ready?

No AI is needed: it measures the video itself (motion every moment, still stretches, shot lengths, colour,
brightness), the sound (loudness, dead air), the story's pacing and the channel's variety. Every weak spot comes
with a plain fix. The thresholds come from what keeps 3-12 year olds watching (something changes every 1-3
seconds, scenes under about 7 seconds, bright colours, a hook in the first second, a turn for the child) and
from YouTube's kids quality principles (no mass-produced sameness between videos).
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np

SAMPLE_FPS = 6
SMALL = (90, 160)  # width, height of the analysis frames


def _frames(video: Path, fps: int = SAMPLE_FPS) -> np.ndarray:
    w, h = SMALL
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps={fps},scale={w}:{h}:flags=area",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    raw = np.frombuffer(p.stdout, dtype=np.uint8)
    n = raw.size // (w * h * 3)
    return raw[: n * w * h * 3].reshape(n, h, w, 3).astype(np.float32)


def _colourful(f: np.ndarray) -> float:
    """Hasler & Suesstrunk colourfulness (0 grey ... 100+ very colourful)."""
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    rg, yb = r - g, 0.5 * (r + g) - b
    return float(np.sqrt(rg.std() ** 2 + yb.std() ** 2) + 0.3 * np.sqrt(rg.mean() ** 2 + yb.mean() ** 2))


def measure(video: Path) -> dict:
    f = _frames(video)
    if len(f) < 4:
        return {"frames": len(f)}
    grey = f.mean(axis=3)
    diff = np.abs(np.diff(grey, axis=0)).mean(axis=(1, 2))  # mean change between samples, 0..255
    per_sec = [float(diff[i:i + SAMPLE_FPS].mean()) for i in range(0, len(diff), SAMPLE_FPS)]
    still = diff < 0.35  # nothing visible changed between two samples
    longest, run = 0, 0
    for s in still:
        run = run + 1 if s else 0
        longest = max(longest, run)
    cuts = int((diff > 28).sum())
    return {"frames": len(f), "motion_mean": round(float(diff.mean()), 2), "motion_per_second": [round(x, 2) for x in per_sec],
            "longest_still_s": round(longest / SAMPLE_FPS, 2), "first_second_motion": round(per_sec[0], 2),
            "colourful": round(float(np.mean([_colourful(x) for x in f[::SAMPLE_FPS]])), 1),
            "brightness": round(float(grey.mean()), 1), "hard_cuts": cuts}


def _dead_air(voice: list[dict]) -> float:
    """Longest moment with no speech that is not a thinking pause for the child."""
    spans, t = [], 0.0
    for v in voice:
        spans.append((t + v.get("line_start", 0.0), t + v.get("line_end", v["duration"])))
        for k in ("pause", "reveal"):
            if v.get(k):
                spans.append((t + v[k][0], t + v[k][1]))
        t += v["duration"]
    spans.sort()
    worst, end = spans[0][0] if spans else 0.0, spans[0][1] if spans else 0.0
    for a, b in spans[1:]:
        worst = max(worst, a - end)
        end = max(end, b)
    return round(max(worst, t - end), 2)


def _variety(story: dict, history: list[dict]) -> dict:
    """How much this video differs from the channel's last videos (YouTube: no mass-produced sameness)."""
    recent = history[-5:]
    same_format = sum(h.get("format") == story.get("format") for h in recent[-2:])
    places = {p.get("look") for p in story.get("places", [])}
    same_places = sum(bool(places & set(h.get("places") or [])) for h in recent[-3:])
    actions = {o["action"] for s in story.get("scenes", []) for o in s.get("on_stage", [])}
    q = {(s.get("interaction") or {}).get("type") for s in story.get("scenes", []) if s.get("interaction")}
    same_q = sum(bool(q & set(h.get("questions") or [])) for h in recent[-2:])
    return {"same_format_as_last_2": same_format, "same_places_in_last_3": same_places,
            "actions_used": len(actions), "same_question_type_as_last_2": same_q}


def judge(video: Path, story: dict, voice: list[dict], times: list[tuple], stats: dict, history: list[dict] | None = None,
          measured: dict | None = None) -> dict:
    """Score 0-100 with plain findings. 80+ is ready; 65-79 can be uploaded after a look; below 65 needs fixing."""
    m = measured or measure(Path(video))
    dur = times[-1][1] if times else 0
    scene_len = [b - a for a, b in times]
    var = _variety(story, history or [])
    effects = len(stats.get("assets_used", []))
    events = int(stats.get("events", 0))
    stage = [s for s in story.get("scenes", []) if s.get("on_stage")]
    items = []

    def item(name, ok, points, detail, fix):
        items.append({"check": name, "ok": bool(ok), "points": points if ok else 0, "of": points,
                      "detail": detail, "fix": "" if ok else fix})

    item("hook moves in the first second", m.get("first_second_motion", 0) >= 1.5, 8,
         f"motion {m.get('first_second_motion')}", "start with a pop-in, a camera punch or an effect on frame 1")
    item("always something moving", m.get("longest_still_s", 9) <= 1.5, 14,
         f"longest still moment {m.get('longest_still_s')} s", "add breathing, blinking or a camera drift to still moments")
    item("lively overall", m.get("motion_mean", 0) >= 1.6, 10, f"average motion {m.get('motion_mean')}",
         "use more actions (hop, walk, dance) and camera pushes")
    item("scenes change quickly", scene_len and max(scene_len) <= 9.5 and sum(scene_len) / len(scene_len) <= 6.5, 10,
         f"longest scene {max(scene_len or [0]):.1f} s, average {sum(scene_len or [0]) / max(1, len(scene_len)):.1f} s",
         "split long lines into two scenes")
    item("bright and colourful", m.get("colourful", 0) >= 38 and (m.get("brightness", 0) >= 95 or story.get("format") == "bedtime"),
         8, f"colourfulness {m.get('colourful')}, brightness {m.get('brightness')}", "ask for brighter, more colourful places")
    item("characters on screen", len(stage) >= 0.8 * max(1, len(story.get("scenes", []))), 8,
         f"{len(stage)} of {len(story.get('scenes', []))} scenes", "keep a character visible in almost every scene")
    item("cartoon effects support the story", effects >= 5 and events / max(dur, 1) >= 0.25, 8,
         f"{effects} kinds, {events} moments in {dur:.0f} s", "add an effect on key words (surprise, idea, joy)")
    pause = sum(v["pause"][1] - v["pause"][0] for v in voice if v.get("pause"))
    if any(s_.get("interaction") for s_ in story.get("scenes", [])) and pause:
        item("the child gets a turn", 1.5 <= pause <= 6, 8, f"{pause:.1f} s of thinking time", "add one question with a short pause")
    else:  # v4.8: no quiz; a surprise in the middle is what keeps a child watching to the end
        bts = [s_.get("beat") for s_ in story.get("scenes", [])]
        k_ = next((i for i, b_ in enumerate(bts) if b_ in ("turn", "twist")), None)
        at = times[k_][0] / max(dur, 1) if k_ is not None and k_ < len(times) else None
        item("a surprise keeps them watching", at is not None and .3 <= at <= .8, 8,
             f"the turn comes at {at:.0%} of the video" if at is not None else "no turn or twist scene",
             "put a surprise (things get worse, or a new helper) in the middle of the story")
    item("no dead air", _dead_air(voice) <= 1.2, 6, f"longest quiet moment {_dead_air(voice)} s",
         "trim silences between lines")
    item("length kids finish", 25 <= dur <= 80, 8, f"{dur:.0f} s", "aim for 60-75 seconds")
    item("different from the last videos", var["same_format_as_last_2"] < 2 and var["same_places_in_last_3"] < 3
         and var["same_question_type_as_last_2"] < 2, 6,
         f"format repeats {var['same_format_as_last_2']}/2, places repeat {var['same_places_in_last_3']}/3",
         "change the format, the places or the question type (YouTube does not pay for template videos)")
    item("varied movement", var["actions_used"] >= 5, 6, f"{var['actions_used']} different actions",
         "give characters more different actions")
    shots = stats.get("shots") or []
    if shots:
        tight = sum(1 for x in shots if x != "wide") / len(shots)
        item("camera shots vary", len(set(shots)) >= 2 and .2 <= tight <= .8, 6,
             f"{', '.join(f'{shots.count(x)} {x}' for x in ('wide', 'medium', 'close') if x in shots)}",
             "mix wide, medium and close shots (give characters feelings in their lines)")
    # v4.7: the story itself, not only the pictures (the pond video moved well but its story did not hang together)
    from .writer import logic_problems
    gaps = logic_problems(story)
    item("story hangs together", not gaps, 12, "; ".join(gaps[:2]) or "each scene follows from the one before",
         "link the scenes by cause, show the lesson in the hero's choice, never give the answer away")
    beats = [s_.get("beat") for s_ in story.get("scenes", [])]
    p_at = times[beats.index("problem")][0] if "problem" in beats and len(times) > beats.index("problem") else None
    item("the problem starts early", p_at is not None and p_at <= 9, 6,
         f"problem starts at {p_at:.1f} s" if p_at is not None else "no problem scene",
         "show what the hero wants or what went wrong within the first 8 seconds")
    if story.get("age_band") == "3-5" and scene_len:
        avg = sum(scene_len) / len(scene_len)
        item("calm pace for little ones", avg >= 3.8, 6, f"average scene {avg:.1f} s",
             "for ages 3-5, give each scene a little longer (fast cutting tires young children)")
    mps = m.get("motion_per_second") or []
    slow = longest = 0
    for v in mps:
        slow = slow + 1 if v < .9 else 0
        longest = max(longest, slow)
    item("no slow stretch", longest <= 2, 8, f"longest slow stretch {longest} s",
         "add an action, an effect or a camera move in the slow part")
    score = round(100 * sum(i["points"] for i in items) / sum(i["of"] for i in items))
    verdict = "ready" if score >= 80 else ("check it" if score >= 65 else "needs fixing")
    return {"score": score, "verdict": verdict, "items": items, "measured": {k: v for k, v in m.items()
                                                                             if k != "motion_per_second"},
            "motion_per_second": m.get("motion_per_second", []), "variety": var}


def fingerprint(story: dict) -> dict:
    """What the next video's variety check compares against."""
    return {"format": story.get("format"), "places": [p.get("look") for p in story.get("places", [])],
            "questions": [(s.get("interaction") or {}).get("type") for s in story.get("scenes", []) if s.get("interaction")],
            "cast": [c["id"] for c in story.get("cast", [])]}


def save(folder: Path, result: dict):
    (Path(folder) / "judge.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
