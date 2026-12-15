"""Put a kids' video together: animated scenes + big friendly captions + cartoon assets + quiz moments
+ voices, music and sound effects, then loudness to YouTube's -14 LUFS."""
from __future__ import annotations

import random
import subprocess
import wave
from pathlib import Path

import numpy as np

from .. import render as base_render
from . import assets as A
from .animate import FLOOR, is_flying, layout, plan_shots, to_screen
from .sound import SR, music, mood_for, sfx_library

CHIP = [A.PINK, A.BLUE, A.GREEN, A.ORANGE, A.PURPLE, A.TEAL]
SKY_Y, CAPTION_Y, CARD_Y = 0.335, 0.19, 0.215


# ---------------------------------------------------------------- timeline
def timeline(voice: list[dict], fps: int) -> list[tuple[float, float]]:
    """Scene start/end on the video clock (frame-exact, so sound and picture never drift)."""
    out, t = [], 0.0
    for v in voice:
        d = max(1, round(v["duration"] * fps)) / fps
        out.append((t, t + d))
        t += d
    return out


def _who_colour(story: dict) -> dict:
    return {c["id"]: CHIP[i % len(CHIP)] for i, c in enumerate(story.get("cast", []))}


def _answer_index(it: dict) -> int:
    ans = (it.get("answer") or "").strip()
    for i, o in enumerate(it.get("options") or []):
        core = o.split()[0] if o.split() else o
        if o and (o in ans or ans in o or core in ans):
            return i
    return 1 if len(it.get("options") or []) > 1 else 0


# ---------------------------------------------------------------- captions and overlays
FX_R = 95  # rough radius of a head or body effect (bulb, hearts, sparkles) at 1080 wide


def fx_spot(place: str, box, W: int, H: int, z: float, top: float) -> tuple[float, float]:
    """v4.8: where a head or body effect goes so it never covers the caption, the title or the face.
    box = (x, feet_y, width, height) on screen; top = the lowest y used by captions and titles above.
    Above the head when there is room; otherwise beside the head, on the side with more room."""
    x, feet, w, h = box
    r = FX_R * z
    head = feet - h
    lo, hi = r + 10 * z, W - r - 10 * z
    side = 1 if x < W / 2 else -1
    if place == "head":
        y = head - r * .55
        if y - r >= top:
            return min(max(x, lo), hi), y
        return min(max(x + side * (w * .42 + r * .7), lo), hi), max(top + r, head + r * .9)
    # body effects sit low on the body, under the face, and beside a big character
    y = max(top + r, feet - h * .32)
    return min(max(x + side * w * .18, lo), hi), y


def split_at_pause(words: list[dict], pause) -> list[list[dict]]:
    """Words before the child's thinking pause and words after it (times are relative to the scene)."""
    if not pause:
        return [list(words)] if words else []
    before = [w for w in words if w["start"] < pause[0]]
    after = [w for w in words if w["start"] >= pause[0]]
    return [g for g in (before, after) if g]


