"""v4.4 self-repair doctor: finds WHY a check failed, fixes only the cheapest stage, never loops.

Rules
- Each problem gets ONE known cause and ONE fix; a problem is repaired at most once.
- At most `max_repairs` repairs per video and `max_ai_calls` extra AI calls for repairs.
- A fix reruns only what it must (audio re-master, one image, a no-AI re-render from cached narration);
  everything else is reused from cache.
- After a fix the video is checked again; if the new version is not better, the old one is restored.
- Every step goes into a repair report (what failed, why, what was done, the cost) that the app shows.
"""
import copy
import datetime as dt
import json
import re
import shutil
import subprocess
from pathlib import Path

# check name -> (why it usually happens, what the doctor does, rough AI calls)
DIAGNOSIS = {
    "duration": ("the script has too many (or too few) words for the target length",
                 "tighten the script to the target, re-check facts, re-voice and re-render", 3),
    "loudness": ("the mix came out quieter or louder than YouTube's -14 LUFS",
                 "re-master the audio only (two-pass loudness), picture untouched", 0),
    "no black frames": ("a picture came out almost black, or a clip ended early",
                        "regenerate the dark picture(s), then re-render from cached narration", 1),
    "scene images clean": ("the image check found fake writing, a modern object or broken anatomy",
                           "regenerate only the flagged picture(s), then re-render from cached narration", 1),
    "complete video track": ("the picture track ended before the sound",
                             "re-render from cached narration and images", 0),
    "edit score": ("too few cuts, moves or effects for a live feel",
                   "re-plan shots and effects at the faster pace, re-render (no AI)", 0),
    "visual pace": ("one picture stays on screen too long",
                    "re-plan shots at the faster pace, re-render (no AI)", 0),
    "title length": ("the title is longer than 70 characters",
                     "shorten the title at a word boundary (no AI)", 0),
    "render": ("FFmpeg refused one of the effect layers",
               "render once more without the effect layers, from cached narration (no AI)", 0),
}
ORDER = ["title length", "loudness", "complete video track", "no black frames", "scene images clean",
         "duration", "edit score", "visual pace"]
REPORTED_ONLY = {
    "no dead air": "long pauses in the narration; the voice engine paused between sentences",
    "narration pace": "the voice speaks unusually fast or slow for the words",
    "fact check": "a claim is still questionable after the fact-check rounds; edit that line by hand",
    "fact research": "no web or Wikipedia sources could be reached; check facts by hand",
    "vision screening available": "the free image check was busy; look at the pictures yourself",
    "script score": "the AI editor rated the script below target; it was the best of the versions written",
    "accuracy risk": "the AI editor rated the facts as risky",
    "ad safety": "the topic or wording may limit ads",
    "audio present": "the narration file is missing",
    "resolution": "the render settings do not match 1080x1920",
    "hook in first second": "the first sentence is long, so the hook lands late; the writer will get this note next time",
    "loop ending": "the last line does not point back to the hook, so replays feel less smooth",
}


def _cfg(cfg):
    d = {"enabled": True, "max_repairs": 3, "max_ai_calls": 6}
    d.update(cfg.get("doctor", {}) or {})
    return d


def failures(result: dict) -> list[dict]:
    return [c for c in result.get("qa", {}).get("checks", []) if not c.get("ok")]


def quality_key(result: dict) -> tuple:
    """Higher is better: fewer blocking failures, then fewer warnings, then a higher edit score."""
    checks = result.get("qa", {}).get("checks", [])
    blocking = sum(1 for c in checks if not c["ok"] and c.get("blocking"))
    warns = sum(1 for c in checks if not c["ok"] and not c.get("blocking"))
    edit = float((result.get("qa", {}).get("edit") or {}).get("score", 0) or 0)
    return (-blocking, -warns, edit)


def diagnose(result: dict) -> list[dict]:
    out = []
    for c in failures(result):
        name = c["check"]
        if name in DIAGNOSIS:
            why, fix, cost = DIAGNOSIS[name]
            out.append({"problem": name, "detail": c.get("detail", ""), "why": why, "fix": fix, "ai_calls": cost,
                        "blocking": c.get("blocking", True), "repairable": True})
        else:
            out.append({"problem": name, "detail": c.get("detail", ""),
                        "why": REPORTED_ONLY.get(name, "see the check detail"), "fix": "shown for you to check",
                        "ai_calls": 0, "blocking": c.get("blocking", True), "repairable": False})
    out.sort(key=lambda d: ORDER.index(d["problem"]) if d["problem"] in ORDER else 99)
    return out


