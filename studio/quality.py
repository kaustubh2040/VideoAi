"""Automatic checks on the finished video before it can be approved or uploaded."""
import json
import re
import subprocess
from pathlib import Path


def _probe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                         capture_output=True, text=True)
    return json.loads(out.stdout or "{}")


def _loudness(path: Path) -> float | None:
    p = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", p.stderr)
    return float(m[-1]) if m else None


def _black_seconds(path: Path) -> float:
    p = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-vf", "blackdetect=d=0.4:pix_th=0.08",
                        "-an", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return sum(float(x) for x in re.findall(r"black_duration:([\d.]+)", p.stderr))


def _silence_seconds(path: Path) -> float:
    p = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-vn", "-af", "silencedetect=n=-35dB:d=0.45",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return sum(float(x) for x in re.findall(r"silence_duration: ([\d.]+)", p.stderr))


def ad_safety_check(plan: dict) -> dict:
    """v3.9: gore or profanity in the script, images or title blocks; an editor rating of 'limited' warns."""
    from .youtube_ready import ad_safety_problems
    probs = ad_safety_problems(plan)
    rating = str((plan.get("_review") or {}).get("ad_safety") or "full")
    if probs or rating == "none":
        return {"check": "ad safety", "ok": False, "blocking": True,
                "detail": probs[0] if probs else "editor rated it unsuitable for ads"}
    if rating == "limited":
        return {"check": "ad safety", "ok": False, "blocking": False,
                "detail": "editor rated it 'limited ads': soften the flagged lines before upload"}
    return {"check": "ad safety", "ok": True, "blocking": True, "detail": "no gore, profanity or blame found"}


def edit_score(scene_meta: list[dict], fx: dict | None = None, styles: list[str] | None = None,
               pace: str = "fast") -> dict:
    """v4.3: how lively and well edited the picture is, 0-10 (the old "editor score" rated the script).

    Built from what a Shorts editor checks: how often the shot changes, the longest hold, how varied
    the camera moves are, explanatory effects and assets on the spoken words, push-ins on the turns
    of the story, sound on every visual change, transitions, and graphics that never cover a face."""
    fx = fx or {}
    shots, motions = [], set()
    for m in scene_meta:
        if m.get("shots"):
            for s in m["shots"]:
                shots.append(float(s.get("seconds", 0) or 0))
                if s.get("motion"):
                    motions.add(s["motion"])
        elif m.get("seconds"):
            shots.append(float(m["seconds"]))
        if m.get("motion"):
            motions.add(m["motion"])
    shots = [x for x in shots if x > 0]
    avg = sum(shots) / len(shots) if shots else 99.0
    longest = max(shots, default=99.0)
    shown = fx.get("shown") or []
    assets = [x for x in shown if x.get("group") == "asset"]
    moves = fx.get("moves") or []
    cues = fx.get("cues") or []
    covering = [g for g in fx.get("graphics") or [] if g.get("covers_face")]
    calm = str(pace).lower() == "calm"  # v5.2: a picture holds for its sentence (3-5 s) on purpose
    parts = {
        "shot length": ((3.0 if avg <= 4.6 else 2.2 if avg <= 5.4 else 1.0 if avg <= 6.5 else 0.0) if calm else
                        (3.0 if avg <= 2.6 else 2.2 if avg <= 3.2 else 1.2 if avg <= 4.2 else 0.0)),
        "longest hold": ((1.0 if longest <= 7.0 else 0.5 if longest <= 8.5 else 0.0) if calm else
                         (1.0 if longest <= 4.5 else 0.5 if longest <= 6.0 else 0.0)),
        "camera variety": 1.0 if len(motions) >= 4 else 0.6 if len(motions) >= 3 else 0.2 if motions else 0.0,
        "effects": 2.0 if len(shown) >= 5 else 1.4 if len(shown) >= 3 else 0.6 if shown else 0.0,
        "assets": 1.0 if len(assets) >= 3 else 0.5 if assets else 0.0,
        "edit moves": 0.5 if len(moves) >= 2 else 0.3 if moves else 0.0,
        "sound on changes": 0.5 if len(cues) >= 8 else 0.25 if cues else 0.0,
        "transitions": 0.5 if len({x for x in (styles or []) if x != "cut"}) >= 2 else 0.25 if styles else 0.0,
        "base": 0.5,
    }
    score = sum(parts.values()) - 1.0 * len(covering)
    score = round(max(0.0, min(10.0, score)), 1)
    detail = (f"{score}/10: {len(shots)} shots, {avg:.1f}s average, longest {longest:.1f}s, "
              f"{len(motions)} camera moves, {len(shown)} effects ({len(assets)} assets), {len(moves)} push-ins"
              + (f", {len(covering)} graphic(s) on a face" if covering else ""))
    return {"score": score, "parts": parts, "shots": len(shots), "average_shot": round(avg, 2),
            "longest_shot": round(longest, 2), "detail": detail}


