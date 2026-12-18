"""Video assembly with FFmpeg: continuous camera, documentary cuts, word-by-word captions,
hook title, music ducking and loudness normalisation to YouTube's -14 LUFS."""
import functools
import random
import re
import shutil
import subprocess
from pathlib import Path



def run(cmd, cwd=None):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, cwd=cwd,
                       encoding="utf-8", errors="replace")
    if p.returncode:
        raise RuntimeError("FFmpeg failed:\n" + " ".join(map(str, cmd))[:1500] + "\n" + p.stderr[-3000:])
    return p


@functools.lru_cache
def nvenc_ok() -> bool:
    if not shutil.which("nvidia-smi"):
        return False
    try:
        run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=256x256:d=0.2",
             "-c:v", "h264_nvenc", "-f", "null", "-"])
        return True
    except Exception:
        return False


def encoder(final=False, crf=18, max_mbps: float = 0):
    """max_mbps (v5.1, final file only): a ceiling on the bit rate. Film grain made the History master
    about 66 Mbps (500 MB a minute); YouTube re-encodes to far less, so a 16 Mbps ceiling keeps the
    picture and cuts the upload to about a quarter. 0 = no ceiling."""
    cap = []
    if final and max_mbps and float(max_mbps) > 0:
        m = float(max_mbps)
        cap = ["-maxrate", f"{m:g}M", "-bufsize", f"{2 * m:g}M"]
    if nvenc_ok():
        return ["-c:v", "h264_nvenc", "-preset", "p6", "-tune", "hq", "-rc", "vbr",
                "-cq", str(crf if final else crf - 2), "-b:v", "0", *cap]
    return ["-c:v", "libx264", "-preset", "slow" if final else "veryfast", "-crf", str(crf if final else crf - 3),
            *cap]


# ---------------------------------------------------------------- scene clips
def _still_part(img, out, seconds, motion, W, H, fps, crf, punch=1.0, amount=0.14):
    n = max(2, int(round(seconds * fps)))
    N = n - 1
    pw, ph = W * 2, H * 2  # oversample to keep the motion smooth
    a = amount
    ease = f"(1-cos(PI*on/{N}))/2"  # smooth start and stop instead of linear drift
    exprs = {
        "zoom_in": (f"1+{a}*{ease}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
        "zoom_out": (f"{1 + a}-{a}*{ease}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
        "pan_left": (f"{1 + a * 0.85:.3f}", f"(iw-iw/zoom)*(1-{ease})", "ih/2-(ih/zoom/2)"),
        "pan_right": (f"{1 + a * 0.85:.3f}", f"(iw-iw/zoom)*{ease}", "ih/2-(ih/zoom/2)"),
        "pan_up": (f"{1 + a * 0.85:.3f}", "iw/2-(iw/zoom/2)", f"(ih-ih/zoom)*(1-{ease})"),
        # v4.3: more camera moves so consecutive shots do not all drift the same way
        "pan_down": (f"{1 + a * 0.85:.3f}", "iw/2-(iw/zoom/2)", f"(ih-ih/zoom)*{ease}"),
        "drift_left": (f"1+{a}*{ease}", f"(iw-iw/zoom)*(0.5+0.4*{ease})", "(ih-ih/zoom)*0.45"),
        "drift_right": (f"1+{a}*{ease}", f"(iw-iw/zoom)*(0.5-0.4*{ease})", "(ih-ih/zoom)*0.45"),
    }
    z, x, y = exprs.get(motion, exprs["zoom_in"])
    # punch > 1: a tighter "second camera" crop on the upper-centre, where prompts place the subject
    pre = (f"crop=iw/{punch}:ih/{punch}:(iw-iw/{punch})/2:(ih-ih/{punch})*0.3," if punch > 1 else "")
    vf = (f"{pre}scale={pw}:{ph}:force_original_aspect_ratio=increase:flags=lanczos,crop={pw}:{ph},"
          f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={W}x{H}:fps={fps},"
          f"eq=contrast=1.05:saturation=1.07,setsar=1,format=yuv420p")
    run(["ffmpeg", "-y", "-v", "error", "-i", img, "-vf", vf, "-frames:v", n, "-r", fps,
         *encoder(False, crf), "-pix_fmt", "yuv420p", out])


OTHER_MOTION = {"zoom_in": "pan_up", "zoom_out": "zoom_in", "pan_left": "zoom_in",
                "pan_right": "zoom_out", "pan_up": "zoom_out", "pan_down": "zoom_in",
                "drift_left": "zoom_out", "drift_right": "zoom_in"}


def _part(img, out, seconds, motion, W, H, fps, crf, punch, amount, opening, fx, mc, seed):
    """Living 2.5D shot when the motion engine is available, classic Ken Burns otherwise."""
    from . import motion as motion_mod, living
    if not mc.get("ignore_saved_masks", False) and living.has_masks(img):
        # Painted effects must fail visibly rather than silently reverting to a zoom.
        return living.render_masked_scene(img, out, seconds, W, H, fps, encoder(False, crf),
                                         strength=float(mc.get("masked_strength", 0.7)))
    if mc.get("engine", "living") == "living" and motion_mod.available():
        try:
            # The trained/guarded Auto mode is the only authority for local
            # moving objects. Retain gentle depth camera, disable old random
            # color-guessed fire/water/smoke on scenes without an approved mask.
            approved_fx = [] if mc.get("auto_strict", False) else fx
            return motion_mod.render_scene(img, out, seconds, motion, approved_fx, W, H, fps, encoder(False, crf),
                                           punch=punch, opening=opening, mc=mc, seed=seed)
        except Exception as e:
            print(f"  ! living motion failed, using Ken Burns ({str(e)[:160]})")
    _still_part(img, out, seconds, motion, W, H, fps, crf, punch=punch,
                amount=amount * float(mc.get("move_scale", 0.85)))  # v5.2: gentler moves
    return []


def still_clip(img: Path, out: Path, seconds: float, motion: str, W: int, H: int, fps: int, crf: int,
               split_after: float = 0.0, opening: bool = False, fx=None, mc=None, seed=0):
    """One scene from one image. Scenes longer than split_after get a hard cut to a tighter
    punch-in crop halfway, so the picture changes every 2-3 seconds without spending another image."""
    amount = 0.15 if opening else 0.105
    mc = mc or {}
    from . import living
    if not mc.get("ignore_saved_masks", False) and living.has_masks(img):
        # Do not split/crop a user-approved mask: the original painted geometry wins.
        split_after = 0.0
    if not split_after or seconds <= split_after:
        return _part(img, out, seconds, motion, W, H, fps, crf, 1.0, amount, opening, fx, mc, seed)
    first = round(seconds * 0.5 * fps) / fps
    a, b = out.with_name(out.stem + "_a.mp4"), out.with_name(out.stem + "_b.mp4")
    used = _part(img, a, first, motion, W, H, fps, crf, 1.0, amount, opening, fx, mc, seed)
    _part(img, b, seconds - first, OTHER_MOTION.get(motion, "zoom_in"), W, H, fps, crf,
          float(mc.get("secondary_punch", 1.12)), 0.075, False,
          fx, mc, seed + 1)
    lst = out.with_name(out.stem + "_list.txt")
    lst.write_text(f"file '{a.resolve().as_posix()}'\nfile '{b.resolve().as_posix()}'\n", encoding="utf-8")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out])
    for p in (a, b, lst):
        p.unlink(missing_ok=True)
    return used