def build_ass(story: dict, voice: list[dict], times: list, sprites: dict, rc: dict, path: Path) -> tuple[list[dict], dict]:
    """Writes captions.ass. Returns (sound cues, stats)."""
    W, H = int(rc.get("width", 1080)), int(rc.get("height", 1920))
    B = A.Board(W=W, H=H, font=rc.get("caption_font", "Nirmala UI"))
    z = B.z
    cues: list[dict] = []
    used: list[str] = []
    names = {c["id"]: c["name"] for c in story.get("cast", [])}
    colours = _who_colour(story)
    fs = float(rc.get("caption_size", 86)) * z

    def cue(t, sid, gain=0.7):
        cues.append({"t": max(0.0, t), "id": sid, "gain": gain})

    shots = plan_shots(story["scenes"], sprites, W, H)
    for k, (sc, va, (t0, t1)) in enumerate(zip(story["scenes"], voice, times)):
        cam = shots[k]
        lay = {}  # where each character is on screen in this scene's framing
        for cid, (x_, y_, w_, h_, s_) in layout(sc, sprites, W, H).items():
            sx_, sy_ = to_screen(x_, y_, cam, W, H)
            o_ = next(o for o in sc["on_stage"] if o["id"] == cid)
            if is_flying(story, o_):  # drawn .22 of its height up in the air
                sy_ -= .22 * h_ * cam["zoom"]
            lay[cid] = (sx_, sy_, w_ * cam["zoom"], h_ * cam["zoom"], s_ * cam["zoom"])
        floor_y = to_screen(0, FLOOR * H, cam, W, H)[1]
        who = sc["speaker"] if sc["speaker"] in lay else (sc["on_stage"][0]["id"] if sc["on_stage"] else None)
        hx, hy = (lay[who][0], lay[who][1] - lay[who][3]) if who else (W / 2, H * .45)
        bx, by_ = (lay[who][0], lay[who][1] - lay[who][3] / 2) if who else (W / 2, H * .6)
        it = sc.get("interaction")
        pause = [t0 + va["pause"][0], t0 + va["pause"][1]] if va.get("pause") else None
        hide_caps = sc["beat"] == "moral" and story.get("moral")
        # captions, word by word
        if not hide_caps:
            # v4.7: the question and the answer are captioned apart, so a caption never mixes the two and the
            # answer ("बिल्कुल सही!") cannot show during the countdown
            groups = split_at_pause(va["words"], va.get("pause"))
            chunks, ends = [], []
            for g, grp in enumerate(groups):
                cs = base_render.chunk_words(grp, max_words=4, max_chars=22)
                for ci_, ch in enumerate(cs):
                    if ci_ + 1 < len(cs):
                        ends.append(t0 + cs[ci_ + 1][0]["start"])
                    elif g == 0 and len(groups) > 1:
                        ends.append(pause[0])
                    else:
                        ends.append(t0 + ch[-1]["end"] + .45)
                chunks += cs
            for ci, ch in enumerate(chunks):
                a = t0 + ch[0]["start"]
                nxt = ends[ci]
                if pause and a < pause[0] < nxt:
                    nxt = pause[0]
                b = min(nxt, t1)
                spk = ch[0].get("who", "narrator")
                cy = H * (.37 if pause and a >= pause[1] - .01 else CAPTION_Y)  # under the quiz card
                if spk in names:
                    B.ev(85, a, b, rf"\an7\pos({W / 2:.0f},{cy - 100 * z:.0f})\p1\bord3\shad0\3c{A.WHITE}\1c{colours[spk]}"
                                   rf"\fad(80,80)", A.rrect(len(names[spk]) * 26 * z + 90 * z, 64 * z, 32 * z) + r"{\p0}")
                    B.text(86, a, b, W / 2, cy - 100 * z, names[spk], 46 * z, A.WHITE, outline=3 * z, fad=(80, 80))
                for wi, w in enumerate(ch):
                    wa = t0 + w["start"] if wi else a
                    wb = t0 + ch[wi + 1]["start"] if wi + 1 < len(ch) else b
                    if wb - wa < .03:
                        continue
                    parts = []
                    for j, x in enumerate(ch):
                        word = A.safe_text(x["text"], 30)
                        parts.append(rf"{{\1c{A.YELLOW}\fscx112\fscy112}}{word}{{\1c{A.WHITE}\fscx100\fscy100}}" if j == wi
                                     else word)
                    tag = rf"\an5\pos({W / 2:.0f},{cy:.0f})\fn{B.font}\fs{fs:.0f}\b1\bord{7 * z:.1f}\shad3" \
                          rf"\1c{A.WHITE}\3c{A.INK}\4c&H70000000&\q2"
                    if wi == 0 and ci == 0:
                        tag += r"\fad(90,0)"
                    B.lines.append(f"Dialogue: 80,{A._t(wa)},{A._t(wb)},K,,0,0,0,,{{{tag}}}" + " ".join(parts))
        # frames: title on the hook, lesson card on the moral, goodbye on a bedtime ending
        if k == 0:
            title = A.safe_text(story.get("title", ""), 80).strip(" 🐰🌙⭐✨")
            A.draw(B, "title_ribbon", t0 + .35, t1, W / 2, H * .30, k, text_=title)
            cue(t0 + .35, "whoosh", .5)
        if hide_caps:
            A.draw(B, "moral_card", t0 + .1, t1, W / 2, H * CARD_Y, k, text_=A.safe_text(story["moral"], 160))
            cue(t0 + .1, "chime", .6)
            used.append("moral_card")
        if k == len(story["scenes"]) - 1 and story.get("format") == "bedtime":
            A.draw(B, "the_end", t1 - 2.2, t1, W / 2, H * .33, k, text_="शुभ रात्रि!")
            used.append("the_end")
        # effect assets: the writer's choice, then words in the line, then the mood
        fx = list(sc.get("fx") or [])
        line = sc.get("line", "")
        for hit in ([] if hide_caps else A.triggered(line)):  # the lesson card needs a clear stage
            if hit not in fx and len(fx) < 2 and A.CATALOG[hit].place not in ("card",):
                fx.append(hit)
        if not fx and A.MOOD_ASSET.get(sc.get("mood")):
            fx.append(A.MOOD_ASSET[sc["mood"]])
        if sc["beat"] == "celebrate" and not any(A.CATALOG[f].place == "full" for f in fx):
            fx.append("confetti")
        for n, fid in enumerate(fx[:3]):
            a_ = A.CATALOG[fid]
            if a_.kind == "interaction" and fid not in ("think_cloud", "thumbs_up", "clap_hands", "sound_waves"):
                continue
            start = t0 + va["line_start"] + .15 + n * .35
            for w in va["words"]:  # start when the trigger word is spoken
                if any(tr in w["text"] for tr in a_.triggers if tr):
                    start = t0 + w["start"]
                    break
            end = min(t1 - .05, start + (3.2 if a_.place in ("sky", "full") else 2.4))
            if pause and a_.place in ("card",):
                continue
            top = H * CAPTION_Y + 80 * z
            if k == 0:
                top = max(top, H * .30 + 80 * z)  # the title ribbon
            if pause:
                top = max(top, H * .37 + 80 * z)  # the quiz card and the answer caption under it
            spot = None
            if who and a_.place in ("head", "speaker"):
                spot = fx_spot(a_.place, (lay[who][0], lay[who][1], lay[who][2], lay[who][3]), W, H, z, top)
            elif a_.place in ("head", "speaker"):
                spot = (W / 2, max(top + FX_R * z, H * .5))
            if a_.place == "sky":  # v4.8: a cloud or rain effect never sits on a character's head
                heads = [(v[0], v[1] - v[3], v[2]) for v in lay.values() if v[1] - v[3] < H * SKY_Y + 2.2 * FX_R * z]
                free = [c for c in (W * random.Random(k).uniform(.3, .7), W * .2, W * .8)
                        if all(abs(c - hx_) > hw_ * .45 + 1.6 * FX_R * z for hx_, _hy, hw_ in heads)]
                if not free:
                    continue
                sky_x = free[0]
            else:
                sky_x = W / 2
            x, y = {"head": spot, "speaker": spot, "sky": (sky_x, H * SKY_Y),
                    "ground": (W / 2, min(H * .9, floor_y + H * .065)), "feet": (bx + 190 * z if bx < W * .6 else bx - 190 * z, floor_y), "card": (W / 2, max(H * .30, top + 150 * z)), "full": (W / 2, H / 2)}.get(a_.place, (W / 2, H / 2))
            # v4.8: confetti, rain, star bursts and the like never fall across the caption or the title
            B.clip_top = top - 40 * z if a_.place in ("full", "sky", "card") else 0.0
            drawn = A.draw(B, fid, start, end, x, y, k * 10 + n)
            B.clip_top = 0.0
            if drawn:
                used.append(fid)
                cue(start, a_.sound, .55 if a_.kind in ("nature",) else .7)
        # quiz moments
        if it and pause:
            p0, p1 = pause
            rv = [t0 + va["reveal"][0], t0 + va["reveal"][1]] if va.get("reveal") else None
            card_end = (rv[1] if rv else p1) + .3
            typ = it["type"]
            if typ == "choose":
                A.draw(B, "quiz_card", p0, card_end, W / 2, H * CARD_Y, k, prompt=it["prompt"], options=it["options"],
                       right=_answer_index(it), reveal_at=p1)
                used.append("quiz_card")
            elif typ == "repeat":
                A.draw(B, "repeat_bubble", p0, card_end, W / 2, H * CARD_Y, k,
                       phrase=it.get("answer") or it.get("prompt"))
                used.append("repeat_bubble")
                A.draw(B, "sound_waves", p0 + .4, p1, hx, hy, k)
            else:
                A.draw(B, "quiz_card", p0, card_end, W / 2, H * CARD_Y, k, prompt=it["prompt"])
                used.append("quiz_card")
            cue(p0, "pop", .8)
            if typ == "guess":
                A.draw(B, "think_cloud", p0 + .2, p1, hx, hy, k)
                used.append("think_cloud")
            elif typ == "count":
                # the things to count appear while the question is asked; the numbers pop only when the answer
                # is spoken, one by one on each thing, so the pause never gives the answer away
                n_ = max(1, min(9, int(it.get("count") or 3)))
                item = it.get("item") or A.guess_item(it.get("prompt", ""), sc.get("line", ""))
                spots = A.item_spots(n_, W, H)
                show = t0 + max(0.0, va.get("line_start", 0.0)) + .2
                A.draw(B, "count_items", show, card_end, W / 2, H * .9, k, n=n_, item=item, spots=spots)
                used.append("count_items")
                istep = min(.45, max(.18, (card_end - show) * .25 / max(1, n_)))
                for j in range(n_):
                    cue(show + j * istep, "pop", .45)
                c0 = rv[0] + .15 if rv else p1
                c1 = rv[1] if rv else card_end
                num_spots = [(x_, y_ - 175 * z) for x_, y_ in spots]
                A.draw(B, "count_numbers", c0, card_end + .2, W / 2, H * .8, k, n=n_, spots=num_spots,
                       step=min(.55, max(.22, (c1 - c0) / max(1, n_))))
                used.append("count_numbers")
                nstep = min(.55, max(.22, (c1 - c0) / max(1, n_)))
                for j in range(n_):
                    cue(c0 + j * nstep, "pop", .7)
            elif typ == "find":
                tgt = it.get("target") if it.get("target") in lay else who
                if tgt:
                    x_, y_, w_, h_, _ = lay[tgt]
                    A.draw(B, "find_circle", p1, card_end, x_, y_ - h_ / 2, k, radius=h_ / 2 / z * .62)
                    used.append("find_circle")
                    cue(p1, "ding", .7)
            elif typ == "sound":
                A.draw(B, "sound_waves", p0 + .3, p1, hx, hy, k)
                used.append("sound_waves")
            if typ != "count":
                # the countdown sits in the card's corner, where the tick appears after it, clear of every head
                A.draw(B, "countdown_3_2_1", p0 + .3, p1, W * .82, H * CARD_Y - 120 * z, k)
                used.append("countdown_3_2_1")
                step = (p1 - p0 - .3) / 3
                for j in range(3):
                    cue(p0 + .3 + j * step, "tick", .8)
            A.draw(B, "check_tick", p1, card_end, W * .82, H * CARD_Y - 120 * z, k)
            A.draw(B, "sparkle", p1, min(card_end, p1 + 1.2), W / 2, H * CARD_Y, k)
            used += ["check_tick", "sparkle"]
            cue(p1, "correct", .8)
        # sounds for the characters' actions
        for o in sc["on_stage"]:
            snd = {"jump": ("boing", .35), "cheer": ("boing", .25), "fall": ("thud", .75), "walk_in": ("step", 0.0),
                   "spin": ("whoosh", .3), "run": ("whoosh", 0.0), "peek": ("pop", .9)}.get(o["action"])
            if snd:
                cue(t0 + snd[1], snd[0], .55)
        prev = story["scenes"][k - 1] if k else None
        if prev and prev["place"] != sc["place"]:
            cue(t0 - .4, "whoosh", .6)
            used.append(A.TRANSITIONS[0])
    path.write_text(A.ass_header(W, H, B.font) + "\n".join(B.lines) + "\n", encoding="utf-8")
    return cues, {"assets_used": sorted(set(used)), "events": len(B.lines), "shots": [x["kind"] for x in shots]}


