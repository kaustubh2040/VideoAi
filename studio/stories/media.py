"""Pictures, voice, camera moves, captions and sound for a young adult story. Builds on the shared history
helpers by calling them (pictures, voices, caption phrasing, music); nothing in the history section is changed."""
from __future__ import annotations

import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .. import render as base_render
from .. import tts

NEGATIVE = ("no text, no letters, no captions, no logos, no watermark, no blood, no gore, no weapons pointed at "
            "anyone, fully clothed, natural anatomy, sharp focus")
EDGE_DELIVERY = {"calm": "calm", "tense": "tense", "whisper": "somber", "dramatic": "dramatic", "reveal": "reveal",
                 "warm": "calm", "fast": "energetic"}
# v4.8 storyteller direction for young adults (Gemini TTS hears the whole story at once)
STYLE = ("You are a gifted Hindi storyteller telling a gripping story to friends late at night, the way the best "
         "Hindi story podcasts and radio storytellers do. Sound like a real person: natural spoken Hindi, warm "
         "breath, small pauses, never robotic, never a news reader, never over-acted. Start low and close, as if "
         "sharing a secret. Let tension build: slower and quieter before something is revealed, a little faster in "
         "action, a held breath before the twist, real feeling at the ending. Stress names and the one word that "
         "matters in each line. Leave a clear pause between lines.")
MOTIONS = ["zoom_in", "pan_up", "drift_left", "zoom_out", "pan_right", "drift_right", "pan_down", "pan_left"]


def _seed(text: str) -> int:
    return int(hashlib.sha1(text.encode("utf-8")).hexdigest()[:8], 16) % 2_000_000_000 + 1


def picture_prompt(cfg: dict, story: dict, scene: dict) -> str:
    chars = {c["id"]: c for c in story.get("characters", [])}
    places = {p["id"]: p for p in story.get("places", [])}
    who = "; ".join(f"{chars[c].get('look')}" for c in scene.get("characters", []) if c in chars)
    where = places.get(scene.get("place"), {}).get("look", story.get("setting", ""))
    style = cfg.get("pictures", {}).get("style", "cinematic photorealistic film still")
    return (f"{style}. {scene.get('shot', '')}. " + (f"Characters: {who}. " if who else "")
            + f"Location: {where}. Vertical 9:16 frame, the main subject in the upper half. {NEGATIVE}.")


def pictures(cfg: dict, story: dict, folder: Path, log=print) -> list[Path]:
    """One picture per scene. Each character keeps one face: every picture with the same lead character uses the
    same seed for its first try."""
    from .. import images
    out_dir = folder / "pictures"
    out_dir.mkdir(parents=True, exist_ok=True)
    seen: list = []

    def one(k_sc):
        k, sc = k_sc
        out = out_dir / f"scene_{k + 1:02d}.png"
        meta = out.with_suffix(".json")
        prompt = picture_prompt(cfg, story, sc)
        if out.exists() and meta.exists() and json.loads(meta.read_text(encoding="utf-8")).get("prompt") == prompt:
            return out
        lead = (sc.get("characters") or [""])[0]
        res = images.generate(cfg, prompt, out, seen_hashes=seen, log=log, seed=_seed(lead or prompt),
                              narration=sc.get("narration", ""))
        meta.write_text(json.dumps({"prompt": prompt, **{k_: v for k_, v in res.items() if k_ != "issues"},
                                    "issues": res.get("issues", [])}, ensure_ascii=False), encoding="utf-8")
        return out

    log(f"Drawing {len(story['scenes'])} cinematic pictures...")
    with ThreadPoolExecutor(max_workers=3) as ex:
        return list(ex.map(one, enumerate(story["scenes"])))


