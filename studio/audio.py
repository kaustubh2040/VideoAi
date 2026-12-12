"""Documentary-style sound: voice mastering, ambience beds, scene SFX, transition whooshes,
an opening hit, and mood-matched music. Every sound is either synthesised here (no licence needed),
from your own assets/ folders, or CC0 from Freesound (free API key, credits recorded anyway)."""
import hashlib
import json
import random
import re
import subprocess
from pathlib import Path

import requests

from .config import ROOT, secret

SYNTH = ROOT / "assets" / "sfx_synth"
CACHE = ROOT / "assets" / "sfx_cache"
LOCAL_SFX = ROOT / "assets" / "sfx"
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".ogg", ".flac"}


def _ff(args, cwd=None):
    p = subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, args)], capture_output=True, text=True,
                       cwd=cwd, encoding="utf-8", errors="replace")
    if p.returncode:
        raise RuntimeError("FFmpeg audio step failed:\n" + p.stderr[-2500:])


# ---------------------------------------------------------------- voice
def master_voice(src: Path, out: Path, rc: dict) -> Path:
    """Broadcast-style narration chain: rumble cut, warmth, presence, de-ess, gentle compression."""
    chain = rc.get("voice_chain") or (
        "highpass=f=75,"
        "equalizer=f=160:t=q:w=1.0:g=1.5,"      # chest / warmth
        "equalizer=f=350:t=q:w=1.2:g=-1.5,"     # remove boxiness
        "equalizer=f=3200:t=q:w=1.2:g=2.5,"     # presence and clarity
        "equalizer=f=11000:t=h:w=0.7:g=1.5,"    # air
        "deesser=i=0.35:m=0.5:f=0.5,"
        "acompressor=threshold=-21dB:ratio=3:attack=6:release=140:makeup=3,"
        "alimiter=limit=0.95:level=disabled"
    )
    _ff(["-i", src, "-af", chain, "-ar", "48000", "-ac", "2", out])
    return out


# ---------------------------------------------------------------- synthetic sfx (licence-free)
def synth_library() -> dict:
    SYNTH.mkdir(parents=True, exist_ok=True)
    lib = {
        "whoosh": ("anoisesrc=d=0.7:c=pink:a=0.6,highpass=f=300,lowpass=f=4500,"
                   "afade=t=in:d=0.45:curve=exp,afade=t=out:st=0.45:d=0.25,volume=0.9"),
        "hit": ("sine=f=48:d=1.6,volume=1.6,afade=t=out:d=1.6:curve=exp[a];"
                "anoisesrc=d=0.25:c=brown:a=0.8,lowpass=f=400,afade=t=out:d=0.25[b];"
                "[a][b]amix=inputs=2:normalize=0,alimiter=limit=0.9"),
        "riser": ("anoisesrc=d=1.6:c=pink:a=0.5,highpass=f=800,lowpass=f=9000,"
                  "afade=t=in:d=1.5:curve=exp,afade=t=out:st=1.5:d=0.1"),
    }
    out = {}
    for name, graph in lib.items():
        p = SYNTH / f"{name}.wav"
        if not p.exists():
            _ff(["-filter_complex", graph, "-ar", "48000", "-ac", "2", p])
        out[name] = p
    return out