def check_video(path: Path, plan: dict, cfg: dict, scene_meta: list[dict], *, edit: dict | None = None) -> dict:
    qc, rc = cfg["quality"], cfg["render"]
    info = _probe(path)
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), {})
    dur = float(info.get("format", {}).get("duration", 0))
    checks = []

    def add(name, ok, detail, blocking=True):
        checks.append({"check": name, "ok": bool(ok), "detail": detail, "blocking": blocking})

    add("resolution", (v.get("width"), v.get("height")) == (rc["width"], rc["height"]),
        f"{v.get('width')}x{v.get('height')}")
    # The MP4 format can report 45 seconds even when its picture ends at 9.47s.
    # This is mandatory because such a file freezes visually while audio continues.
    video_duration = float(v.get("duration", 0) or 0)
    audio_duration = float(a.get("duration", 0) or 0)
    try:
        avg_fps = v.get("avg_frame_rate", "0/0")
        num, den = (float(x) for x in avg_fps.split("/"))
        frame_rate = num / den if den else 0
    except (ValueError, ZeroDivisionError, AttributeError):
        frame_rate = 0
    frame_count = int(v.get("nb_frames", 0) or 0)
    if not video_duration and frame_count and frame_rate:
        video_duration = frame_count / frame_rate
    tolerance = max(0.35, 4 / frame_rate) if frame_rate else 0.35
    video_complete = video_duration > 0 and abs(video_duration - dur) <= tolerance and (
        not audio_duration or abs(video_duration - audio_duration) <= tolerance)
    add("complete video track", video_complete,
        f"picture {video_duration:.2f}s; audio {audio_duration:.2f}s; container {dur:.2f}s; "
        f"frames {frame_count or 'unknown'}")
    add("duration", qc["min_seconds"] <= dur <= qc["max_seconds"] + 0.5, f"{dur:.1f}s (target {qc['min_seconds']}-{qc['max_seconds']})")
    add("audio present", bool(a), a.get("codec_name", "none"))
    lufs = _loudness(path)
    add("loudness", lufs is not None and -17 <= lufs <= -11, f"{lufs} LUFS (target {rc.get('target_lufs', -14)})", blocking=False)
    black = _black_seconds(path)
    add("no black frames", black < 0.5, f"{black:.1f}s black")
    dead = _silence_seconds(path)
    add("no dead air", dead < 1.5, f"{dead:.1f}s of pauses longer than 0.45s", blocking=False)
    longest = max((m.get("seconds", 0) for m in scene_meta), default=0)
    pace = str(cfg.get("shots", {}).get("pace", "calm")).lower()
    # v5.0: 3.2 s for the fast pace; v5.2 calm pace: a picture holds for its sentence, so 6.5 s
    hold = float(cfg.get("shots", {}).get("max_hold", 6.5 if pace == "calm" else 3.2))
    if pace == "calm":
        hold = max(hold, 6.5)
    add("visual pace", longest <= hold, f"longest single framing on screen {longest:.1f}s (aim {hold:g}s)",
        blocking=False)
    words = sum(len(s.get("narration", "").split()) for s in plan.get("scenes", []))
    wps = words / dur if dur else 0
    add("narration pace", 1.8 <= wps <= 3.6, f"{wps:.2f} words/sec", blocking=False)
    title = plan.get("title", "")
    add("title length", 0 < len(title) <= 70, f"{len(title)} chars", blocking=False)
    bad_imgs = [m for m in scene_meta if any(not i.startswith("vision-unverified:")
                                               for i in m.get("issues", []))]
    unchecked = [m for m in scene_meta if any(i.startswith("vision-unverified:")
                                               for i in m.get("issues", []))]
    add("scene images clean", not bad_imgs,
        f"{len(bad_imgs)} scene(s) with visual defects (see scene metadata)", blocking=True)
    add("vision screening available", not unchecked,
        f"{len(unchecked)} scene(s) not verified by AI; check manually", blocking=False)
    review = plan.get("_review", {})
    # v4.3: this number rates the SCRIPT (the AI editor's review), so it is named that way now
    add("script score", float(review.get("score", 0) or 0) >= qc.get("min_plan_score", 7.5),
        f"{review.get('score')}/10", blocking=False)
    es = edit_score(scene_meta, (edit or {}).get("fx"), (edit or {}).get("styles"), pace=pace)
    add("edit score", es["score"] >= qc.get("min_edit_score", 7.0), es["detail"], blocking=False)
    add("accuracy risk", review.get("accuracy_risk") != "high", str(review.get("accuracy_risk")))
    # v4.4 viral structure (warnings: they explain a weak result, they never block a video)
    from . import viral
    scenes_p = plan.get("scenes") or []
    if scenes_p:
        first = viral._first_sentence(scenes_p[0].get("narration", ""))
        add("hook in first second", len(first.split()) <= 12, f"first sentence {len(first.split())} words",
            blocking=False)
        add("loop ending", viral.loops_back(plan) and not viral.CTA.search(scenes_p[-1].get("narration", "")),
            "last line echoes the hook" if viral.loops_back(plan) else "last line does not echo the hook",
            blocking=False)
    add("fact research", plan.get("_research", {}).get("grounded", False),
        "grounded with search sources" if plan.get("_research", {}).get("grounded") else
        "not grounded: check facts by hand before publishing", blocking=False)
    fc = plan.get("_fact_check")
    if fc is not None:
        from .planner import fact_problems
        probs = fact_problems(fc)
        add("fact check", not probs and not fc.get("skipped"),
            "all claims supported or framed as legend" if not probs and not fc.get("skipped")
            else ("skipped: verify by hand" if fc.get("skipped") else f"{len(probs)} claim(s) still questionable"),
            blocking=bool(probs))
    checks.append(ad_safety_check(plan))
    passed = all(c["ok"] for c in checks if c["blocking"])
    return {"passed": passed, "duration": dur, "checks": checks, "edit": es}