def _intel_in(intel: dict | None, crop) -> dict | None:
    """The AI-marked subject and faces, moved into a crop's own coordinates (None when off-screen)."""
    if not intel:
        return None
    from . import shot_director
    subj = (intel.get("subject") or {}).get("box")
    out = {"faces": [b for b in (shot_director.map_box(f, crop) for f in intel.get("faces") or []) if b]}
    if subj:
        sb = shot_director.map_box(subj, crop)
        if sb:
            out["subject"] = {"box": sb, "label": (intel.get("subject") or {}).get("label", "")}
    return out


def multi_shot_clip(shot: dict, out: Path, length: float, W: int, H: int, fps: int, crf: int,
                    mc: dict, index: int) -> list[str]:
    """v3.8: one picture, several camera set-ups (wide -> subject close-up -> detail), cut on words."""
    from . import shot_director
    parts, used = [], []
    total_frames = max(2, round(length * fps))
    edges = [round(s["start"] * fps) for s in shot["shots"]] + [total_frames]
    for k, s in enumerate(shot["shots"]):
        frames = max(2, edges[k + 1] - edges[k])
        src = Path(shot["src"])
        if s.get("crop"):
            src = shot_director.crop_image(src, s["crop"], out.with_name(f"{out.stem}_crop{k}.png"))
        part = out.with_name(f"{out.stem}_p{k}.mp4")
        # crops are rendered with ignore_saved_masks: a crop file never has a mask anyway
        intel = _intel_in(shot.get("intel"), s.get("crop"))  # v5.2: where the character is in this framing
        used += _part(src, part, frames / fps, s.get("motion", "zoom_in"), W, H, fps, crf, 1.0,
                      0.15 if (index == 0 and k == 0) else 0.09, index == 0 and k == 0,
                      shot.get("fx") or [], {**mc, "ignore_saved_masks": True, "_intel": intel},
                      index * 7 + 3 + k) or []
        parts.append(part)
    lst = out.with_name(out.stem + "_list.txt")
    lst.write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in parts), encoding="utf-8")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out])
    for p in parts + [lst] + list(out.parent.glob(f"{out.stem}_crop*.png")):
        p.unlink(missing_ok=True)
    return sorted(set(used))


