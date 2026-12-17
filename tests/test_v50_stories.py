"""v5.0 Stories 18-24: screen tools (phone, stamps, punch word, time jump, Part 2), story sound, depth camera."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from studio.stories import fx, media, samples, writer

SYN = {k: "/x.wav" for k in ("ding", "pop", "typing", "buzz", "hit", "burn", "heartbeat", "riser")}


def W(text, t0=0.0):
    return [{"text": x, "start": t0 + i * 0.3, "end": t0 + i * 0.3 + 0.25} for i, x in enumerate(text.split())]


def story_and_voice():
    st = writer.normalise(samples.pick({"genre": "adventure"}))
    voice = [{"path": "", "duration": 4.0, "words": W(s["narration"])} for s in st["scenes"]]
    times = [(i * 4.0, i * 4.0 + 4.0) for i in range(len(voice))]
    return st, voice, times


def test_writer_keeps_clean_screen_tools_and_drops_bad_ones():
    s = writer.screen_tools({"stamp": "रात 2:14 · हॉस्टल", "punch_word": "तीन शब्द यहाँ हैं",
                             "phone": {"kind": "chat", "messages": [{"from": "ME", "text": "कहाँ हो?"}, "x"]}})
    assert s["stamp"] == "रात 2:14 · हॉस्टल" and "punch_word" not in s
    assert s["phone"]["messages"] == [{"from": "me", "text": "कहाँ हो?"}]
    assert writer.screen_tools({"phone": {"kind": "whatsapp"}}) == {}
    assert writer.normalise({"series": "yes", "scenes": []})["series"] is False


def test_phone_text_goes_through_the_safety_check():
    st = writer.normalise(samples.pick({"genre": "adventure"}))
    st["scenes"][4]["phone"]["messages"][0]["text"] = "उसकी लाश मिली"
    assert any("SAFETY" in p for p in writer.safety_problems(st))


def test_story_tools_draw_and_cue():
    st, voice, times = story_and_voice()
    st["series"] = True
    out = fx.build(st, voice, times, {"width": 1080, "height": 1920}, {}, synth=SYN, pause=0.45)
    sh = out["shown"]
    assert sh["phone"] == 1 and sh["stamps"] == 2 and sh["punch"] and sh["part2"]
    ev = "\n".join(out["events"])
    assert "दादाजी" in ev and "जल्दी लौटना।" in ev and "भाग 2" in ev
    names = [Path(c["path"]).name for c in out["cues"]]
    assert all(c["path"] == "/x.wav" for c in out["cues"]) and len(names) >= 8
    twist = [s["beat"] for s in st["scenes"]].index("twist")
    assert out["music"]["dip"] and abs(out["music"]["dip"][0][1] - (times[twist][0] + 0.1)) < 1e-6
    assert out["music"]["lift_from"] == times[twist + 1][0]
    assert all(", SB" not in e or "\\p1" in e for e in out["events"])


def test_time_jump_and_typewriter_keep_letters_whole():
    assert fx.time_jump({"narration": "तीन दिन बाद फ़ोन फिर बजा।"}) == "तीन दिन बाद"
    assert fx.time_jump({"narration": "वो बाद में आया।"}) == ""
    steps = fx.typed_prefixes("रात 2:14 · हॉस्टल")
    assert steps[-1] == "रात 2:14 · हॉस्टल"
    assert not any(p.endswith("\u094D") or p.endswith("ह") and steps[-1].startswith(p + "ॉ") for p in steps)
    assert "हॉ" in "".join(steps) and not any(p.endswith("स्") for p in steps)


def test_music_dips_and_lifts():
    v = media.music_volume(0.12, {"dip": [(10.0, 10.5)], "lift_from": 14.0})
    assert "between(t,10.000,10.500),0.25" in v and "gte(t,14.000),1.35" in v and "eval=frame" in v
    assert media.music_volume(0.12, None) == "volume=0.12"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs FFmpeg")
def test_twist_pause_adds_silence(tmp_path):
    wav = tmp_path / "a.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=d=1", str(wav)], check=True)
    st = {"scenes": [{"beat": "turn"}, {"beat": "twist"}]}
    voice = [{"path": str(wav), "duration": 1.0, "words": []}, {"path": str(wav), "duration": 1.0, "words": []}]
    assert fx.twist_pause(voice, st, tmp_path, 0.45) == 0.45
    assert voice[0]["duration"] == pytest.approx(1.45) and voice[0]["path"].endswith("_held.wav")
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                          voice[0]["path"]], capture_output=True, text=True).stdout
    assert float(out) == pytest.approx(1.45, abs=0.05)
    assert voice[1]["duration"] == 1.0


def test_story_styles_have_no_letter_spacing():
    # letter spacing breaks Devanagari shaping in libass (dotted circles instead of vowel signs)
    for st in fx.STYLES:
        assert st.split(",")[13] == "0", st