# ---------------------------------------------------------------- found sounds
def _slug(q: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", q.lower()).strip("_")[:50] or hashlib.md5(q.encode()).hexdigest()[:10]


def _local_match(query: str) -> Path | None:
    if not LOCAL_SFX.exists():
        return None
    words = [w for w in re.findall(r"[a-z]+", query.lower()) if len(w) > 2]
    best, score = None, 0
    for p in LOCAL_SFX.rglob("*"):
        if p.suffix.lower() in AUDIO_EXT:
            name = p.stem.lower()
            s = sum(w in name for w in words)
            if s > score:
                best, score = p, s
    return best


def find_sound(query: str, kind: str = "sfx") -> dict | None:
    """kind 'sfx' = 0.5-6 s one-shot, 'ambience' = 15-120 s loopable bed."""
    if not query:
        return None
    local = _local_match(query)
    if local:
        return {"path": local, "credit": f"{local.stem} (your library)"}
    CACHE.mkdir(parents=True, exist_ok=True)
    meta_file = CACHE / f"{kind}_{_slug(query)}.json"
    if meta_file.exists():
        m = json.loads(meta_file.read_text(encoding="utf-8"))
        if m.get("path") and Path(m["path"]).exists():
            return {**m, "path": Path(m["path"])}
        if m.get("none"):
            return None
    key = secret("FREESOUND_API_KEY")
    if not key:
        return None
    dur = "[0.4 TO 6]" if kind == "sfx" else "[15 TO 180]"
    try:
        r = requests.get("https://freesound.org/apiv2/search/", timeout=30, params={
            "query": query, "token": key, "page_size": 12, "sort": "rating_desc",
            "filter": f'license:"Creative Commons 0" duration:{dur}',
            "fields": "id,name,username,url,duration,previews,avg_rating,num_downloads"})
        r.raise_for_status()
        results = r.json().get("results", [])
    except Exception:
        return None
    if not results:
        meta_file.write_text(json.dumps({"none": True}), encoding="utf-8")
        return None
    pick = max(results[:8], key=lambda x: (x.get("avg_rating") or 0) * 10 + min(x.get("num_downloads") or 0, 5000) / 500)
    url = pick["previews"]["preview-hq-mp3"]
    path = CACHE / f"{kind}_{_slug(query)}_{pick['id']}.mp3"
    try:
        with requests.get(url, timeout=60) as dl:
            dl.raise_for_status()
            path.write_bytes(dl.content)
    except Exception:
        return None
    m = {"path": str(path), "credit": f"\"{pick['name']}\" by {pick['username']} (CC0, freesound.org)",
         "url": pick.get("url")}
    meta_file.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    return {**m, "path": path}


def pick_music(rc: dict, mood: str) -> Path | None:
    base = ROOT / rc.get("music_dir", "assets/music")
    mood_dir = base / (mood or "").lower()
    pool = [p for p in mood_dir.glob("*") if p.suffix.lower() in AUDIO_EXT] if mood_dir.is_dir() else []
    if not pool and base.exists():
        pool = [p for p in base.rglob("*") if p.suffix.lower() in AUDIO_EXT]
    if pool:
        return random.choice(pool)
    if rc.get("synth_music", True):  # v2.6: never silent underneath; real tracks always win
        return synth_music(mood)
    return None


# Chord (Hz) + pulse per mood. A simple licence-free cinematic bed, made once (~4 s) and cached.
_MOODS = {
    "tense": ([73.42, 73.9, 110.0, 174.6, 220.4], 0.85),
    "mystery": ([65.41, 98.0, 155.6, 196.4, 233.1], 0.0),
    "epic": ([55.0, 82.41, 110.0, 164.8, 220.0, 277.2], 0.6),
    "emotional": ([87.31, 130.8, 174.6, 220.0, 261.6], 0.0),
    "inspiring": ([98.0, 146.8, 196.0, 246.9, 293.7], 0.0),
    "calm": ([110.0, 164.8, 220.0, 277.2], 0.0),
}


def synth_music(mood: str) -> Path | None:
    mood = (mood or "mystery").lower()
    chord, beat = _MOODS.get(mood, _MOODS["mystery"])
    out = ROOT / "data" / "cache" / "music_synth" / f"{mood}.wav"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    amps = [1.0, 0.7, 0.5, 0.35, 0.25, 0.2]
    pad = "+".join(f"{amps[i]}*sin(2*PI*{f}*t)" for i, f in enumerate(chord))
    expr = f"0.16*({pad})*(0.75+0.25*sin(2*PI*0.08*t))"
    if beat:
        expr += f"+0.5*sin(2*PI*{chord[0] * 0.75:.2f}*t)*exp(-9*mod(t,{beat}))*(1-exp(-60*mod(t,{beat})))"
    try:
        _ff(["-f", "lavfi", "-i", f"aevalsrc='{expr}|{expr}':s=48000:d=75",
             "-af", "lowpass=f=1800,aecho=0.8:0.7:400|700:0.3|0.2,afade=t=in:d=2,loudnorm=I=-20", str(out)])
        return out
    except Exception:
        return None


# ---------------------------------------------------------------- bed
def build_fx_bed(out: Path, total: float, cues: list[dict]) -> Path | None:
    """cues: [{'path', 'start', 'dur' (None = natural length), 'gain_db', 'loop', 'fade'}]"""
    cues = [c for c in cues if c.get("path") and Path(c["path"]).exists()]
    if not cues:
        return None
    args, graph = [], []
    for i, c in enumerate(cues):
        if c.get("loop"):
            args += ["-stream_loop", "-1"]
        args += ["-i", Path(c["path"]).resolve()]
        d = c.get("dur")
        fade = float(c.get("fade", 0.05))
        trim = f"atrim=0:{d:.3f}," if d else ""
        fo = f"afade=t=out:st={max(0, d - fade):.3f}:d={fade:.3f}," if d else ""
        ms = int(max(0, c["start"]) * 1000)
        graph.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,{trim}afade=t=in:d={fade:.3f},{fo}"
                     f"volume={c.get('gain_db', -12)}dB,adelay={ms}|{ms}[c{i}]")
    mix = "".join(f"[c{i}]" for i in range(len(cues)))
    graph.append(f"{mix}amix=inputs={len(cues)}:normalize=0:duration=longest,apad,atrim=0:{total:.3f}[bed]")
    _ff([*args, "-filter_complex", ";".join(graph), "-map", "[bed]", "-ar", "48000", "-ac", "2", out])
    return out