def punch_cuts(src: Path, out: Path, shots: list[dict], W: int, H: int, fps: int, crf: int):
    """v5.0: cut one rendered clip into shots; each shot with punch > 1 is a tighter crop of the finished
    frames (a 'second camera'), centred on the subject. One FFmpeg pass, frame-exact lengths."""
    graph, labels = [], []
    n = len(shots)
    graph.append(f"[0:v]split={n}" + "".join(f"[s{k}]" for k in range(n)))
    for k, s in enumerate(shots):
        a, d = float(s["start"]), float(s["dur"])
        z = max(1.0, float(s.get("punch", 1.0)))
        cx, cy = (s.get("centre") or [0.5, 0.42])
        chain = f"[s{k}]trim=start={a:.4f}:duration={d:.4f},setpts=PTS-STARTPTS"
        if z > 1.001:
            cw, ch = W / z, H / z
            x = min(max(0.0, cx * W - cw / 2), W - cw)
            y = min(max(0.0, cy * H - ch / 2), H - ch)
            chain += f",crop={cw:.1f}:{ch:.1f}:{x:.1f}:{y:.1f},scale={W}:{H}:flags=lanczos,setsar=1"
        graph.append(chain + f",fps={fps},format=yuv420p[p{k}]")
        labels.append(f"[p{k}]")
    graph.append("".join(labels) + f"concat=n={n}:v=1:a=0[v]")
    run(["ffmpeg", "-y", "-v", "error", "-i", src, "-filter_complex", ";".join(graph), "-map", "[v]",
         *encoder(False, crf), "-pix_fmt", "yuv420p", out])


def video_clip(src: Path, out: Path, seconds: float, W: int, H: int, fps: int, crf: int):
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},"
          f"fps={fps},setsar=1,format=yuv420p")
    run(["ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-i", src, "-t", f"{seconds:.3f}",
         "-vf", vf, "-an", *encoder(False, crf), "-pix_fmt", "yuv420p", out])


def join_with_transitions(clips: list[Path], lengths: list[float], out: Path,
                          fades: list[float], crf: int, fps: int = 30, styles: list[str] | None = None):
    """Join shots in one FFmpeg graph with no ghosting at hard cuts.

    Hard cuts use the custom xfade expression B: the new scene is shown whole,
    not blended with the old one. A one-frame overlap is an FFmpeg timing
    requirement; its display is still a clean cut. Quiet beats use a brief fade.
    v4.1: when `styles` names template transitions (whip, flash, dip to black ...),
    transitions.join renders them without chaining xfade; any problem falls back here.
    """
    if len(clips) == 1:
        shutil.copy2(clips[0], out)
        return
    if len(fades) != len(clips) - 1:
        raise ValueError("One transition decision is required per boundary")
    if styles and len(styles) == len(fades) and any(s not in ("cut", "dissolve") for s in styles):
        from . import transitions
        expected = sum(float(x) for x in lengths) - sum(max(1 / fps, float(f)) for f in fades)
        try:
            transitions.join(clips, lengths, styles, fades, out, crf, fps, run, encoder)
            actual = video_stream_seconds(out)
            if abs(actual - expected) <= max(0.25, 4 / fps):
                return
            print(f"  ! transitions returned {actual:.2f}s for {expected:.2f}s; using classic join")
        except Exception as error:
            print(f"  ! transitions failed ({str(error)[-150:]}); using classic join")
    inputs = [arg for clip in clips for arg in ("-i", str(clip))]
    # Group consecutive *clean cuts* into one concat stream. Chaining custom
    # xfade for every cut truncated the picture when a Short had many scenes.
    # Only true dissolves go through xfade, so there are few xfade steps.
    boundaries = [i for i, duration in enumerate(fades)
                  if float(duration) >= 1.5 / fps]
    groups = []
    start = 0
    for boundary in boundaries:
        groups.append(list(range(start, boundary + 1)))
        start = boundary + 1
    groups.append(list(range(start, len(clips))))
    graph = []
    group_durations = []
    for gi, members in enumerate(groups):
        duration = 0.0
        for i in members:
            inside_cut = i < members[-1]
            # The input clip contains one overlap frame for each following
            # clean-cut boundary. Remove this pad inside the concat group.
            trim = max(1 / fps, float(lengths[i]) - (max(1 / fps, fades[i]) if inside_cut else 0))
            graph.append(f"[{i}:v]trim=duration={trim:.6f},setpts=PTS-STARTPTS,"
                         f"fps={fps},settb=AVTB,format=yuv420p[clip{i}]")
            duration += trim
        if len(members) == 1:
            graph.append(f"[clip{members[0]}]null[group{gi}]")
        else:
            graph.append(''.join(f'[clip{i}]' for i in members) +
                         f'concat=n={len(members)}:v=1:a=0[group{gi}]')
        group_durations.append(duration)
    elapsed = group_durations[0]
    previous = '[group0]'
    for gi, boundary in enumerate(boundaries, 1):
        duration = float(fades[boundary])
        offset = max(0.0, elapsed - duration)
        label = f'[edit{gi}]'
        graph.append(f'{previous}[group{gi}]xfade=transition=fade:'
                     f'duration={duration:.6f}:offset={offset:.6f}{label}')
        elapsed += group_durations[gi] - duration
        previous = label
    expected = sum(float(x) for x in lengths) - sum(max(1 / fps, float(f)) for f in fades)
    # FFmpeg can succeed while producing a truncated xfade timeline when
    # many cuts/dissolves are chained (observed: 9.47s video + 45s audio).
    # Validate the *video stream*, never the MP4 container duration.
    try:
        run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(graph),
             "-map", previous, *encoder(False, crf), "-pix_fmt", "yuv420p", out])
        actual = video_stream_seconds(out)
        # Concat can be a few fractional frames longer because each segment
        # rounds up; the final mux trims to narration duration. Shorter video
        # is unacceptable, but a modest positive pad is safe.
        if expected - max(0.15, 2 / fps) <= actual <= expected + max(0.50, 4 / fps):
            return
        print(f"  ! xfade returned {actual:.2f}s for {expected:.2f}s timeline; using verified clean-cut fallback")
    except Exception as error:
        print(f"  ! xfade failed ({str(error)[-150:]}); using verified clean-cut fallback")
    clean_cut_join(clips, lengths, fades, out, crf, fps)
    actual = video_stream_seconds(out)
    if abs(actual - expected) > max(0.25, 4 / fps):
        raise RuntimeError(f"Unsafe video assembly: {actual:.2f}s of picture versus {expected:.2f}s required")


