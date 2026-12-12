"""Narration that sounds like a person telling a story.

Two free engines:
- "gemini": Gemini TTS (free tier: about 10 requests a day, so ONE request narrates a whole video).
  Directed like a voice actor: real question intonation, suspense pauses, stressed names and numbers.
  The audio is split back into scenes at the pauses; captions are timed to the speech.
- "edge" (default fallback, unlimited): Microsoft Edge neural voices, synthesised phrase by phrase so
  questions get a rising, slower delivery, exclamations more energy, and commas, full stops, question marks
  and "..." get natural pauses. Exact word timings for captions.
"""
import asyncio
import base64
import json
import re
import subprocess
import time
from pathlib import Path

import requests

from .config import secret

QUESTION_WORDS = ("क्या", "क्यों", "कैसे", "कौन", "कब", "कहाँ", "कहां", "किसने", "किस", "कितने", "कितना", "कितनी",
                  "काय", "का ", "कसे", "कसा", "कोण", "कधी", "कुठे", "किती",
                  "who", "what", "why", "how", "when", "where", "which")

DELIVERY = {  # (rate offset %, pitch Hz)
    "calm": (-4, -2), "curious": (0, 1), "tense": (3, -1), "dramatic": (-3, -4),
    "reveal": (-7, -3), "energetic": (7, 1), "somber": (-8, -5),
}

PAUSES = {",": 0.14, "،": 0.14, ";": 0.2, "—": 0.22, ":": 0.2, ".": 0.32, "।": 0.32,
          "!": 0.32, "?": 0.4, "…": 0.55}


# ---------------------------------------------------------------- helpers
def probe_duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True)
    return float(out.stdout.strip())


def _ff(args):
    p = subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, args)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if p.returncode:
        raise RuntimeError("FFmpeg failed: " + p.stderr[-1500:])


def even_word_timings(text: str, total: float, start: float = 0.05) -> list[dict]:
    toks = text.split()
    if not toks:
        return []
    weights = [len(t) + 2 for t in toks]
    scale = max(0.05, total - start - 0.1) / sum(weights)
    t, words = start, []
    for tok, wgt in zip(toks, weights):
        words.append({"text": tok, "start": t, "end": t + wgt * scale})
        t += wgt * scale
    return words


def silences(path: Path, noise_db=-38, min_dur=0.25) -> list[tuple[float, float]]:
    p = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", f"silencedetect=n={noise_db}dB:d={min_dur}",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", p.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", p.stderr)]
    return list(zip(starts, ends))


def speech_timed_words(text: str, dur: float, gaps: list[tuple[float, float]]) -> list[dict]:
    """Spread words over the time that actually has speech (pauses excluded)."""
    gaps = sorted((max(0, a), min(dur, b)) for a, b in gaps if b > a)
    speech, t = [], 0.0
    for a, b in gaps:
        if a > t:
            speech.append((t, a))
        t = max(t, b)
    if t < dur:
        speech.append((t, dur))
    total_speech = sum(b - a for a, b in speech) or dur
    toks = text.split()
    if not toks:
        return []
    weights = [len(x) + 2 for x in toks]
    unit = total_speech / sum(weights)

    def to_real(s):
        for a, b in speech:
            if s <= b - a:
                return a + s
            s -= b - a
        return dur

    words, acc = [], 0.0
    for tok, w in zip(toks, weights):
        words.append({"text": tok, "start": to_real(acc + 0.01), "end": to_real(acc + w * unit)})
        acc += w * unit
    return words


def tighten(raw: Path, words: list[dict], out: Path, tail: float = 0.12) -> dict:
    """Cut leading/trailing silence, keep a short breath, shift word timings."""
    dur = probe_duration(raw)
    if words:
        lead = max(0.0, words[0]["start"] - 0.04)
        end = min(dur, words[-1]["end"] + 0.10)
    else:
        lead, end = 0.0, dur
    if end - lead < 0.3:
        lead, end = 0.0, dur
    af = (f"atrim=start={lead:.3f}:end={end:.3f},asetpts=PTS-STARTPTS,"
          f"afade=t=in:d=0.02,afade=t=out:st={max(0, end - lead - 0.04):.3f}:d=0.04,apad=pad_dur={tail}")
    _ff(["-i", raw, "-af", af, "-ar", "48000", "-ac", "2", out])
    new_words = [{"text": w["text"], "start": max(0.0, w["start"] - lead), "end": max(0.0, w["end"] - lead)}
                 for w in words]
    return {"path": out, "duration": probe_duration(out), "words": new_words, "trimmed": round(dur - (end - lead), 2)}