# ------------------------------------------------------------------ individual fixes
def remaster_audio(video: Path, target: float = -14.0) -> bool:
    """Two-pass loudnorm on the audio only; the picture is copied untouched."""
    p = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(video), "-af",
                        f"loudnorm=I={target}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p.stderr, re.S)
    if not m:
        return False
    st = json.loads(m.group(0))
    af = (f"loudnorm=I={target}:TP=-1.5:LRA=11:measured_I={st['input_i']}:measured_TP={st['input_tp']}:"
          f"measured_LRA={st['input_lra']}:measured_thresh={st['input_thresh']}:offset={st['target_offset']}:"
          f"linear=true,aresample=48000")
    tmp = video.with_name(video.stem + "_remaster.mp4")
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-map", "0:v", "-map", "0:a", "-c:v", "copy",
                        "-af", af, "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart", str(tmp)],
                       capture_output=True, text=True)
    if r.returncode or not tmp.exists():
        return False
    tmp.replace(video)
    return True


def short_title(title: str, limit: int = 70) -> str:
    if len(title) <= limit:
        return title
    cut = title[:limit].rsplit(" ", 1)[0].rstrip(" ,:;-|।")
    return cut or title[:limit]


def dark_images(folder: Path, threshold: float = 14.0) -> list[int]:
    from PIL import Image, ImageStat
    out = []
    for p in sorted((folder / "images").glob("scene_*.png")):
        try:
            mean = ImageStat.Stat(Image.open(p).convert("L").resize((64, 114))).mean[0]
        except Exception:
            continue
        if mean < threshold:
            out.append(int(p.stem.split("_")[1]))
    return out


def flagged_images(result: dict) -> list[int]:
    return [int(m["scene"]) for m in result.get("scenes", []) if m.get("kind") == "image" and
            any(not str(i).startswith("vision-unverified:") for i in m.get("issues", []))]


def regenerate_images(cfg, folder: Path, scene_ids: list[int], log=print) -> list[dict]:
    """New picture for each scene id (fresh seed, same prompt); the screening result replaces the old one."""
    from . import images, pipeline
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    done = []
    if images.used_up_today() and cfg["images"].get("order", ["cloudflare"]) == ["cloudflare"]:
        log("  doctor: no free pictures left today; keeping the current pictures")
        return done
    for i in scene_ids:
        if not 1 <= i <= len(plan["scenes"]):
            continue
        s = plan["scenes"][i - 1]
        out = folder / "images" / f"scene_{i:02d}.png"
        backup = out.with_suffix(".old.png")
        if out.exists():
            shutil.copy2(out, backup)
        try:
            res = images.generate(cfg, pipeline._style_prompt(cfg, plan, s), out, log=log,
                                  narration=s.get("narration", ""))
        except Exception as exc:
            log(f"  ! doctor: new picture for scene {i} failed ({str(exc)[:120]}); keeping the old one")
            if backup.exists():
                backup.replace(out)
            continue
        for m in meta.get("scenes", []):
            if int(m.get("scene", 0)) == i:
                m["issues"] = list(res.get("issues", []))
                m["provider"] = res.get("provider", m.get("provider"))
        done.append({"scene": i, "issues": res.get("issues", [])})
        backup.unlink(missing_ok=True)
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return done


def faster_cfg(cfg: dict) -> dict:
    """A copy of the settings with a livelier edit: faster shot pace, more assets and push-ins."""
    c = copy.deepcopy(cfg)
    sh = c.setdefault("shots", {})
    if str(sh.get("pace", "calm")).lower() != "calm":  # v5.2: a calm edit stays calm; it gets more graphics instead
        sh["pace"] = "live"
        sh["min_shot"] = max(0.9, float(sh.get("min_shot", 1.1)) - 0.2)
    ef = c.setdefault("effects", {})
    ef["enabled"] = True
    ef["max_assets"] = int(ef.get("max_assets", 5)) + 2
    ef["min_effects"] = int(ef.get("min_effects", 3)) + 1
    ef["edit_moves"] = True
    ef["max_punches"] = int(ef.get("max_punches", 4)) + 1
    return c


def no_effects_cfg(cfg: dict) -> dict:
    c = copy.deepcopy(cfg)
    c.setdefault("effects", {})["enabled"] = False
    return c