def video_stream_seconds(path: Path) -> float:
    """Actual video track duration, independent of a longer audio track."""
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                        "-show_entries", "stream=duration", "-of", "default=nw=1:nk=1",
                        str(path)], capture_output=True, text=True)
    if p.returncode or not p.stdout.strip() or p.stdout.strip() == "N/A":
        raise RuntimeError("No measurable video stream in " + str(path))
    return float(p.stdout.strip().splitlines()[0])


def clean_cut_join(clips: list[Path], lengths: list[float], fades: list[float],
                   out: Path, crf: int, fps: int) -> None:
    """Conservative, frame-aligned concat when multi-xfade drops picture frames.

    No image morphing; preserve audio-boundary timing and show all scenes.
    """
    inputs = [arg for clip in clips for arg in ("-i", str(clip))]
    trims = [max(1 / fps, float(lengths[i]) - (max(1 / fps, fades[i]) if i < len(fades) else 0))
             for i in range(len(clips))]
    g = []
    for i, seconds in enumerate(trims):
        g.append(f"[{i}:v]trim=duration={seconds:.6f},setpts=PTS-STARTPTS,fps={fps},format=yuv420p[s{i}]")
    g.append("".join(f"[s{i}]" for i in range(len(clips))) + f"concat=n={len(clips)}:v=1:a=0[v]")
    run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(g),
         "-map", "[v]", "-r", str(fps), *encoder(False, crf), "-pix_fmt", "yuv420p", out])


# ---------------------------------------------------------------- captions
def _ass_time(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02}:{s:05.2f}"


def _clean(s: str) -> str:
    return re.sub(r"[{}\\]", "", s).strip()


GLUE = {"का", "की", "के", "को", "ने", "से", "में", "पर", "है", "हैं", "था", "थी", "थीं", "थे", "गया", "गई", "गए",
        "दिया", "लिया", "हुआ", "हुई", "हुईं", "हुए", "सकें", "सके", "सका", "रहा", "रही", "रहे", "ही", "भी", "तक",
        "जाता", "जाती", "जाते", "उठा", "उठी", "बढ़ा", "दी", "हो", "of", "to", "in", "on", "at", "the", "a", "an"}


def _plain(w: str) -> str:
    return re.sub(r"[\"“”'‘’,।.!?;:…—-]+", "", w).lower()


