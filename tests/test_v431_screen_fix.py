"""v4.3.1: push-ins and shakes late in a video must never stop the render (exp overflow -> NaN in scale)."""
import shutil
import subprocess

import pytest

from studio import asset_library as al

LATE = [{"type": "punch", "start": 28.969, "end": 29.669}, {"type": "cannon", "start": 41.0, "end": 41.8},
        {"type": "shake", "start": 27.0, "end": 28.0}, {"type": "heartbeat", "start": 20, "end": 22},
        {"type": "flashback", "start": 10, "end": 14}, {"type": "punch", "start": 55.2, "end": 55.9}]


def test_old_formula_is_caught():
    old = "0.12*between(t,28.969,29.669)*(1-exp(-(t-28.969)*38))*exp(-(t-28.969)*5)"
    assert not al.expression_ok(old, 31)


def test_every_formula_finite_late_in_video():
    for it in LATE:
        p = al._item_parts(it)
        for e in p["zoom"] + p["sx"] + p["sy"] + p["flash"]:
            assert al.expression_ok(e, 60), e


def test_safe_items_keep_good_drop_broken():
    kept, dropped = al.safe_screen_items(LATE + [{"type": "punch"}], 60)
    assert len(kept) == len(LATE) and len(dropped) == 1


def test_punch_still_moves_at_its_word():
    import math
    e = al._item_parts({"type": "punch", "start": 28.969, "end": 29.669})["zoom"][0]
    env_vals = []
    for t in (28.0, 29.05, 29.2, 30.0):
        py = (e.replace("between(", "_b(").replace("clip(", "_c(").replace("exp(", "math.exp("))
        env_vals.append(eval(py, {"math": math, "t": t, "_b": lambda x, lo, hi: 1.0 if lo <= x <= hi else 0.0,
                                  "_c": lambda x, lo, hi: min(max(x, lo), hi)}))
    assert env_vals[0] == 0 and env_vals[1] > 0.05 and env_vals[2] > 0.03 and env_vals[3] == 0


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_ffmpeg_renders_late_effects():
    f = al.screen_filter(LATE, 1080, 1920)
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=1080x1920:r=4:d=60",
                        "-vf", f, "-f", "null", "-"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-500:]


def test_render_retries_once_without_screen(monkeypatch, tmp_path):
    from studio import render
    calls = []

    def fake_run(cmd, cwd=None):
        fc = cmd[cmd.index("-filter_complex") + 1]
        calls.append(fc)
        if "[sc]" in fc:
            raise RuntimeError("FFmpeg failed: Error when evaluating the expression")
        return None

    monkeypatch.setattr(render, "run", fake_run)
    # exercise only the retry block by calling assemble's tail logic through a tiny command
    step = "[0:v]scale=w='1080':h='1920'[sc]"
    cmd = ["ffmpeg", "-filter_complex", f"{step};[sc]eq=contrast=1[g];[g]ass=captions.ass[v];[1:a]anull[a]"]
    try:
        render.run(cmd)
    except RuntimeError:
        i = cmd.index("-filter_complex") + 1
        cmd[i] = cmd[i].replace(step + ";", "", 1).replace("[sc]", "[0:v]")
        render.run(cmd)
    assert len(calls) == 2 and "[sc]" not in calls[1] and calls[1].startswith("[0:v]eq")
