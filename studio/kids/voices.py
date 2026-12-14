"""Voices for kids' stories: every character speaks with its own edge-tts voice (free, unlimited), a warm
storyteller narrates, and question scenes leave the child time to answer before the answer is said."""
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


def scene_audio(cfg: dict, story: dict, k: int, scene: dict, folder: Path, mock: bool) -> dict:
    """scene_XX.wav = lead-in + line + (thinking pause + answer) + gap. Returns timings."""
    rc, band = cfg.get("render", {}), cfg.get("channel", {}).get("age_band", "4-8")
    lead, gap = 0.18, float(rc.get("scene_gap", 0.28))
    v = voice_for(cfg, story, scene["speaker"])
    line = tts.speak_scene(_tts_cfg(v, band), scene["line"], folder / f"line_{k:02d}.wav", mock=mock,
                           delivery=DELIVERY.get(scene.get("mood"), ""))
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
    if it:
        pause = float(rc.get("interaction_pause", 2.2)) + (0.6 if it["type"] in ("count", "repeat", "sound") else 0)
        sil_p = folder / f"sil_{k:02d}_p.wav"
        _silence(sil_p, pause)
        parts.append(sil_p)
        info["pause"] = [t, t + pause]
        t += pause
        if it.get("reveal"):
            nv = voice_for(cfg, story, "narrator")
            rv = tts.speak_scene(_tts_cfg(nv, band), it["reveal"], folder / f"reveal_{k:02d}.wav", mock=mock,
                                 delivery="energetic")
            words += [{**w, "start": w["start"] + t, "end": w["end"] + t, "who": "narrator"} for w in rv["words"]]
            parts.append(Path(rv["path"]))
            info["reveal"] = [t, t + rv["duration"]]
            t += rv["duration"]
    sil_b = folder / f"sil_{k:02d}_b.wav"
    _silence(sil_b, gap)
    parts.append(sil_b)
    t += gap
    out = folder / f"scene_{k:02d}.wav"
    _concat(parts, out)
    for p in (sil_a, sil_b, folder / f"sil_{k:02d}_p.wav"):
        p.unlink(missing_ok=True)
    return {"path": str(out), "duration": tts.probe_duration(out), "words": words, **info, "speaker": scene["speaker"]}


def narrate(cfg: dict, story: dict, folder: Path, mock: bool = False, log=print) -> list[dict]:
    folder.mkdir(parents=True, exist_ok=True)
    cache = folder / "voices.json"
    sig = json.dumps([[s["speaker"], s["line"], (s.get("interaction") or {}).get("reveal")] for s in story["scenes"]],
                     ensure_ascii=False)
    if cache.exists():
        data = json.loads(cache.read_text(encoding="utf-8"))
        if data.get("sig") == sig and all(Path(x["path"]).exists() for x in data["scenes"]):
            return data["scenes"]
    log("Recording the voices...")
    with ThreadPoolExecutor(max_workers=4) as ex:
        res = list(ex.map(lambda ks: scene_audio(cfg, story, ks[0], ks[1], folder, mock), enumerate(story["scenes"])))
    cache.write_text(json.dumps({"sig": sig, "scenes": res}, ensure_ascii=False), encoding="utf-8")
    return res