def chunk_words(words: list[dict], max_words=4, max_chars=24) -> list[list[dict]]:
    """v3.8 phrase-aware captions: a postposition or helper verb never starts a caption
    ("में अंग्रेजों की" / "से मैदान थर्रा" in v3.7) and punctuation always ends one."""
    chunks, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        text = " ".join(x["text"] for x in cur)
        nxt = words[i + 1]["text"] if i + 1 < len(words) else ""
        ends_phrase = bool(re.search(r"[.,!?;:।…—]$", w["text"]))
        full = len(cur) >= max_words or len(text) >= max_chars
        if ends_phrase or not nxt:
            chunks.append(cur)
            cur = []
        elif full:
            if _plain(nxt) in GLUE and len(text) + len(nxt) <= max_chars + 9:
                continue  # keep the postposition with its noun; break after it
            if len(cur) >= 2 and _plain(cur[-1]["text"]) not in GLUE and _plain(nxt) in GLUE:
                carry = cur.pop()  # move the noun forward so it stays with its postposition
                chunks.append(cur)
                cur = [carry]
            else:
                chunks.append(cur)
                cur = []
    if cur:
        chunks.append(cur)
    # merge a lonely one-word tail into the previous caption when it fits
    merged = []
    for ch in chunks:
        if merged and len(ch) == 1 and len(merged[-1]) < max_words + 1 and \
                not re.search(r"[.!?।…]$", merged[-1][-1]["text"]) and \
                len(" ".join(x["text"] for x in merged[-1] + ch)) <= max_chars + 6:
            merged[-1] = merged[-1] + ch
        else:
            merged.append(ch)
    return merged


def write_ass(words: list[dict], hook: str, path: Path, rc: dict, total: float,
              cards: list[dict] | None = None, scene_images: list[Path] | None = None,
              visual_plan: dict | None = None, scenes: list[dict] | None = None,
              beat_plan: dict | None = None, extra_events: list[str] | None = None):
    """Compact, subject-aware documentary typography without opaque black bars.

    Hooks and fact cards are placed using actual scene frames, protecting faces
    and visually busy content; normal subtitles remain at their old position.
    All facts come from the validated upstream plan—no new claims generated.
    """
    from . import smart_graphics
    W, H = int(rc.get("width", 1080)), int(rc.get("height", 1920))
    font = rc.get("caption_font", "Nirmala UI")
    size = max(int(rc.get("caption_size", 88)), 84)
    hook_size = min(76, max(52, int(size * 0.76)))
    card_size = min(58, max(38, int(size * 0.57)))
    hi = rc.get("caption_highlight", "&H0000E5FF").rstrip("&") + "&"
    # BorderStyle=1 draws a subtle outline/shadow, NOT the opaque black box
    # seen in v3.3 screenshots. Keep Cap unchanged for consistent subtitles.
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Cap,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,6,3,2,70,70,{int(H * 0.30)},1",
        f"Style: Hook,{font},{hook_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,4,2,5,70,70,0,1",
        f"Style: Card,{font},{card_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,3,2,5,75,75,0,1",
    ]
    if visual_plan and scenes:
        from . import visual_director
        lines.extend(visual_director.styles(font, H))
    from . import explainer
    hook_end = min(float(rc.get('hook_seconds', 3.0)), total) if hook else 0.0
    x_styles, x_events, x_used = [], [], set()
    if beat_plan is not None and scenes:
        skip = set()
        if visual_plan:
            from . import visual_director as _vd
            skip = {int(a["scene"]) for a in visual_plan.get("aids", []) if a.get("enabled")} \
                if visual_plan.get("enabled") and visual_plan.get("verified") else set()
        x_styles, x_events, x_used = explainer.events(beat_plan, scenes, rc, hook_end=hook_end, skip_scenes=skip)
    else:
        x_styles = explainer.styles(font, H)
    lines.extend(x_styles)
    lines.extend(["", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"])
    used_aids = set()
    visual_events = []
    if visual_plan and scenes:
        from . import visual_director
        visual_events, used_aids = visual_director.events(visual_plan, scenes, rc)
    for c in cards or []:
        if int(c.get("scene", -1)) in used_aids:
            continue
        start = float(c['start'])
        if hook and start < float(rc.get('hook_seconds', 3.0)):
            start = float(rc.get('hook_seconds', 3.0)) + .08
        end = min(total,float(c['end']))
        if end-start < 0.85:
            continue
        if int(c.get('scene', -1)) in x_used:
            continue  # the explainer already shows this fact, animated and placed
        try:
            from . import layout
            card_boxes = layout.timeline_boxes(scenes or [], start, end)
        except Exception:
            card_boxes = None
        lines.extend(explainer.card_events(_clean(c['text']), rc, start, end, boxes=card_boxes))
    if hook:
        first_image = scene_images[0] if scene_images else None
        y=smart_graphics.overlay_y(first_image,kind='hook',output_height=H)
        lines.extend(explainer.hook_events(_clean(hook), rc, y, hook_end))
    lines.extend(visual_events)
    lines.extend(x_events)
    lines.extend(extra_events or [])  # v4.1 maps, clocks, timelines (effects.py)
    chunks = chunk_words(words)
    for ci, ch in enumerate(chunks):
        next_start = chunks[ci + 1][0]["start"] if ci + 1 < len(chunks) else total
        chunk_end = min(next_start, ch[-1]["end"] + 0.35) if next_start - ch[-1]["end"] < 0.6 else ch[-1]["end"] + 0.25
        for k, w in enumerate(ch):
            start = w["start"]
            end = ch[k + 1]["start"] if k + 1 < len(ch) else chunk_end
            parts = []
            for j, x in enumerate(ch):
                t = _clean(x["text"])
                parts.append(rf"{{\c{hi}\fscx108\fscy108}}{t}{{\c&H00FFFFFF&\fscx100\fscy100}}" if j == k else t)
            pop = r"{\fscx92\fscy92\t(0,90,\fscx100\fscy100)}" if k == 0 else ""
            lines.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(max(end, start + 0.08))},Cap,,0,0,0,,{pop}{' '.join(parts)}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- final
def concat_audio(paths: list[Path], out: Path, folder: Path):
    lst = folder / "audio_list.txt"
    lst.write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in paths), encoding="utf-8")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-ar", "48000", "-ac", "2", out])


