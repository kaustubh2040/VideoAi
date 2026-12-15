"""Voices for kids' stories. v4.8: one natural Gemini storyteller tells the whole story (about 10 free a day);
when it is not available every character speaks with its own edge-tts voice (free, unlimited). When the quiz is
on, question scenes leave the child time to answer before the answer is said."""
from __future__ import annotations

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .. import tts

DELIVERY = {"happy": "energetic", "excited": "energetic", "funny": "energetic", "proud": "energetic",
            "brave": "energetic", "curious": "curious", "surprised": "curious", "calm": "calm", "sleepy": "calm",
            "sad": "somber"}


PITCH_RANGE = (-30, 50)  # v4.7: beyond this edge-tts voices start to sound robotic and buzzy
SHARED_STEP = [(0, 0), (14, 6), (-12, -5)]  # (pitch Hz, rate %) for the 1st, 2nd and 3rd character on one preset


def _hz(v) -> int:
    try:
        return int(round(float(str(v).replace("Hz", "").replace("+", ""))))
    except ValueError:
        return 0


def voice_for(cfg: dict, story: dict, speaker: str) -> dict:
    presets = cfg.get("voices", {})
    if speaker == "narrator":
        return presets.get("narrator", {"voice": "hi-IN-SwaraNeural", "rate": "-6%", "pitch": "+0Hz"})
    cast = story.get("cast", [])
    c = next((c for c in cast if c["id"] == speaker), None)
    preset = (c or {}).get("voice", "child")
    v = dict(presets.get(preset, presets.get("child", {"voice": "hi-IN-SwaraNeural"})))
    # v4.7: two characters on the same preset used to sound identical; each gets its own small shift
    same = [x["id"] for x in cast if x.get("voice", "child") == preset and x.get("kind") != "object"]
    dp, dr = SHARED_STEP[same.index(speaker) % len(SHARED_STEP)] if speaker in same else (0, 0)
    base = _hz(v.get("pitch", "+0Hz"))
    if not PITCH_RANGE[0] <= base + dp <= PITCH_RANGE[1]:
        dp = -dp  # near the edge, shift the other way so the two voices still differ
    pitch = max(PITCH_RANGE[0], min(PITCH_RANGE[1], base + dp))
    v["pitch"] = f"{pitch:+d}Hz"
    if dr:
        v["rate"] = f"{tts._num(v.get('rate', '+0%')) + dr:+d}%"
    return v


def _tts_cfg(v: dict, story_band: str) -> dict:
    rate = tts._num(v.get("rate", "+0%"))
    rate += {"3-5": -10, "7-12": 6}.get(story_band, 0)  # toddlers hear slower speech, older kids a bit faster
    return {"channel": {"voice": v.get("voice", "hi-IN-SwaraNeural"), "voice_rate": f"{rate:+d}%",
                        "voice_pitch": v.get("pitch", "+0Hz"), "vary_delivery": True},
            "voice": {"expressive_phrasing": True}, "render": {"scene_gap_seconds": 0.0}}


def _silence(out: Path, secs: float):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t",
                    f"{max(0.02, secs):.3f}", str(out)], check=True)


def _concat(parts: list[Path], out: Path):
    lst = out.with_suffix(".txt")
    lst.write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in parts), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-ar", "48000", "-ac", "2",
                    "-c:a", "pcm_s16le", str(out)], check=True)
    lst.unlink(missing_ok=True)


def _quiz_on(cfg: dict) -> bool:
    return bool(cfg.get("story", {}).get("quiz", False))


def scene_audio(cfg: dict, story: dict, k: int, scene: dict, folder: Path, mock: bool) -> dict:
    """scene_XX.wav = lead-in + line + (thinking pause + answer) + gap, each character with its own edge voice."""
    band = cfg.get("channel", {}).get("age_band", "4-8")
    v = voice_for(cfg, story, scene["speaker"])
    line = tts.speak_scene(_tts_cfg(v, band), scene["line"], folder / f"line_{k:02d}.wav", mock=mock,
                           delivery=DELIVERY.get(scene.get("mood"), ""))
    reveal = None
    it = scene.get("interaction") or {}
    if it.get("reveal") and _quiz_on(cfg):
        nv = voice_for(cfg, story, "narrator")
        reveal = tts.speak_scene(_tts_cfg(nv, band), it["reveal"], folder / f"reveal_{k:02d}.wav", mock=mock,
                                 delivery="energetic")
    return _build(cfg, k, scene, folder, line, reveal)


def _build(cfg: dict, k: int, scene: dict, folder: Path, line: dict, reveal: dict | None) -> dict:
    """Join one scene's recorded parts with its silences and return the timings the animation and captions use."""
    rc = cfg.get("render", {})
    lead, gap = 0.18, float(rc.get("scene_gap", 0.28))
    parts, t = [], 0.0
    sil_a = folder / f"sil_{k:02d}_a.wav"
    _silence(sil_a, lead)
    parts.append(sil_a)
    t += lead
    words = [{**w, "start": w["start"] + t, "end": w["end"] + t, "who": scene["speaker"]} for w in line["words"]]
    parts.append(Path(line["path"]))
    t += line["duration"]
    info = {"line_start": lead, "line_end": t, "pause": None, "reveal": None}
    it = scene.get("interaction")
    if it and _quiz_on(cfg):
        pause = float(rc.get("interaction_pause", 2.2)) + (0.6 if it["type"] in ("count", "repeat", "sound") else 0)
        sil_p = folder / f"sil_{k:02d}_p.wav"
        _silence(sil_p, pause)
        parts.append(sil_p)
        info["pause"] = [t, t + pause]
        t += pause
        if reveal:
            words += [{**w, "start": w["start"] + t, "end": w["end"] + t, "who": "narrator"} for w in reveal["words"]]
            parts.append(Path(reveal["path"]))
            info["reveal"] = [t, t + reveal["duration"]]
            t += reveal["duration"]
    sil_b = folder / f"sil_{k:02d}_b.wav"
    _silence(sil_b, gap)
    parts.append(sil_b)
    t += gap
    out = folder / f"scene_{k:02d}.wav"
    _concat(parts, out)
    for p in (sil_a, sil_b, folder / f"sil_{k:02d}_p.wav"):
        p.unlink(missing_ok=True)
    return {"path": str(out), "duration": tts.probe_duration(out), "words": words, **info, "speaker": scene["speaker"]}