# ---------------------------------------------------------------- audio
def _read(path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        ch, sr, n = w.getnchannels(), w.getframerate(), w.getnframes()
        x = np.frombuffer(w.readframes(n), "<i2").astype(np.float32) / 32768
    x = x.reshape(-1, ch)
    if ch == 1:
        x = np.repeat(x, 2, 1)
    if sr != SR:
        idx = np.clip((np.arange(int(len(x) * SR / sr)) * sr / SR).astype(int), 0, len(x) - 1)
        x = x[idx]
    return x[:, :2]


def mix_audio(voice: list[dict], times: list, cues: list[dict], story: dict, folder: Path, rc: dict) -> Path:
    total = times[-1][1]
    n = int(total * SR) + SR
    vo = np.zeros((n, 2), np.float32)
    for v, (t0, t1) in zip(voice, times):
        x = _read(v["path"])[: int((t1 - t0) * SR)]
        i = int(t0 * SR)
        vo[i:i + len(x)] += x
    fx = np.zeros_like(vo)
    lib = sfx_library()
    cache = {}
    last: dict[str, float] = {}
    for c in sorted(cues, key=lambda c: c["t"]):
        if c["id"] not in lib or c["t"] - last.get(c["id"], -9) < .18:
            continue
        last[c["id"]] = c["t"]
        x = cache.setdefault(c["id"], _read(lib[c["id"]]))
        i = int(c["t"] * SR)
        seg = x[: max(0, n - i)] * c["gain"] * .55
        fx[i:i + len(seg)] += seg
    mpath = music(folder / "music.wav", total + .5, mood_for(story), seed=hash(story.get("title", "")) % 1000)
    mu = _read(mpath)[:n]
    mu = np.pad(mu, ((0, n - len(mu)), (0, 0)))
    env = np.abs(vo).mean(1)  # duck the music under speech
    k = int(SR * .25)
    env = np.convolve(env, np.ones(k) / k, mode="same")
    duck = 1 - .5 * np.clip(env / .04, 0, 1)
    vol = float(rc.get("music_volume", .16))
    out = vo * 1.0 + fx + mu * (vol * 2.2) * duck[:, None]
    out = out[: int(total * SR)]
    peak = float(np.max(np.abs(out))) or 1
    out = out / max(1.0, peak / .97)
    p = folder / "mix.wav"
    with wave.open(str(p), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((out * 32767).astype("<i2").tobytes())
    return p


# ---------------------------------------------------------------- final video
def assemble(clips: list[str], mix: Path, ass: Path, out: Path, rc: dict) -> Path:
    folder = out.parent
    lst = folder / "clips.txt"
    lst.write_text("".join(f"file '{Path(c).resolve().as_posix()}'\n" for c in clips), encoding="utf-8")
    joined = folder / "joined.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                    str(joined)], check=True)
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", joined.name, "-i", mix.name, "-vf", f"ass={ass.name}",
           *base_render.encoder(final=True, crf=int(rc.get("crf", 19))), "-pix_fmt", "yuv420p", "-r",
           str(int(rc.get("fps", 30))), "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-shortest", "-movflags",
           "+faststart", out.name]
    r = subprocess.run(cmd, cwd=str(folder), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode or not out.exists():
        raise RuntimeError("FFmpeg could not finish the kids video:\n" + (r.stderr or "")[-1200:])
    joined.unlink(missing_ok=True)
    lst.unlink(missing_ok=True)
    return out


def thumbnail(video: Path, story: dict, voice: list[dict], times: list, out: Path) -> Path | None:
    """A frame from the celebration (bright, everyone happy) for the review screen."""
    k = next((i for i, s in enumerate(story["scenes"]) if s["beat"] == "celebrate"), len(times) // 2)
    t = min(times[k][0] + 1.2, times[-1][1] - .5)
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1", str(out)],
                       capture_output=True)
    return out if r.returncode == 0 and out.exists() else None


def interaction_seconds(voice: list[dict]) -> float:
    return sum(v["pause"][1] - v["pause"][0] for v in voice if v.get("pause"))