def plan_cues(scenes_audio: list[dict], plan_scenes: list[dict], T: float, ac: dict, log=print):
    """Turns the planner's per-scene sound notes into timed cues. Returns (cues, credits)."""
    synth = synth_library()
    cues, credits, t = [], [], 0.0
    total = sum(a["duration"] for a in scenes_audio)
    if ac.get("opening_hit", True):
        cues.append({"path": synth["hit"], "start": 0.0, "gain_db": ac.get("hit_db", -9)})
    amb_cache = {}
    for i, (a, s) in enumerate(zip(scenes_audio, plan_scenes)):
        d = a["duration"]
        if i > 0 and ac.get("whooshes", True):
            cues.append({"path": synth["whoosh"], "start": max(0, t - 0.35), "gain_db": ac.get("whoosh_db", -17)})
        amb_q = (s.get("ambience") or "").strip()
        if amb_q and ac.get("ambience", True):
            snd = amb_cache.get(amb_q) or find_sound(amb_q, "ambience")
            amb_cache[amb_q] = snd
            if snd:
                cues.append({"path": snd["path"], "start": max(0, t - 0.2), "dur": d + 0.4, "loop": True,
                             "fade": 0.4, "gain_db": ac.get("ambience_db", -24)})
                credits.append(snd["credit"])
        sfx_q = (s.get("sfx") or "").strip()
        if sfx_q and ac.get("scene_sfx", True):
            snd = find_sound(sfx_q, "sfx")
            if snd:
                cues.append({"path": snd["path"], "start": t + 0.05, "dur": min(d, 4.0), "fade": 0.3,
                             "gain_db": ac.get("sfx_db", -16)})
                credits.append(snd["credit"])
        t += d
    found = sum(1 for c in cues if "sfx_synth" not in str(c["path"]))
    log(f"  sound design: {len(cues)} cues ({found} ambience/SFX files)")
    return cues, sorted(set(credits)), total
