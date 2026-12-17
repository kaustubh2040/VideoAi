"""v5.0 Stories 18-24 on-screen story tools and story sound.

S3 phone screens: a chat that fills bubble by bubble (typing dots first), an incoming call, a notification.
S4 punch word: the twist's key word fills the screen with a flash.
S5 time and place stamps typed in the corner, like "रात 2:14 · हॉस्टल".
S6 story sound: phone buzz and ding, heartbeat under the turn, a hit and half a second of silence before the
   twist line, the music dipping in that silence and lifting for the climax.
S7 time-jump cards ("3 दिन बाद") with a film-burn flash.
S8 a "भाग 2" end card when the story is a series.

Everything here is optional per scene: a story without these fields renders exactly as before. All graphics are
ASS events drawn in the same caption pass, kept out of the caption band (captions sit at 0.66 of the height).
"""
from __future__ import annotations

import re
import subprocess
import unicodedata
from pathlib import Path

from ..explainer import circle, rrect

JUMP_RE = re.compile(r"((?:\d+|एक|दो|तीन|चार|पाँच|पांच|छह|छः|सात|आठ|नौ|दस|बारह|बीस|कुछ|पूरे|अगले)\s+"
                     r"(?:दिन|दिनों|हफ़्ते|हफ्ते|हफ़्तों|महीने|महीनों|साल|सालों|घंटे|घंटों)\s+(?:बाद|के बाद))")
STYLES = [
    "Style: SPhone,{font},44,&H00FFFFFF,&H00FFFFFF,&H00101010,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
    "Style: SStamp,{font},46,&H00FFFFFF,&H00FFFFFF,&H00101010,&H64000000,1,0,0,0,100,100,0,0,1,3,2,7,0,0,0,1",
    "Style: SPunch,{font},210,&H00FFFFFF,&H00FFFFFF,&H00101010,&H78000000,1,0,0,0,100,100,0,0,1,9,6,5,0,0,0,1",
    "Style: SCard,{font},120,&H00FFFFFF,&H00FFFFFF,&H00101010,&H78000000,1,0,0,0,100,100,0,0,1,6,4,5,0,0,0,1",
    "Style: SBox,{font},20,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
]


def _t(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02}:{s:05.2f}"


def _safe(s: str) -> str:
    return str(s).replace("{", "(").replace("}", ")").replace("\\", " ").replace("\n", " ").strip()


def _ev(lines: list, layer: int, a: float, b: float, style: str, tags: str, body: str = ""):
    if b - a >= 0.04:
        lines.append(f"Dialogue: {layer},{_t(a)},{_t(b)},{style},,0,0,0,,{{{tags}}}{body}")


def typed_prefixes(text: str) -> list[str]:
    """Typewriter steps that never split a Devanagari letter from its vowel sign or half-letter."""
    text = _safe(text)
    out, cur = [], ""
    for i, ch in enumerate(text):
        cur += ch
        nxt = text[i + 1] if i + 1 < len(text) else ""
        joined = ch == "\u094D" or (nxt and unicodedata.category(nxt) in ("Mn", "Mc"))
        if not joined and ch != " ":
            out.append(cur)
    return out or [text]


def time_jump(scene: dict) -> str:
    j = str(scene.get("time_jump") or "").strip()
    if j:
        return j[:24]
    first = " ".join(str(scene.get("narration") or "").split()[:6])
    m = JUMP_RE.search(first)
    return m.group(1).replace("के बाद", "बाद") if m else ""


def _word_time(voice: dict, t0: float, word: str) -> float | None:
    key = re.sub(r"[^\wऀ-ॿ]", "", str(word or "").split()[0] if str(word or "").split() else "")
    for w in voice.get("words") or []:
        if key and key in re.sub(r"[^\wऀ-ॿ]", "", w.get("text", "")):
            return t0 + float(w["start"])
    return None