def tts_cfg(cfg: dict) -> dict:
    v = cfg.get("voice", {})
    return {"channel": {"language": cfg.get("channel", {}).get("language", "Hindi"),
                        "voice": v.get("edge_voice", "hi-IN-MadhurNeural"), "voice_rate": v.get("edge_rate", "+2%"),
                        "voice_pitch": v.get("edge_pitch", "-2Hz"), "vary_delivery": True},
            "voice": {"engine": str(v.get("engine", "gemini")).lower(), "expressive_phrasing": True,
                      "gemini_tts_model": v.get("gemini_model", "gemini-3.8-flash-tts"),
                      "gemini_tts_voice": v.get("storyteller", "Charon"),
                      "gemini_tts_style": v.get("storyteller_style") or STYLE},
            "render": {"scene_gap_seconds": 0.22}, "llm": cfg.get("llm", {})}


def narrate(cfg: dict, story: dict, folder: Path, mock: bool = False, log=print) -> list[dict]:
    (folder / "audio").mkdir(parents=True, exist_ok=True)
    scenes = [{"narration": s["narration"], "delivery": s.get("delivery", "calm")} for s in story["scenes"]]
    tc = tts_cfg(cfg)
    if tc["voice"]["engine"] != "gemini" or mock:
        scenes = [{**s, "delivery": EDGE_DELIVERY.get(s["delivery"], "calm")} for s in scenes]
    log("Recording the storyteller...")
    res = tts.narrate_all(tc, scenes, folder, mock=mock, workers=4, log=log)
    if res and res[0].get("engine") != "gemini" and tc["voice"]["engine"] == "gemini" and not mock:
        log("  · Gemini storyteller not available now; the edge voice read it")
    return [{"path": str(r["path"]), "duration": float(r["duration"]), "words": r["words"],
             "engine": r.get("engine", "edge" if not mock else "practice")} for r in res]


def timeline(voice: list[dict], fps: int) -> list[tuple[float, float]]:
    out, t = [], 0.0
    for v in voice:
        d = max(1, round(v["duration"] * fps)) / fps
        out.append((t, t + d))
        t += d
    return out


def _ff(args: list):
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", *[str(a) for a in args]], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError("FFmpeg failed: " + (r.stderr or "")[-800:])