def _num(s, default=0):
    try:
        return int(re.sub(r"[^-\d]", "", s or "") or default)
    except ValueError:
        return default


# ---------------------------------------------------------------- phrase prosody (edge)
def split_phrases(text: str) -> list[dict]:
    """Split a sentence at punctuation; tag questions/exclamations/suspense and the pause after each."""
    text = text.replace("...", "…")
    parts = re.findall(r"[^,،;:—?!।.…]+[,،;:—?!।.…]*", text)
    out = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        end = p[-1] if p[-1] in PAUSES else ""
        kind = "statement"
        if end == "?" or (p.lower().startswith(QUESTION_WORDS) and end in ("", ",") and "?" in text):
            kind = "question"
        elif end == "!":
            kind = "exclaim"
        elif end == "…":
            kind = "suspense"
        out.append({"text": p, "kind": kind, "pause": PAUSES.get(end, 0.0)})
    merged = []  # a one-word fragment on its own sounds choppy: glue it to the previous phrase
    for ph in out:
        if merged and len(ph["text"].split()) <= 1 and ph["kind"] == "statement":
            merged[-1]["text"] += " " + ph["text"]
            merged[-1]["pause"] = ph["pause"]
        else:
            merged.append(ph)
    return merged or [{"text": text, "kind": "statement", "pause": 0.0}]


KIND_ADJUST = {"question": (-4, 6, "+8%"), "exclaim": (3, 3, "+10%"), "suspense": (-9, -2, "+0%"),
               "statement": (0, 0, "+0%")}