def phone_events(lines: list, cues: list, synth: dict, phone: dict, a: float, b: float, W: int, H: int, db: float):
    """A phone card in the upper half: chat bubbles, an incoming call, or a notification banner."""
    z = H / 1920
    kind = str(phone.get("kind") or "chat")
    name = _safe(phone.get("name") or "")[:22]
    if kind == "notification":
        bw, bh, x, y = W * 0.84, 150 * z, W * 0.08, H * 0.045
        tin = min(b, a + 0.25)
        _ev(lines, 6, a, b, "SBox", rf"\an7\move({x:.0f},{y - 190 * z:.0f},{x:.0f},{y:.0f},0,250)\p1\1c&H202020&\1a&H18&\bord0\shad0", rrect(bw, bh, 34 * z))
        _ev(lines, 7, tin, b, "SPhone", rf"\an7\pos({x + 34 * z:.0f},{y + 22 * z:.0f})\fs{34 * z:.0f}\b1\1c&HFFFFFF&", name or "Message")
        _ev(lines, 7, tin, b, "SPhone", rf"\an7\pos({x + 34 * z:.0f},{y + 72 * z:.0f})\fs{36 * z:.0f}\1c&HDDDDDD&", _safe(phone.get("text") or "")[:40])
        cues.append({"path": synth.get("ding"), "start": a + 0.05, "gain_db": db})
        return
    # the phone itself: a dark rounded card with a header
    px, py, pw, ph = W * 0.13, H * 0.12, W * 0.74, H * 0.42
    _ev(lines, 5, a, b, "SBox", rf"\an7\pos({px:.0f},{py:.0f})\p1\1c&H141414&\1a&H20&\3c&H505050&\bord{3 * z:.1f}\shad0\fad(180,150)", rrect(pw, ph, 46 * z))
    _ev(lines, 6, a, b, "SBox", rf"\an7\pos({px:.0f},{py:.0f})\p1\1c&H2A2A2A&\1a&H10&\bord0\shad0\fad(180,150)", rrect(pw, 110 * z, 46 * z))
    _ev(lines, 7, a, b, "SPhone", rf"\an4\pos({px + 40 * z:.0f},{py + 58 * z:.0f})\fs{40 * z:.0f}\b1\fad(180,150)", name or "Chat")
    if kind == "call":
        cx = W / 2
        _ev(lines, 7, a, b, "SPhone", rf"\an5\pos({cx:.0f},{py + ph * 0.36:.0f})\fs{50 * z:.0f}\b1\fad(180,150)", name or "Unknown")
        _ev(lines, 7, a, b, "SPhone", rf"\an5\pos({cx:.0f},{py + ph * 0.47:.0f})\fs{34 * z:.0f}\1c&HBBBBBB&\fad(180,150)", "कॉल आ रही है...")
        for k, (col, dx) in enumerate((("&H3CB043&", -0.18), ("&H3030E0&", 0.18))):
            bx, by = cx + W * dx, py + ph * 0.76
            _ev(lines, 7, a, b, "SBox", rf"\an7\pos({bx:.0f},{by:.0f})\p1\1c{col}\bord0\shad0\fad(180,150)", circle(48 * z))
            for p in range(int((b - a) / 0.9) + 1):  # pulse rings
                ra = a + p * 0.9
                _ev(lines, 6, ra, min(b, ra + 0.85), "SBox", rf"\an7\pos({bx:.0f},{by:.0f})\p1\1c{col}\1a&H90&\bord0\shad0\fscx100\fscy100\t(0,850,\fscx180\fscy180\1a&HFF&)", circle(48 * z))
        cues.append({"path": synth.get("buzz"), "start": a + 0.05, "dur": min(2.6, b - a), "loop": True, "fade": 0.2,
                     "gain_db": db})
        return
    msgs = [m for m in (phone.get("messages") or []) if isinstance(m, dict) and str(m.get("text") or "").strip()][:4]
    if not msgs:
        return
    span = max(0.6, (b - a) - 0.5)
    step = span / len(msgs)
    y = py + 140 * z
    for i, m in enumerate(msgs):
        me = str(m.get("from") or "them").lower() in ("me", "self", "मैं", "hero")
        text = _safe(m["text"])[:34]
        at = a + 0.3 + i * step
        tw = min(pw * 0.8, (len(text) * 23 + 64) * z)
        bh = 86 * z
        bx = px + pw - 30 * z - tw if me else px + 30 * z
        if not me and step > 0.7:  # typing dots first
            da = at - 0.55
            _ev(lines, 7, max(a, da), at, "SBox", rf"\an7\pos({bx:.0f},{y:.0f})\p1\1c&H3A3A3A&\bord0\shad0", rrect(120 * z, bh, 36 * z))
            for d in range(3):
                dx = bx + (32 + d * 28) * z
                _ev(lines, 8, max(a, da), at, "SBox", rf"\an7\pos({dx:.0f},{y + bh / 2:.0f})\p1\1c&HCCCCCC&\bord0\shad0\t({d * 120},{d * 120 + 200},\1c&H666666&)", circle(7 * z))
            cues.append({"path": synth.get("typing"), "start": max(a, da), "dur": 0.5, "gain_db": db - 4})
        col = "&HC67E1F&" if me else "&H3A3A3A&"  # blue for me, grey for them (BGR)
        _ev(lines, 7, at, b, "SBox", rf"\an7\pos({bx:.0f},{y:.0f})\p1\1c{col}\bord0\shad0\fscx90\fscy90\t(0,140,\fscx100\fscy100)", rrect(tw, bh, 36 * z))
        _ev(lines, 8, at, b, "SPhone", rf"\an4\pos({bx + 30 * z:.0f},{y + bh / 2:.0f})\fs{42 * z:.0f}", text)
        cues.append({"path": synth.get("pop" if me else "ding"), "start": at, "gain_db": db - (3 if me else 0)})
        y += bh + 22 * z
        if y > py + ph - bh:
            break