# v4.8: one real storyteller for the whole story. edge-tts reads each line on its own, so a story sounded like
# separate robot lines; Gemini TTS hears the whole story at once and tells it like a person, with breath,
# feeling and small voice changes for each character.
STORYTELLER_STYLE = (
    "You are a much-loved Hindi storyteller, like a warm young aunt telling a story to children sitting around "
    "her at night. Speak natural, everyday spoken Hindi exactly as a real person talks, never robotic, never "
    "flat, never sing-song and never like a news reader. Smile while you speak. Let your voice live the story: "
    "lower and slower when something is about to happen, a small excited lift in action, a soft breath before a "
    "surprise, real joy at the happy ending. When a character speaks, change your voice a little for them, "
    "the way a parent does (a tiny animal a bit higher and quicker, a big animal deeper and slower, an elder "
    "gentle and slow), but stay the same storyteller. Questions to the child must sound truly curious. Do not "
    "rush: leave a clear pause between lines.")


def storyteller_cfg(cfg: dict) -> dict | None:
    """Settings for tts.gemini_narration, or None when the edge voices are chosen."""
    v = cfg.get("voices", {})
    if str(v.get("engine", "edge")).lower() != "gemini":
        return None
    return {"channel": {"language": cfg.get("channel", {}).get("language", "Hindi")},
            "voice": {"engine": "gemini", "gemini_tts_model": v.get("gemini_model", "gemini-3.8-flash-tts"),
                      "gemini_tts_voice": v.get("storyteller", "Sulafat"),
                      "gemini_tts_style": v.get("storyteller_style") or STORYTELLER_STYLE},
            "render": {"scene_gap_seconds": 0.0}, "llm": cfg.get("llm", {})}


def segments(cfg: dict, story: dict) -> list[dict]:
    """What the storyteller reads, in order: every line, and the answer after a question when the quiz is on."""
    segs = []
    for k, s in enumerate(story["scenes"]):
        mood = s.get("mood")
        segs.append({"k": k, "part": "line", "narration": s["line"],
                     "delivery": "dramatic" if mood in ("surprised", "brave") else ""})
        it = s.get("interaction") or {}
        if it.get("reveal") and _quiz_on(cfg):
            segs.append({"k": k, "part": "reveal", "narration": it["reveal"], "delivery": "reveal"})
    return segs


def gemini_story(cfg: dict, story: dict, folder: Path, log=print) -> list[dict] | None:
    """The whole story in one storyteller recording, cut back into scenes. None = use the edge voices."""
    tc = storyteller_cfg(cfg)
    if not tc:
        return None
    segs = segments(cfg, story)
    work = folder / "storyteller"
    (work / "audio").mkdir(parents=True, exist_ok=True)
    res = tts.gemini_narration(tc, segs, work, log)
    if not res or len(res) != len(segs):
        return None
    got: dict[tuple, dict] = {}
    for sg, r in zip(segs, res):
        got[(sg["k"], sg["part"])] = {"path": str(r["path"]), "duration": float(r["duration"]), "words": r["words"]}
    return [_build(cfg, k, sc, folder, got[(k, "line")], got.get((k, "reveal")))
            for k, sc in enumerate(story["scenes"])]


def narrate(cfg: dict, story: dict, folder: Path, mock: bool = False, log=print) -> list[dict]:
    folder.mkdir(parents=True, exist_ok=True)
    cache = folder / "voices.json"
    engine = "gemini" if storyteller_cfg(cfg) and not mock else "edge"
    sig = json.dumps([engine, _quiz_on(cfg)] + [[s["speaker"], s["line"], (s.get("interaction") or {}).get("reveal")]
                                                for s in story["scenes"]], ensure_ascii=False)
    if cache.exists():
        data = json.loads(cache.read_text(encoding="utf-8"))
        if data.get("sig") == sig and all(Path(x["path"]).exists() for x in data["scenes"]):
            return data["scenes"]
    res = None
    if engine == "gemini":
        log("Recording the storyteller (one natural voice for the whole story)...")
        res = gemini_story(cfg, story, folder, log)
        if res:
            for r in res:
                r["engine"] = "gemini"
        else:
            log("  · storyteller voice not available now, using a voice for each character instead")
            sig = sig.replace('["gemini"', '["edge"', 1)
    if not res:
        log("Recording the voices...")
        with ThreadPoolExecutor(max_workers=4) as ex:
            res = list(ex.map(lambda ks: scene_audio(cfg, story, ks[0], ks[1], folder, mock),
                              enumerate(story["scenes"])))
    cache.write_text(json.dumps({"sig": sig, "scenes": res}, ensure_ascii=False), encoding="utf-8")
    return res