async def _speak(text, voice, rate, pitch, out: Path, volume="+0%"):
    import edge_tts
    words = []
    comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, volume=volume, boundary="WordBoundary")
    with open(out, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append({"text": chunk["text"], "start": chunk["offset"] / 1e7,
                              "end": (chunk["offset"] + chunk["duration"]) / 1e7})
    return words


def concat_with_pauses(parts: list[tuple[Path, float]], out: Path):
    args, graph = [], []
    for i, (p, pause) in enumerate(parts):
        args += ["-i", p]
        graph.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,apad=pad_dur={pause:.3f}[p{i}]")
    graph.append("".join(f"[p{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[o]")
    _ff([*args, "-filter_complex", ";".join(graph), "-map", "[o]", out])


def edge_scene(cfg, text: str, out: Path, delivery: str) -> dict:
    ch = cfg["channel"]
    voice = ch.get("voice", "hi-IN-MadhurNeural")
    base_r, base_p = _num(ch.get("voice_rate", "+0%")), _num(ch.get("voice_pitch", "+0Hz"))
    dr, dp = DELIVERY.get((delivery or "").lower(), (0, 0)) if ch.get("vary_delivery", True) else (0, 0)
    expressive = cfg.get("voice", {}).get("expressive_phrasing", True)
    phrases = split_phrases(text) if expressive else [{"text": text, "kind": "statement", "pause": 0.0}]
    gap = float(cfg.get("render", {}).get("scene_gap_seconds", 0.12))
    parts, words, t = [], [], 0.0
    for k, ph in enumerate(phrases):
        kr, kp, vol = KIND_ADJUST[ph["kind"]]
        raw = out.with_name(f"{out.stem}_p{k}.raw.mp3")
        clean = out.with_name(f"{out.stem}_p{k}.wav")
        w = asyncio.run(_speak(ph["text"], voice, f"{base_r + dr + kr:+d}%", f"{base_p + dp + kp:+d}Hz", raw, vol))
        if not w:
            w = even_word_timings(ph["text"], probe_duration(raw))
        res = tighten(raw, w, clean, tail=0.0)
        raw.unlink(missing_ok=True)
        pause = ph["pause"] if k < len(phrases) - 1 else gap
        parts.append((clean, pause))
        words += [{"text": x["text"], "start": x["start"] + t, "end": x["end"] + t} for x in res["words"]]
        t += res["duration"] + pause
    if len(parts) == 1:
        _ff(["-i", parts[0][0], "-af", f"apad=pad_dur={parts[0][1]:.3f}", "-ar", "48000", "-ac", "2", out])
    else:
        concat_with_pauses(parts, out)
    for p, _ in parts:
        p.unlink(missing_ok=True)
    return {"path": out, "duration": probe_duration(out), "words": words, "trimmed": 0, "engine": "edge"}


def speak_scene(cfg, text: str, out: Path, mock=False, delivery: str = "") -> dict:
    """One scene with edge-tts (cached, so a crashed run resumes without re-synthesising)."""
    out = out.with_suffix(".wav")
    cache = out.with_suffix(".json")
    if out.exists() and cache.exists():
        data = json.loads(cache.read_text(encoding="utf-8"))
        if data.get("text") == text:
            return {**data, "path": out}
    if mock:
        raw = out.with_suffix(".raw.mp3")
        dur = max(2.5, len(text.split()) / 2.6)
        _ff(["-f", "lavfi", "-i", f"sine=frequency=220:duration={dur + 1.6}", "-af", "volume=0.05", raw])
        words = [{"text": w["text"], "start": w["start"] + 0.8, "end": w["end"] + 0.8}
                 for w in even_word_timings(text, dur)]
        res = tighten(raw, words, out, float(cfg.get("render", {}).get("scene_gap_seconds", 0.12)))
        raw.unlink(missing_ok=True)
    else:
        last = None
        for attempt in range(3):
            try:
                res = edge_scene(cfg, text, out, delivery)
                break
            except Exception as e:
                last = e
                time.sleep(4 * (attempt + 1))
        else:
            raise RuntimeError(f"edge-tts failed (internet needed): {last}")
    cache.write_text(json.dumps({**res, "path": str(out), "text": text}, ensure_ascii=False), encoding="utf-8")
    return res


# ---------------------------------------------------------------- Gemini TTS (whole script, one request)
def _find_audio(obj):
    if isinstance(obj, dict):
        mt = str(obj.get("mime_type") or obj.get("mimeType") or "")
        if obj.get("data") and (mt.startswith("audio") or obj.get("type") == "audio"):
            return obj["data"], mt
        for v in obj.values():
            r = _find_audio(v)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find_audio(v)
            if r:
                return r
    return None


GEMINI_STYLE = ("Speak as a warm, gripping {lang} documentary storyteller, like a popular history narrator talking to "
                "a friend. Sound human and natural, never robotic or over-acted. Questions must rise and sound "
                "genuinely curious. Build suspense with short pauses before a reveal, stress names, dates and numbers, "
                "speed up slightly in action, slow down and soften for sad or solemn moments. Leave a clear pause "
                "between lines.")


def gemini_narration(cfg, scenes: list[dict], folder: Path, log=print) -> list[dict] | None:
    vc = cfg.get("voice", {})
    key = secret("GEMINI_API_KEY")
    if not key:
        return None
    lang = cfg["channel"].get("language", "Hindi")
    lines = []
    for s in scenes:
        t = s["narration"].strip()
        if (s.get("delivery") or "") in ("reveal", "dramatic"):
            t = "<short pause> " + t
        lines.append(t)
    transcript = " <long pause> ".join(lines)
    body = {
        "model": vc.get("gemini_tts_model", "gemini-3.8-flash-tts"),
        "input": [{"type": "user_input", "content": [{
            "type": "text", "text": transcript,
            "annotations": [{"type": "speech_metadata",
                             "style": vc.get("gemini_tts_style") or GEMINI_STYLE.format(lang=lang)}]}]}],
        "response_format": {"type": "audio", "mime_type": "audio/wav"},
        "generation_config": {"speech_config": [{"voice": vc.get("gemini_tts_voice", "Sadaltager")}]},
    }
    from . import quota
    if not quota.acquire(cfg, body["model"]):
        log("  · Gemini TTS free quota used up today, using edge voices")
        return None
    try:
        r = requests.post("https://generativelanguage.googleapis.com/v1beta/interactions",
                          headers={"x-goog-api-key": key, "Content-Type": "application/json"}, json=body, timeout=300)
        if r.status_code == 429 and quota.classify_429(r.text)[0] == "day":
            quota.mark_exhausted(body["model"])
        if r.status_code >= 400:
            log(f"  ! Gemini TTS HTTP {r.status_code} (free tier is ~10/day), using edge voices: {r.text[:160]}")
            return None
        found = _find_audio(r.json())
        if not found:
            log("  ! Gemini TTS returned no audio, using edge voices")
            return None
        data = base64.b64decode(found[0])
        full = folder / "audio" / "gemini_full.wav"
        if data[:4] == b"RIFF":
            full.write_bytes(data)
        else:
            rawp = full.with_suffix(".pcm")
            rawp.write_bytes(data)
            _ff(["-f", "s16le", "-ar", "24000", "-ac", "1", "-i", rawp, full])
            rawp.unlink(missing_ok=True)
        return split_scenes(cfg, full, scenes, folder, log)
    except Exception as e:
        log(f"  ! Gemini TTS failed, using edge voices: {str(e)[:160]}")
        return None


def split_scenes(cfg, full: Path, scenes: list[dict], folder: Path, log=print) -> list[dict] | None:
    """Cut one continuous narration into scenes at the pauses nearest to where each scene should end."""
    total = probe_duration(full)
    weights = [len(s["narration"]) + 8 for s in scenes]
    cum, acc = [], 0
    for w in weights[:-1]:
        acc += w
        cum.append(total * acc / sum(weights))
    cands = [((a + b) / 2, b - a) for a, b in silences(full, -38, 0.25) if a > 0.3 and b < total - 0.3]
    n = len(scenes) - 1
    if len(cands) < n:
        log(f"  ! Gemini narration: found {len(cands)} pauses for {n} scene breaks, using edge voices")
        return None
    picks, j = [], 0
    for k, target in enumerate(cum):
        remaining = n - k - 1
        best, best_score = None, 1e9
        for idx in range(j, len(cands) - remaining):
            m, d = cands[idx]
            score = abs(m - target) - 0.6 * d  # prefer the long pauses the narrator leaves between lines
            if score < best_score:
                best, best_score = idx, score
        picks.append(cands[best][0])
        j = best + 1
    bounds = [0.0] + picks + [total]
    gap = float(cfg.get("render", {}).get("scene_gap_seconds", 0.12))
    out_list = []
    for i, s in enumerate(scenes):
        a, b = bounds[i], bounds[i + 1]
        expected = total * weights[i] / sum(weights)
        if b - a < 0.6 or not (0.35 <= (b - a) / expected <= 2.8):
            log("  ! Gemini narration did not split cleanly into scenes, using edge voices")
            return None
        seg = folder / "audio" / f"scene_{i + 1:02d}.seg.wav"
        _ff(["-i", full, "-af", f"atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS", seg])
        segdur = probe_duration(seg)
        words = speech_timed_words(s["narration"], segdur, silences(seg, -38, 0.12))
        out = folder / "audio" / f"scene_{i + 1:02d}.wav"
        res = tighten(seg, words, out, gap)
        seg.unlink(missing_ok=True)
        res["engine"] = "gemini"
        out.with_suffix(".json").write_text(json.dumps({**res, "path": str(out), "text": s["narration"]},
                                                       ensure_ascii=False), encoding="utf-8")
        out_list.append(res)
    return out_list


def narrate_all(cfg, scenes: list[dict], folder: Path, mock=False, workers=4, log=print) -> list[dict]:
    """Whole-video narration with the configured engine, falling back to edge-tts per scene."""
    from concurrent.futures import ThreadPoolExecutor
    cached = []
    for i, s in enumerate(scenes, 1):
        j = folder / "audio" / f"scene_{i:02d}.json"
        if j.exists():
            d = json.loads(j.read_text(encoding="utf-8"))
            if d.get("text") == s["narration"] and Path(d["path"]).exists():
                cached.append({**d, "path": Path(d["path"])})
    if len(cached) == len(scenes):
        log("  narration loaded from previous run")
        return cached
    if cfg.get("voice", {}).get("engine", "edge") == "gemini" and not mock:
        res = gemini_narration(cfg, scenes, folder, log)
        if res:
            log("  narration: Gemini TTS (expressive)")
            return res
    with ThreadPoolExecutor(max(1, workers)) as ex:
        return list(ex.map(lambda ia: speak_scene(cfg, ia[1]["narration"], folder / "audio" / f"scene_{ia[0]:02d}.wav",
                                                  mock=mock, delivery=ia[1].get("delivery", "")),
                           enumerate(scenes, 1)))