def build(story: dict, voice: list[dict], times: list[tuple], rc: dict, cfg: dict | None = None,
          synth: dict | None = None, pause: float = 0.0) -> dict:
    """All on-screen story tools and story sound for one story. Returns ASS styles and events, sound cues and
    how the music should dip and lift."""
    cfg = cfg or {}
    fx = cfg.get("fx", {}) if isinstance(cfg.get("fx"), dict) else {}
    if synth is None:
        from .. import audio
        synth = audio.synth_library()
    W, H = int(rc.get("width", 1080)), int(rc.get("height", 1920))
    z = H / 1920
    font = rc.get("caption_font", "Nirmala UI")
    db = float(fx.get("sfx_db", -14))
    lines: list[str] = []
    cues: list[dict] = []
    scenes = story.get("scenes") or []
    total = times[-1][1] if times else 0.0
    beats = [s.get("beat") for s in scenes]
    shown = {"phone": 0, "stamps": 0, "jumps": 0, "punch": False, "part2": False}
    last_stamp = ""
    for k, (s, v, (t0, t1)) in enumerate(zip(scenes, voice, times)):
        # S7 time jump at the start of the scene
        jump = time_jump(s) if fx.get("time_jumps", True) and k > 0 else ""
        if jump and shown["jumps"] < 2:
            b = min(t1, t0 + 1.15)
            _ev(lines, 9, t0, b, "SBox", r"\an7\pos(0,0)\p1\1c&H000000&\1a&H50&\bord0\shad0\fad(120,250)", rrect(W, H, 0))
            _ev(lines, 10, t0, min(b, t0 + 0.4), "SBox", r"\an7\pos(0,0)\p1\1c&H1E6BFF&\1a&H40&\bord0\shad0\blur30\t(0,400,\1a&HFF&)", rrect(W, H, 0))
            _ev(lines, 11, t0 + 0.08, b, "SCard", rf"\an5\pos({W / 2:.0f},{H * 0.40:.0f})\fs{120 * z:.0f}\fscx115\fscy115\t(0,300,\fscx100\fscy100)\fad(100,250)", _safe(jump))
            cues.append({"path": synth.get("burn"), "start": max(0, t0 - 0.05), "gain_db": db})
            shown["jumps"] += 1
        # S5 time and place stamp
        stamp = _safe(s.get("stamp") or "")[:32]
        if stamp and stamp != last_stamp and fx.get("stamps", True) and shown["stamps"] < 4:
            a = t0 + (1.2 if jump else 0.15)
            steps = typed_prefixes(stamp)
            dt = min(0.06, 0.7 / max(1, len(steps)))
            end = min(t1, a + 3.0)
            x, y = W * 0.07, H * 0.062
            _ev(lines, 12, a, end, "SBox", rf"\an7\pos({x - 14 * z:.0f},{y + 62 * z:.0f})\p1\1c&H00D7FF&\bord0\shad0\fscx0\t(0,{int(len(steps) * dt * 1000)},\fscx100)\fad(0,250)", rrect(min(W * 0.8, (len(stamp) * 21 + 20) * z), 5 * z, 2))
            for i, pre in enumerate(steps):
                sa = a + i * dt
                sb = a + (i + 1) * dt if i + 1 < len(steps) else end
                tag = rf"\an7\pos({x:.0f},{y:.0f})\fs{46 * z:.0f}" + (r"\fad(0,250)" if i + 1 == len(steps) else "")
                _ev(lines, 12, sa, sb, "SStamp", tag, pre)
            cues.append({"path": synth.get("typing"), "start": a, "dur": min(0.9, len(steps) * dt + 0.1), "gain_db": db - 3})
            last_stamp = stamp
            shown["stamps"] += 1
        # S3 phone screens
        phone = s.get("phone")
        if isinstance(phone, dict) and phone and fx.get("phone_screens", True) and shown["phone"] < 2:
            phone_events(lines, cues, synth, phone, t0 + (1.15 if jump else 0.05), t1, W, H, db)
            shown["phone"] += 1
        # S4 punch word on the twist
        pw = _safe(s.get("punch_word") or "")[:18]
        if s.get("beat") == "twist" and pw and fx.get("punch_word", True) and not shown["punch"]:
            at = _word_time(v, t0, pw) or (t0 + 0.25)
            b = min(t1, at + 1.0)
            _ev(lines, 13, at, min(b, at + 0.3), "SBox", r"\an7\pos(0,0)\p1\1c&HFFFFFF&\1a&H30&\bord0\shad0\t(0,300,\1a&HFF&)", rrect(W, H, 0))
            _ev(lines, 14, at, b, "SPunch", rf"\an5\pos({W / 2:.0f},{H * 0.38:.0f})\fs{210 * z:.0f}\fscx150\fscy150\t(0,160,\fscx100\fscy100)\fad(0,220)", pw)
            cues.append({"path": synth.get("hit"), "start": max(0, at - 0.02), "gain_db": db + 3})
            shown["punch"] = True
    # S6 story sound
    music = {"dip": [], "lift_from": None}
    if fx.get("story_sound", True) and scenes:
        if "turn" in beats:
            a = times[beats.index("turn")][0]
            end_k = beats.index("twist") if "twist" in beats else beats.index("turn")
            b = times[end_k][1]
            cues.append({"path": synth.get("heartbeat"), "start": a, "dur": max(0.5, b - a), "loop": True, "fade": 0.5,
                         "gain_db": db - 6})
        if "twist" in beats:
            ta = times[beats.index("twist")][0]
            gap = float(pause or 0)
            if gap:
                music["dip"].append((max(0, ta - gap), ta + 0.1))
            if not shown["punch"]:
                cues.append({"path": synth.get("hit"), "start": ta, "gain_db": db + 1})
        if "climax" in beats:
            music["lift_from"] = times[beats.index("climax")][0]
    # S8 Part 2 end card
    if story.get("series") and fx.get("part2_card", True) and total > 4:
        a = total - 1.8
        txt = _safe(fx.get("part2_text") or "भाग 2 जल्द...")
        _ev(lines, 15, a, total, "SBox", rf"\an7\pos({W * 0.17:.0f},{H * 0.33:.0f})\p1\1c&H101010&\1a&H30&\3c&H00D7FF&\bord{4 * z:.1f}\shad0\fad(250,0)", rrect(W * 0.66, 190 * z, 40 * z))
        _ev(lines, 16, a + 0.1, total, "SCard", rf"\an5\pos({W / 2:.0f},{H * 0.33 + 95 * z:.0f})\fs{100 * z:.0f}\1c&H00D7FF&\fscx80\fscy80\t(0,250,\fscx100\fscy100)\fad(200,0)", txt)
        cues.append({"path": synth.get("riser"), "start": max(0, a - 0.8), "dur": 1.2, "gain_db": db - 4})
        shown["part2"] = True
    styles = [s.format(font=font) for s in STYLES]
    cues = [c for c in cues if c.get("path")]
    return {"styles": styles, "events": lines, "cues": cues, "music": music, "shown": shown}


def twist_pause(voice: list[dict], story: dict, folder: Path, seconds: float = 0.45) -> float:
    """Adds a short silence to the end of the line before the twist (the held breath). Returns the pause."""
    scenes = story.get("scenes") or []
    beats = [s.get("beat") for s in scenes]
    if seconds <= 0 or "twist" not in beats or beats.index("twist") == 0:
        return 0.0
    k = beats.index("twist") - 1
    src = Path(voice[k]["path"])
    out = src.with_name(src.stem + "_held.wav")
    if not out.exists():
        r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", f"apad=pad_dur={seconds:.3f}", str(out)],
                           capture_output=True, text=True)
        if r.returncode or not out.exists():
            return 0.0
    voice[k] = {**voice[k], "path": str(out), "duration": float(voice[k]["duration"]) + seconds}
    return seconds