def pick_music(music_dir: Path) -> Path | None:
    if not music_dir.exists():
        return None
    tracks = [p for p in music_dir.iterdir() if p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg"}]
    return random.choice(tracks) if tracks else None


def render_clips(folder: Path, scenes: list[dict], rc: dict, workers: int = 3,
                 mc: dict | None = None, cinematic: dict | None = None, template: dict | None = None,
                 plan_scenes: list[dict] | None = None):
    """Render every source shot only once, preserving audio-boundary timing."""
    from concurrent.futures import ThreadPoolExecutor
    from . import continuity
    W, H, fps, crf = int(rc["width"]), int(rc["height"]), int(rc["fps"]), int(rc.get("crf", 18))
    styles = None
    if (cinematic or {}).get("enabled", True):
        edit_plan = continuity.get_or_create(folder, scenes, template=template, plan_scenes=plan_scenes)
        fades = continuity.fade_lengths(edit_plan, scenes, fps)
        styles = [b["style"] for b in edit_plan["boundaries"]]
        # a transition that the length limit shrank to nothing becomes a clean cut
        styles = [st if (st == "cut" or f >= 2 / fps) else "cut" for st, f in zip(styles, fades)]
        fades = [f if (st != "cut") else round(1.0 / fps, 8) for st, f in zip(styles, fades)]
    else:
        # Film-style cuts are still preferable to random slide/circle transitions.
        fades = [0.0] * max(0, len(scenes) - 1)
    render_clips.last_styles = styles
    clips_dir = folder / "scene_clips"
    clips_dir.mkdir(exist_ok=True)
    jobs = []
    for i, shot in enumerate(scenes):
        L = float(shot["audio"]["duration"]) + (fades[i] if i < len(fades) else 0.0)
        jobs.append((i, shot, L, clips_dir / f"shot_{i + 1:02d}.mp4"))

    from . import living, shot_director
    shot_cfg = {"shots": (mc or {}).get("_shots", {"enabled": True})}
    for i, shot, length, dest in jobs:
        if shot["kind"] != "image":
            continue
        masked = not (mc or {}).get("ignore_saved_masks", False) and living.has_masks(Path(shot["src"]))
        try:
            sharp = shot_director.sharpness_check(Path(shot["src"]))
        except Exception:
            sharp = None
        shot["shots"] = shot_director.plan_shots(length, shot["audio"].get("words", []), shot.get("intel"),
                                                 shot.get("motion", "zoom_in"), masked=masked, cfg=shot_cfg,
                                                 opening=(i == 0), sharp=sharp)

    def one(job):
        i, shot, length, dest = job
        if shot["kind"] == "video":
            video_clip(shot["src"], dest, length, W, H, fps, crf)
        elif len(shot.get("shots") or []) > 1 and any("punch" in s for s in shot["shots"]):
            # v5.0: masked living scene: one continuous render, then punch-in cuts on the finished frames
            whole = dest.with_name(dest.stem + "_whole.mp4")
            shot["fx_used"] = still_clip(shot["src"], whole, length, shot.get("motion", "zoom_in"),
                                         W, H, fps, crf, split_after=0.0, opening=(i == 0),
                                         fx=shot.get("fx") or [], mc={**(mc or {}), "_intel": shot.get("intel")},
                                         seed=i * 7 + 3)
            try:
                punch_cuts(whole, dest, shot["shots"], W, H, fps, crf)
                whole.unlink(missing_ok=True)
            except Exception as exc:
                print(f"  ! punch-in cuts skipped ({str(exc)[-120:]})")
                whole.replace(dest)
        elif len(shot.get("shots") or []) > 1:
            shot["fx_used"] = multi_shot_clip(shot, dest, length, W, H, fps, crf, mc or {}, i)
        else:
            # Continuous camera: one move per picture when no meaningful close-up exists.
            shot["fx_used"] = still_clip(shot["src"], dest, length, shot.get("motion", "zoom_in"),
                                         W, H, fps, crf, split_after=0.0, opening=(i == 0),
                                         fx=shot.get("fx") or [], mc={**(mc or {}), "_intel": shot.get("intel")},
                                         seed=i * 7 + 3)
        return dest

    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        clips = list(ex.map(one, jobs))
    return clips, [item[2] for item in jobs], fades


def _effect_graphics(effects, scenes, rc):
    """v4.2: maps, clocks and timelines placed in empty space, now that the camera shots are known."""
    if not (effects or {}).get("graphics"):
        return []
    try:
        from . import effects as effects_mod
        return effects_mod.graphic_events(effects, scenes, rc)
    except Exception as exc:  # graphics must never stop a video
        print(f"  ! effect graphics skipped: {str(exc)[:160]}")
        return []


def assemble(folder: Path, scenes: list[dict], hook: str, rc: dict, music: Path | None,
             narration: Path, fx_bed: Path | None = None, workers: int = 3, mc: dict | None = None,
             cinematic: dict | None = None, visual_plan: dict | None = None,
             beat_plan: dict | None = None, template: dict | None = None,
             effects: dict | None = None, plan_scenes: list[dict] | None = None) -> Path:
    """scenes: [{'kind': 'image'|'video', 'src': Path, 'motion': str, 'audio': {'duration','words'}}]
    narration: the finished (mastered) voice track whose timing matches the scene durations."""
    fps, crf = int(rc["fps"]), int(rc.get("crf", 18))
    clips, lengths, fades = render_clips(folder, scenes, rc, workers, mc, cinematic, template=template,
                                         plan_scenes=plan_scenes)
    styles = getattr(render_clips, "last_styles", None)
    words, t0 = [], 0.0
    for s in scenes:
        a = s["audio"]
        words += [{"text": w["text"], "start": w["start"] + t0, "end": w["end"] + t0} for w in a["words"]]
        t0 += a["duration"]
    total = t0
    join_with_transitions(clips, lengths, folder / "picture.mp4", fades, crf, fps, styles=styles)
    cards, t1 = [], 0.0
    for i, s in enumerate(scenes, 1):
        if s.get("card"):
            cards.append({"scene": i, "text": s["card"], "start": t1 + 0.15, "end": t1 + min(s["audio"]["duration"], 3.2), "image": s.get("src") if s.get("kind") == "image" else None})
        t1 += s["audio"]["duration"]
    write_ass(words, hook, folder / "captions.ass", rc, total, cards,
              scene_images=[Path(s["src"]) for s in scenes if s.get("kind") == "image"],
              visual_plan=visual_plan, scenes=scenes, beat_plan=beat_plan,
              extra_events=list((effects or {}).get("ass", [])) + _effect_graphics(effects, scenes, rc))

    lufs = rc.get("target_lufs", -14)
    norm = f"loudnorm=I={lufs}:TP=-1.5:LRA=11,aresample=48000"
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", "picture.mp4", "-i", str(narration.resolve())]
    parts, mix, idx = [], ["[nv]"], 2
    splits = 1 + bool(music) + bool(fx_bed)
    parts.append(f"[1:a]aresample=48000,asplit={splits}" + "".join(f"[n{k}]" for k in range(splits)))
    parts[-1] = parts[-1].replace("[n0]", "[nv]", 1)
    k = 1
    # v4.4: a short music tail, so the track does not "end" and the loop back to the start stays smooth
    mfade = 0.6 if rc.get("loop_ending", True) else 1.8
    if music:
        cmd += ["-stream_loop", "-1", "-i", str(music.resolve())]
        parts.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,volume={rc.get('music_volume', 0.22)},"
                     f"afade=t=in:d=0.6,afade=t=out:st={max(0, total - mfade):.2f}:d={mfade}[m];"
                     f"[m][n{k}]sidechaincompress=threshold=0.03:ratio=10:attack=15:release=400[md]")
        mix.append("[md]")
        idx += 1
        k += 1
    if fx_bed:
        cmd += ["-i", str(fx_bed.resolve())]
        parts.append(f"[{idx}:a]aresample=48000[fx];[fx][n{k}]sidechaincompress=threshold=0.05:ratio=3:attack=20:release=300[fxd]")
        mix.append("[fxd]")
    if len(mix) > 1:
        parts.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0,{norm}[a]")
    else:
        parts[0] = f"[1:a]{norm}[a]"
    # v4.1: colour grade of the edit template, then weather/atmosphere overlays, then all text
    vchain, vlabel = [], "[0:v]"
    next_in = 2 + bool(music) + bool(fx_bed)
    loop_sec = float(rc.get("loop_ending_seconds", 0.45))
    if rc.get("loop_ending", True) and total > 6 and (folder / "picture.mp4").exists():
        # v4.4 loop ending: the last instant dissolves into the video's own first frame, so a replay flows
        # straight on (Shorts count every replay as a view). Before the grade, so both frames get the same look;
        # the still outlasts the video so the very last frame is the first one.
        try:
            run(["ffmpeg", "-y", "-v", "error", "-ss", "0.04", "-i", "picture.mp4", "-frames:v", "1",
                 "loop_first.png"], cwd=folder)
            cmd += ["-loop", "1", "-t", f"{total + 1:.3f}", "-i", "loop_first.png"]
            li, next_in = next_in, next_in + 1
            st_ = max(0.0, total - loop_sec)
            vchain.append(f"[{li}:v]scale={rc['width']}:{rc['height']},format=rgba,"
                          f"fade=t=in:st={st_:.3f}:d={loop_sec - 0.05:.3f}:alpha=1[lp];"
                          f"{vlabel}[lp]overlay=eof_action=pass:enable='gte(t,{st_:.3f})'[lpv]")
            vlabel = "[lpv]"
        except RuntimeError as exc:
            print(f"  ! loop ending skipped: {str(exc)[-160:]}")
    screen = (effects or {}).get("screen") or []
    screen_step = ""
    if screen:  # v4.3: push-ins, camera shake, flashes, heartbeat and flashback on the picture itself
        from . import asset_library
        screen, dropped = asset_library.safe_screen_items(screen, total)
        if dropped:
            print(f"  ! screen effects dropped (formula not safe for the whole video): "
                  f"{', '.join(d.get('type', '?') for d in dropped)}")
        sf = asset_library.screen_filter(screen, int(rc["width"]), int(rc["height"]))
        screen_in = vlabel
        screen_step = f"{vlabel}{sf}[sc]" if sf else ""
        if sf:
            vchain.append(f"{vlabel}{sf}[sc]")
            vlabel = "[sc]"
    grade = (effects or {}).get("grade", "")
    if grade:
        vchain.append(f"{vlabel}{grade}[g]")
        vlabel = "[g]"
    for k, ov in enumerate((effects or {}).get("overlays", [])):
        path, a, b = Path(ov["path"]), float(ov["start"]), float(ov["end"])
        if not path.is_file() or b - a < 0.2:
            continue
        cmd += ["-itsoffset", f"{a:.3f}", "-i", str(path.resolve())]
        idx_ov, next_in = next_in, next_in + 1
        vchain.append(f"[{idx_ov}:v]scale={rc['width']}:{rc['height']},format=rgba,"
                      f"fade=t=in:st={a:.3f}:d=0.25:alpha=1,fade=t=out:st={max(a, b - 0.3):.3f}:d=0.3:alpha=1[o{k}];"
                      f"{vlabel}[o{k}]overlay=eof_action=pass:enable='between(t,{a:.3f},{b:.3f})'[w{k}]")
        vlabel = f"[w{k}]"
    vchain.append(f"{vlabel}ass=captions.ass[v]")
    cmd += ["-filter_complex", f"{';'.join(vchain)};{';'.join(parts)}", "-map", "[v]", "-map", "[a]",
            "-t", f"{total:.3f}", "-r", fps, *encoder(True, crf, float(rc.get("max_mbps", 16) or 0)),
            "-profile:v", "high", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart", "final_video.mp4"]
    try:
        run(cmd, cwd=folder)
    except RuntimeError as exc:
        if not screen_step or "[sc]" not in cmd[cmd.index("-filter_complex") + 1]:
            raise
        # v4.3.1 guard: if the push-in / shake pass is what FFmpeg refused, render once more without it
        # (one retry only, never a loop) so the video still comes out, and say why in the log.
        print(f"  ! final render failed with screen effects, retrying once without them: {str(exc)[-300:]}")
        i = cmd.index("-filter_complex") + 1
        cmd[i] = cmd[i].replace(screen_step + ";", "", 1).replace("[sc]", screen_in)
        run(cmd, cwd=folder)
    return folder / "final_video.mp4"