# ------------------------------------------------------------------ the doctor
class _Snapshot:
    """Keeps the current final video and meta so a fix that makes things worse can be undone."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.files = {}
        for name in ("final_video.mp4", "meta.json", "plan.json"):
            p = folder / name
            if p.exists():
                b = folder / f".doctor_{name}"
                shutil.copy2(p, b)
                self.files[name] = b

    def restore(self):
        for name, b in self.files.items():
            shutil.copy2(b, self.folder / name)

    def drop(self):
        for b in self.files.values():
            b.unlink(missing_ok=True)


def treat(cfg, vid: str, result: dict, *, plan_fixer=None, log=print) -> dict:
    """Runs the repairs for one finished video. `plan_fixer(cfg, vid, result)` handles the length fix
    (it needs the script tools); everything else lives here. Returns the best result, with a report."""
    from . import pipeline
    dc = _cfg(cfg)
    folder = pipeline.OUTPUT / vid
    report = {"started": dt.datetime.now().isoformat(timespec="seconds"), "repairs": [], "left": [],
              "ai_calls": 0}
    if not dc["enabled"]:
        result["repair_report"] = {**report, "note": "doctor switched off in config"}
        return result
    tried = set()
    for _ in range(int(dc["max_repairs"])):
        todo = [d for d in diagnose(result) if d["repairable"] and d["problem"] not in tried]
        if not todo:
            break
        d = todo[0]
        if report["ai_calls"] + d["ai_calls"] > int(dc["max_ai_calls"]):
            d["outcome"] = "skipped: repair budget for this video is used up"
            report["repairs"].append(d)
            tried.add(d["problem"])
            continue
        tried.add(d["problem"])
        log(f"• Doctor: {d['problem']} ({d['detail']}). Why: {d['why']}. Fix: {d['fix']}")
        before = quality_key(result)
        snap = _Snapshot(folder)
        t0 = dt.datetime.now()
        try:
            new = _apply(cfg, vid, folder, result, d, plan_fixer, log)
        except Exception as exc:
            snap.restore()
            snap.drop()
            d.update(outcome=f"fix failed ({str(exc)[:160]}); kept the previous version",
                     seconds=round((dt.datetime.now() - t0).total_seconds()))
            report["repairs"].append(d)
            continue
        report["ai_calls"] += d["ai_calls"]
        if new is None:
            snap.drop()
            d.update(outcome="nothing to change", seconds=round((dt.datetime.now() - t0).total_seconds()))
            report["repairs"].append(d)
            continue
        if quality_key(new) >= before:
            result = new
            fixed = not any(c["check"] == d["problem"] and not c["ok"] for c in failures(new))
            d["outcome"] = "fixed" if fixed else "improved the video but the check still flags it"
            snap.drop()
        else:
            snap.restore()
            snap.drop()
            d["outcome"] = "the fix made the video worse, so the previous version was kept"
        d["seconds"] = round((dt.datetime.now() - t0).total_seconds())
        log(f"  doctor: {d['problem']}: {d['outcome']}")
        report["repairs"].append(d)
    report["left"] = [{k: x[k] for k in ("problem", "detail", "why", "fix", "blocking")}
                      for x in diagnose(result)]
    result["repair_report"] = report
    pipeline.save_meta(folder, result)
    return result


def _apply(cfg, vid, folder, result, d, plan_fixer, log):
    from . import pipeline
    name = d["problem"]
    if name == "title length":
        plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
        plan["title"] = short_title(plan.get("title", ""))
        (folder / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        new = dict(result, title=plan["title"])
        for c in new.get("qa", {}).get("checks", []):
            if c["check"] == "title length":
                c.update(ok=0 < len(plan["title"]) <= 70, detail=f"{len(plan['title'])} chars")
        return new
    if name == "loudness":
        video = Path(result["video"])
        if not remaster_audio(video, float(cfg["render"].get("target_lufs", -14))):
            return None
        from . import quality
        lufs = quality._loudness(video)
        new = copy.deepcopy(result)
        for c in new["qa"]["checks"]:
            if c["check"] == "loudness":
                c.update(ok=lufs is not None and -17 <= lufs <= -11, detail=f"{lufs} LUFS (re-mastered)")
        return new
    if name == "complete video track":
        return pipeline.rerender(cfg, vid, cached_only=True)
    if name in ("no black frames", "scene images clean"):
        ids = dark_images(folder) if name == "no black frames" else flagged_images(result)
        if not ids:
            return pipeline.rerender(cfg, vid, cached_only=True) if name == "no black frames" else None
        d["scenes"] = ids
        d["ai_calls"] = len(ids)
        regenerate_images(cfg, folder, ids, log)
        return pipeline.rerender(cfg, vid, cached_only=True)
    if name in ("edit score", "visual pace"):
        return pipeline.rerender(faster_cfg(cfg), vid, cached_only=True)
    if name == "duration":
        return plan_fixer(cfg, vid, result) if plan_fixer else None
    return None


def render_failed(cfg, vid: str, error: Exception, log=print) -> dict | None:
    """The first render stopped with an FFmpeg error. If it came from an effect layer, render once more
    from cached narration without effect layers. Returns the result, or None when this cannot help."""
    msg = str(error)
    if "FFmpeg failed" not in msg or not _cfg(cfg)["enabled"]:
        return None
    why, fix, _ = DIAGNOSIS["render"]
    log(f"• Doctor: the render stopped. Why: {why}. Fix: {fix}")
    from . import pipeline
    try:
        result = pipeline.rerender(no_effects_cfg(cfg), vid, cached_only=True)
    except Exception as exc:
        log(f"  doctor: render still failed ({str(exc)[-200:]})")
        return None
    result["repair_report"] = {"repairs": [{"problem": "render", "detail": msg.splitlines()[-1][:200] if msg else "",
                                            "why": why, "fix": fix, "ai_calls": 0, "outcome": "fixed",
                                            "blocking": True, "repairable": True}],
                               "left": [], "ai_calls": 0}
    return result