def shot_clip(img: Path, out: Path, seconds: float, motion: str, W: int, H: int, fps: int, punch: float = 1.0,
              amount: float = .09):
    """A slow, smooth camera move on one picture (or a tighter second angle when punch > 1)."""
    n = max(2, round(seconds * fps))
    N = n - 1
    pw, ph = W * 2, H * 2
    ease = f"(1-cos(PI*on/{N}))/2"
    a = amount
    exprs = {
        "zoom_in": (f"1+{a}*{ease}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
        "zoom_out": (f"{1 + a}-{a}*{ease}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
        "pan_left": (f"{1 + a:.3f}", f"(iw-iw/zoom)*(1-{ease})", "ih/2-(ih/zoom/2)"),
        "pan_right": (f"{1 + a:.3f}", f"(iw-iw/zoom)*{ease}", "ih/2-(ih/zoom/2)"),
        "pan_up": (f"{1 + a:.3f}", "iw/2-(iw/zoom/2)", f"(ih-ih/zoom)*(1-{ease})"),
        "pan_down": (f"{1 + a:.3f}", "iw/2-(iw/zoom/2)", f"(ih-ih/zoom)*{ease}"),
        "drift_left": (f"1+{a}*{ease}", f"(iw-iw/zoom)*(0.5+0.4*{ease})", "(ih-ih/zoom)*0.45"),
        "drift_right": (f"1+{a}*{ease}", f"(iw-iw/zoom)*(0.5-0.4*{ease})", "(ih-ih/zoom)*0.45"),
    }
    z, x, y = exprs.get(motion, exprs["zoom_in"])
    pre = f"crop=iw/{punch}:ih/{punch}:(iw-iw/{punch})/2:(ih-ih/{punch})*0.32," if punch > 1 else ""
    vf = (f"{pre}scale={pw}:{ph}:force_original_aspect_ratio=increase:flags=lanczos,crop={pw}:{ph},"
          f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={W}x{H}:fps={fps},eq=contrast=1.04:saturation=1.05,"
          f"vignette=PI/5,setsar=1,format=yuv420p")
    _ff(["-i", img, "-vf", vf, "-frames:v", n, "-r", fps, "-c:v", "libx264", "-preset", "veryfast", "-crf", 17,
         "-pix_fmt", "yuv420p", out])


def clips(story: dict, pics: list[Path], times: list[tuple], folder: Path, rc: dict, log=print,
          mc: dict | None = None) -> list[Path]:
    """Every scene becomes one or two shots (a second, closer angle on long lines), so the picture changes
    every few seconds without drawing more pictures."""
    W, H, fps = int(rc.get("width", 1080)), int(rc.get("height", 1920)), int(rc.get("fps", 30))
    cut = float(rc.get("shot_seconds", 3.6))
    d = folder / "clips"
    d.mkdir(exist_ok=True)
    jobs = []
    for k, ((t0, t1), img) in enumerate(zip(times, pics)):
        secs = t1 - t0
        m1 = MOTIONS[k % len(MOTIONS)]
        if secs > cut * 1.35:
            first = round(secs * .52 * fps) / fps
            jobs.append((img, d / f"c{k:02d}a.mp4", first, m1, 1.0, .09 if k else .14))
            jobs.append((img, d / f"c{k:02d}b.mp4", secs - first, MOTIONS[(k + 3) % len(MOTIONS)], 1.22, .06))
        else:
            jobs.append((img, d / f"c{k:02d}a.mp4", secs, m1, 1.0, .09 if k else .14))
    depth = bool(rc.get("depth_camera", True)) and mc is not None
    log(f"Moving the camera: {len(jobs)} shots" + (" (depth camera)..." if depth else "..."))
    todo = [j for j in jobs if not j[1].exists()]

    def one(j):
        if depth:
            try:  # v5.0 S1: real 2.5D depth camera with breathing and blinks, like the history videos
                from .. import motion
                motion.render_scene(j[0], j[1], j[2], j[3], [], W, H, fps, base_render.encoder(False, 17),
                                    punch=j[4], opening=j[5] > .1, mc=mc, seed=_seed(str(j[1].name)))
                return
            except Exception as e:  # noqa: BLE001  fall back to the smooth flat camera
                log(f"  ! depth camera failed on {j[1].name} ({str(e)[:100]}); using the flat camera")
        shot_clip(j[0], j[1], j[2], j[3], W, H, fps, j[4], j[5])

    with ThreadPoolExecutor(max_workers=2 if depth else 3) as ex:
        list(ex.map(one, todo))
    return [j[1] for j in jobs]


def _t(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02}:{s:05.2f}"


def _safe(s: str) -> str:
    return str(s).replace("{", "(").replace("}", ")").replace("\\", " ")


def captions(voice: list[dict], times: list[tuple], rc: dict, path: Path, extra: dict | None = None) -> int:
    """Word-by-word captions in one fixed place under the middle of the frame, a few words at a time, the
    spoken word lit up. Nothing else is drawn on the picture, so nothing overlaps."""
    W, H = int(rc.get("width", 1080)), int(rc.get("height", 1920))
    font = rc.get("caption_font", "Nirmala UI")
    size = int(rc.get("caption_size", 78))
    y = H * float(rc.get("caption_y", .66))
    lines = []
    for v, (t0, t1) in zip(voice, times):
        chunks = base_render.chunk_words(v["words"], max_words=4, max_chars=24)
        for ci, ch in enumerate(chunks):
            a = t0 + ch[0]["start"]
            b = t0 + chunks[ci + 1][0]["start"] if ci + 1 < len(chunks) else min(t1, t0 + ch[-1]["end"] + .35)
            for wi, w in enumerate(ch):
                wa = t0 + w["start"] if wi else a
                wb = t0 + ch[wi + 1]["start"] if wi + 1 < len(ch) else b
                if wb - wa < .03:
                    continue
                text = " ".join((r"{\1c&H00D7FF&}" + _safe(x["text"]) + r"{\1c&HFFFFFF&}") if j == wi
                                else _safe(x["text"]) for j, x in enumerate(ch))
                lines.append(f"Dialogue: 1,{_t(wa)},{_t(wb)},Cap,,0,0,0,,{{\\an5\\pos({W / 2:.0f},{y:.0f})}}{text}")
    head = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\nWrapStyle: 2\n"
            "ScaledBorderAndShadow: yes\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, "
            "SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, "
            "Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            f"Style: Cap,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00101010,&H78000000,1,0,0,0,100,100,0,0,1,6,3,5,60,60,0,1\n"
            + "".join(st + "\n" for st in (extra or {}).get("styles", [])) + "\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    lines += list((extra or {}).get("events", []))  # v5.0 phone screens, stamps, punch word, cards
    path.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def music_volume(vol: float, shape: dict | None) -> str:
    """v5.0: the music dips in the held breath before the twist and lifts for the climax."""
    shape = shape or {}
    expr = "1"
    if shape.get("lift_from") is not None:
        expr = f"if(gte(t,{float(shape['lift_from']):.3f}),1.35,1)"
    for a, b in shape.get("dip") or []:
        expr = f"if(between(t,{a:.3f},{b:.3f}),0.25,{expr})"
    return f"volume='{vol}*{expr}':eval=frame" if expr != "1" else f"volume={vol}"


def mix(voice: list[dict], story: dict, folder: Path, rc: dict, total: float, cues: list[dict] | None = None,
        shape: dict | None = None) -> Path:
    """Voice, with a quiet music bed matched to the story's mood (your licensed tracks first, else a built-in bed),
    and v5.0 story sounds (phone, heartbeat, hits) when there are any."""
    from .. import audio
    vo = folder / "voice.wav"
    base_render.concat_audio([Path(v["path"]) for v in voice], vo, folder)
    out = folder / "mix.wav"
    bed = None
    if cues:
        try:
            bed = audio.build_fx_bed(folder / "story_fx.wav", total, cues)
        except Exception:  # noqa: BLE001  sound effects are optional
            bed = None
    track = audio.pick_music({"music_dir": rc.get("music_dir", "assets/music"), "synth_music": True},
                             story.get("music_mood", "mystery"))
    if not track and not bed:
        _ff(["-i", vo, "-ar", 48000, "-ac", 2, out])
        return out
    vol = float(rc.get("music_volume", .12))
    fade = max(0.0, total - 2.0)
    args, graph, mixin = ["-i", vo], ["[0:a]aresample=48000[v]"], "[v]"
    if track:
        args += ["-stream_loop", -1, "-i", track]
        graph.append(f"[1:a]{music_volume(vol, shape)},atrim=0:{total:.3f},afade=t=in:d=1.2,"
                     f"afade=t=out:st={fade:.3f}:d=2,aresample=48000[m]")
        mixin += "[m]"
    if bed:
        args += ["-i", bed]
        graph.append(f"[{2 if track else 1}:a]aresample=48000[f]")
        mixin += "[f]"
    n = mixin.count("[")
    graph.append(f"{mixin}amix=inputs={n}:duration=first:normalize=0[a]")
    _ff([*args, "-filter_complex", ";".join(graph), "-map", "[a]", "-ac", 2, out])
    return out


def assemble(shots: list[Path], mixed: Path, ass: Path, out: Path, rc: dict) -> Path:
    folder = out.parent
    lst = folder / "shots.txt"
    lst.write_text("".join(f"file '{Path(c).resolve().as_posix()}'\n" for c in shots), encoding="utf-8")
    joined = folder / "joined.mp4"
    _ff(["-f", "concat", "-safe", 0, "-i", lst, "-c", "copy", joined])
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", joined.name, "-i", mixed.name, "-vf", f"ass={ass.name}",
           *base_render.encoder(final=True, crf=int(rc.get("crf", 19))), "-pix_fmt", "yuv420p", "-r",
           str(int(rc.get("fps", 30))), "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-shortest", "-movflags",
           "+faststart", out.name]
    r = subprocess.run(cmd, cwd=str(folder), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode or not out.exists():
        raise RuntimeError("FFmpeg could not finish the story video:\n" + (r.stderr or "")[-1200:])
    joined.unlink(missing_ok=True)
    lst.unlink(missing_ok=True)
    return out
