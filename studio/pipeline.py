"""Fully automated Shorts pipeline.

  python -m studio.pipeline check            # which free providers are ready
  python -m studio.pipeline auto             # v3.8: one complete video, fully automatic
  python -m studio.pipeline make --count 1   # make videos now
  python -m studio.pipeline daily            # what the scheduler runs: N videos + scheduled uploads
  python -m studio.pipeline list             # review queue
  python -m studio.pipeline approve <id>     # approve (and upload if YouTube is enabled)
  python -m studio.pipeline auth             # one-time YouTube sign-in
"""
import argparse
import os
import datetime as dt
import json
import re
import shutil
import sys
import traceback

import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import audio as audio_mod
from . import images, llm, motion, planner, quality, render, stock, tts, youtube_ready
from . import edit_templates, transitions
from . import effects as effects_mod
from .config import OUTPUT, ROOT, load_config, secret

LANG_CODES = {"Hindi": "hi", "Marathi": "mr", "English": "en"}


LOG_DIR = ROOT / "logs"


def log(msg):
    now = dt.datetime.now()
    line = f"[{now:%Y-%m-%d %H:%M:%S}] {msg}"
    print(f"[{now:%H:%M:%S}] {msg}", flush=True)
    try:
        LOG_DIR.mkdir(exist_ok=True)
        with open(LOG_DIR / "pipeline.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def _workers(cfg, key, default):
    return max(1, int(cfg.get("performance", {}).get(key, default)))


def _style_prompt(cfg, plan, s):
    style = cfg["channel"].get("visual_style", "")
    char = plan.get("character_sheet", "")
    prompt = s.get("image_prompt") or s.get("stock_query") or s["narration"]
    from . import era_look
    people = era_look.people_in(plan, s)  # v5.0: every named person keeps one fixed look
    if char and s.get("has_main_character"):
        prompt = f"{char}. {prompt}"
    for p in people:
        if p["look"] not in prompt:
            prompt = f"{p.get('name_en') or 'Same person'}: {p['look']}. {prompt}"
    if s.get("shot"):
        prompt = f"{s['shot']} shot: {prompt}"
    if plan.get("period"):
        prompt = f"{prompt}. Historically accurate for {plan['period']}"
    if s.get("setting"):  # v5.1: the real place, checked by the detail lock (Lal Mahal, not a tent camp)
        prompt = f"{prompt}. Location (checked): {s['setting']}"
    era = era_look.era_line(plan, s.get("narration", ""))
    if era and cfg.get("images", {}).get("era_look", True):
        prompt = f"{prompt}. {era}"
    return (f"{prompt}. Style: {style}. Vertical 9:16 composition, subject in the upper-centre and well inside "
            "the frame, subject clearly lit and readable on a phone screen. "
            "Historical reenactment only; period-specific clothing, architecture, tools, and materials. "
            "Never include smartphones, chat messages, phone interfaces, screenshots, modern devices, "
            "anachronistic buildings, fantasy fortresses or invented writing. "
            "No text, no letters, no captions, no logos, no watermark, no modern objects. "
            + youtube_ready.IMAGE_SAFETY + " " + youtube_ready.PERIOD_GUARD)


def _is_mock(cfg) -> bool:
    return (cfg.get("llm", {}).get("order") or [""])[0] == "mock"


def character_seed(plan: dict) -> int | None:
    """v4.0: one stable seed per main character, so the same face comes back in every scene."""
    sheet = str(plan.get("character_sheet") or "").strip()
    if not sheet:
        return None
    import hashlib
    return int(hashlib.sha1(sheet.encode("utf-8")).hexdigest()[:8], 16) % (2**31 - 1) or 1


def scene_seed(plan: dict, s: dict) -> int | None:
    """v5.0: the main character's seed, or the seed of the one named person in the scene."""
    if s.get("has_main_character"):
        return character_seed(plan)
    from . import era_look
    people = era_look.people_in(plan, s)
    return era_look.person_seed(people[0]["look"]) if len(people) == 1 else None


def audit_scene_duplicates(vis: list[dict], folder: Path, cfg: dict) -> list[dict]:
    """Final serial duplicate inspection. An issue blocks approval, never silently disappears."""
    from PIL import Image
    seen = []
    threshold = int(cfg.get("images", {}).get("duplicate_threshold", 8))
    for v in vis:
        if v.get("kind") != "image":
            continue
        path = folder / "images" / f"scene_{v['scene']:02d}.png"
        if not path.exists():
            v.setdefault("issues", []).append("missing image")
            continue
        with Image.open(path) as img:
            h = images.average_hash(img)
        if any((h ^ old).bit_count() <= threshold for old in seen):
            v.setdefault("issues", []).append("near-duplicate across final scenes")
        seen.append(h)
    return vis


def enforce_runtime(audio: list[dict], cfg: dict, folder: Path) -> list[dict]:
    """Retimes individual scene WAVs and word captions together before composing the video.

    No speech is cut. If speeding up would make the voice unnatural, leave
    the original audio and let the duration QA reject the video.
    """
    total = sum(float(a.get("duration", 0)) for a in audio)
    max_sec = float(cfg.get("quality", {}).get("max_seconds", 55))
    target = max_sec - 0.6  # tolerance for codec / container time bases
    if total <= target or not audio:
        return audio
    factor = total / target
    max_factor = float(cfg.get("quality", {}).get("max_speech_speedup", 1.16))
    if factor > max_factor:
        log(f"  ! narration {total:.1f}s would need {factor:.2f}x speed; keeping natural voice; QA will block >{max_sec}s")
        return audio
    log(f"  narration {total:.1f}s > {max_sec:g}s; gentle tempo correction {factor:.3f}x")
    repaired = []
    for i, original in enumerate(audio, 1):
        a = dict(original)
        target_path = folder / "audio" / f"tempo_{i:02d}.wav"
        render.run(["ffmpeg", "-y", "-v", "error", "-i", str(a["path"]),
                    "-af", f"atempo={factor:.8f}", "-ar", "48000", "-ac", "2", str(target_path)])
        a["path"] = target_path
        a["duration"] = tts.probe_duration(target_path)
        a["words"] = [{**w, "start": float(w["start"]) / factor,
                       "end": float(w["end"]) / factor} for w in a.get("words", [])]
        repaired.append(a)
    return repaired


# ---------------------------------------------------------------- one video
def story_year(plan: dict) -> int | None:
    """The year the story is set in (the most common year named in the narration), if any."""
    from collections import Counter
    from .effects import YEAR_RE
    years = [int(y) for sc in plan.get("scenes", [])
             for y in YEAR_RE.findall(str(sc.get("narration", "")).translate(str.maketrans("०१२३४५६७८९", "0123456789")))]
    return Counter(years).most_common(1)[0][0] if years else None


def new_folder(topic) -> Path:
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", topic["topic"]).strip("_")[:40].strip("_") or "video"
    folder = OUTPUT / f"{stamp}_{slug}"
    for sub in ("images", "audio", "stock"):
        (folder / sub).mkdir(parents=True, exist_ok=True)
    (folder / "topic.json").write_text(json.dumps(topic, ensure_ascii=False), encoding="utf-8")
    return folder


def generate_visuals(cfg, folder: Path, plan: dict, scenes_p: list[dict], *, force_images: bool = False) -> list[dict]:
    """Shared, resumable image creation for scheduled and staged workflows."""
    char_ref = None
    ref_out = folder / "images" / "character_ref.png"
    from . import era_look, famous_faces
    face_refs: dict = {}  # v5.2: famous people get their known face as a reference picture
    if famous_faces.enabled(cfg):
        famous_faces.apply(plan, log)
        named = {p.get("famous") for sc in scenes_p for p in era_look.people_in(plan, sc)}
        if plan.get("main_famous") and any(sc.get("has_main_character") for sc in scenes_p):
            named.add(plan["main_famous"])
        for key in sorted(k for k in named if k):
            face_refs[key] = famous_faces.portrait(cfg, key, log, mock=_is_mock(cfg))
        if face_refs.get(plan.get("main_famous")):
            char_ref = face_refs[plan["main_famous"]]
    if char_ref is None and plan.get("character_sheet") and cfg["images"].get("use_character_reference", True) and any(
            sc.get("has_main_character") for sc in scenes_p):
        if not ref_out.exists():
            try:
                images.generate(cfg, "Portrait, chest-up, facing camera, evenly lit, plain dark background: "
                                f"{plan['character_sheet']}. Style: {cfg['channel'].get('visual_style', '')}. "
                                "No text.", ref_out, log=log)
            except Exception as e:
                log(f"  ! character reference skipped: {str(e)[:120]}")
        char_ref = ref_out if ref_out.exists() else None
    seen, lock = [], threading.Lock()
    from PIL import Image as _Im
    for r in {char_ref, *face_refs.values()} - {None}:
        seen.append(images.average_hash(_Im.open(r)))  # scenes must not copy the portrait

    arch_used: set = set()

    def one(ia):
        i, s = ia
        out = folder / "images" / f"scene_{i:02d}.png"
        if not force_images and s.get("visual") == "stock" and cfg["images"].get("stock_footage", True):
            return {"scene": i, "kind": "stock_pending"}
        # v4.0: one real, licensed photo of the place/object (Wikimedia Commons); AI image if none is free to use
        side = out.with_suffix(".archival.json")
        if side.exists() and out.exists():
            return {"scene": i, "kind": "image", "provider": "wikimedia", "issues": [],
                    "archival": json.loads(side.read_text(encoding="utf-8"))}
        if s.get("visual") == "archival" and cfg.get("archival", {}).get("enabled", True) and not _is_mock(cfg):
            from . import archival
            w, h = int(cfg["images"].get("width", 896)), int(cfg["images"].get("height", 1600))
            item = archival.find_image(s.get("archival_query", ""), out, w, h, arch_used, log,
                                       story_year=story_year(plan))
            if item:
                info = {k: item[k] for k in ("title", "author", "license", "page", "credit")}
                side.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
                log(f"  scene {i}: real photo '{item['title'][:60]}' ({item['license']})")
                return {"scene": i, "kind": "image", "provider": "wikimedia", "issues": [], "archival": info}
        prompt = _style_prompt(cfg, plan, s)
        refs = [char_ref] if s.get("has_main_character") and char_ref is not None else []
        for p in era_look.people_in(plan, s):
            r = face_refs.get(p.get("famous"))
            if r and r not in refs:
                refs.append(r)
        if len(refs) == 1:
            prompt = ("Same person as in the reference image, but a completely new scene, pose, action, camera "
                      "angle and background (do not copy the reference composition). " + prompt)
        elif refs:
            prompt = ("The people have the same faces as in the reference portraits, but a completely new scene, "
                      "pose, action, camera angle and background (do not copy the portraits). " + prompt)
        if out.exists():
            # A cached render is NOT proof it passed visual screening.
            issues = images.image_issues(out, [], int(cfg["images"].get("duplicate_threshold", 8)))
            if not issues:
                issues = images.vision_issues(cfg, out, prompt, s.get("narration", ""))
            return {"scene": i, "kind": "image", "prompt": prompt, "provider": "cached", "issues": issues}
        ref = refs if len(refs) > 1 else (refs[0] if refs else None)
        with lock:
            hashes = list(seen)
        meta = images.generate(cfg, prompt, out, ref=ref, seen_hashes=hashes, log=log,
                               seed=scene_seed(plan, s),
                               narration=s.get("narration", ""))
        with lock:
            seen.extend(h for h in hashes if h not in seen)
        log(f"  scene {i}: image via {meta['provider']}")
        return {"scene": i, "kind": "image", "prompt": prompt, **meta}

    with ThreadPoolExecutor(_workers(cfg, "image_workers", 3)) as ex:
        return list(ex.map(one, enumerate(scenes_p, 1)))



def make_one(cfg, folder: Path | None = None) -> dict:
    """Makes one video. With an existing folder it resumes: every finished step
    (plan, narration, images) is reused, so a crash or lost connection costs nothing."""
    t_start = dt.datetime.now()
    if folder is None:
        topic = planner.pick_topic(cfg, log)
        folder = new_folder(topic)
    else:
        topic = json.loads((folder / "topic.json").read_text(encoding="utf-8"))
        log(f"• Resuming {folder.name}")
    vid = folder.name
    stamp = vid[:15]
    planner.record({"id": vid, "date": stamp, "topic": topic["topic"], "format": topic["format"], "status": "planning"})
    try:
        plan_file = folder / "plan.json"
        if plan_file.exists():
            plan = json.loads(plan_file.read_text(encoding="utf-8"))
            log("• Plan loaded from previous run")
        else:
            plan = planner.build_plan(cfg, topic, log)
            plan_file.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        mock = cfg["llm"].get("order", [""])[0] == "mock"
        scenes_p = plan["scenes"]

        # Narration and images run at the same time, both in parallel internally.
        log(f"• Narration + visuals in parallel ({len(scenes_p)} scenes)")
        def narrate():
            return tts.narrate_all(cfg, scenes_p, folder, mock=mock, workers=_workers(cfg, "tts_workers", 4), log=log)

        def visuals():
            return generate_visuals(cfg, folder, plan, scenes_p)

        with ThreadPoolExecutor(2) as ex:
            f_audio, f_vis = ex.submit(narrate), ex.submit(visuals)
            audio, vis = f_audio.result(), f_vis.result()
        log(f"  removed {sum(a.get('trimmed', 0) for a in audio):.1f}s of dead air between scenes")
        audio = enforce_runtime(audio, cfg, folder)
        # A zero-credit local duplicate audit works even when image calls finish in parallel.
        vis = audit_scene_duplicates(vis, folder, cfg)

        scenes, scene_meta, credits, used_stock = [], [], [], set()
        split = 0.0  # v3.2 film editor keeps one continuous camera move per shot
        for s, a, v in zip(scenes_p, audio, vis):
            i = v["scene"]
            if v["kind"] == "stock_pending":
                clip = stock.find_clip(s.get("stock_query", ""), folder / "stock", a["duration"], used_stock)
                if clip:
                    scenes.append({"kind": "video", "src": clip["path"], "audio": a, "card": s.get("info_card", ""),
                                   "delivery": s.get("delivery", ""), "narration": s.get("narration", "")})
                    scene_meta.append({"scene": i, "kind": "stock", "issues": [], "seconds": a["duration"]})
                    credits.append(clip)
                    log(f"  scene {i}: Pexels clip by {clip['creator']}")
                    continue
                out = folder / "images" / f"scene_{i:02d}.png"
                v = {"scene": i, "kind": "image", "prompt": _style_prompt(cfg, plan, s),
                     **images.generate(cfg, _style_prompt(cfg, plan, s), out, log=log)}
            scenes.append({"kind": "image", "src": folder / "images" / f"scene_{i:02d}.png",
                           "motion": s.get("motion", "zoom_in"), "audio": a,
                           "fx": [f for f in (s.get("fx") or []) if isinstance(f, str)], "card": s.get("info_card", ""),
                           "delivery": s.get("delivery", ""), "narration": s.get("narration", "")})
            on_screen = a["duration"] / (2 if split and a["duration"] > split else 1)
            scene_meta.append({**v, "seconds": round(on_screen, 2)})

        mc = cfg.get("motion", {})
        n_i2v = int(mc.get("i2v_max_scenes", 0))
        if n_i2v > 0:
            # real AI video for the most important shots: the opening, then scenes with moving elements
            order = sorted(range(len(scenes)), key=lambda k: (k != 0, not scenes[k].get("fx")))
            for k in order[:n_i2v]:
                sc = scenes[k]
                if sc["kind"] != "image":
                    continue
                log(f"  scene {k + 1}: trying ComfyUI image-to-video")
                vid_out = motion.comfy_image_to_video(cfg, sc["src"], scenes_p[k].get("image_prompt", ""),
                                                      folder / "stock" / f"i2v_{k + 1:02d}.mp4", log)
                if vid_out:
                    sc.update({"kind": "video", "src": vid_out})
                    scene_meta[k]["kind"] = "ai_video"
        return _finish(cfg, folder, plan, topic, scenes, scene_meta, credits, audio, t_start)
    except Exception as e:
        planner.record({"id": vid, "date": stamp, "topic": topic["topic"], "format": topic["format"],
                        "status": "error", "error": str(e)[:500]})
        (folder / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise



def prepare_one(cfg, folder: Path | None = None) -> dict:
    """Stage 1: prepare ONE history topic, researched script and visual assets.

    Does NOT synthesize narration, render MP4, or upload anything. Resumes a
    partially created topic when explicitly given its folder. A failed attempt
    remains recoverable without selecting a replacement topic.
    """
    started = dt.datetime.now()
    if not (folder is not None and (folder / "prepared_visuals.json").is_file()):
        images.preflight(cfg, log)  # v4.4.2: no pictures today -> stop before any AI call is spent
    topic = planner.pick_topic(cfg, log) if folder is None else json.loads((folder / "topic.json").read_text(encoding="utf-8"))
    if folder is None:
        folder = new_folder(topic)
    vid = folder.name
    planner.record({"id": vid, "date": vid[:15], "topic": topic["topic"],
                    "format": topic["format"], "status": "preparing"})
    try:
        plan_path = folder / "plan.json"
        if plan_path.is_file():
            plan = json.loads(plan_path.read_text(encoding="utf-8"))
        else:
            plan = planner.build_plan(cfg, topic, log)
            plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        scenes_p = plan["scenes"]
        log(f"• Preparing {len(scenes_p)} history images for optional living-motion review")
        vis = generate_visuals(cfg, folder, plan, scenes_p, force_images=True)
        vis = audit_scene_duplicates(vis, folder, cfg)
        for i in range(1, len(scenes_p) + 1):
            if not (folder / "images" / f"scene_{i:02d}.png").is_file():
                raise RuntimeError(f"Scene {i} has no source image. Preparation not complete.")
        (folder / "prepared_visuals.json").write_text(json.dumps(vis, ensure_ascii=False, indent=2), encoding="utf-8")
        # v3.6: documentary graphics are planned from existing fact-checked
        # information only; no extra model calls, image credits or script edits.
        from . import visual_director
        visual_director.get_or_create(folder, plan, maximum=int(cfg.get("visual_director", {}).get("max_aids", 3)))
        scenes = [{"kind": "image", "src": folder / "images" / f"scene_{i:02d}.png"}
                  for i in range(1, len(scenes_p)+1)]
        create_review_storyboard(folder, scenes, vis)
        meta = build_meta(cfg, plan, [], None)
        meta.update({"id": vid, "status": "awaiting_motion_review", "scenes": vis,
                     "qa": {"passed": False, "checks": [{"check": "video rendering", "ok": False,
                             "blocking": True, "detail": "Awaiting optional masks or Skip & Render"}]},
                     "prepared_seconds": round((dt.datetime.now() - started).total_seconds()),
                     "prepared": True})
        save_meta(folder, meta)
        planner.record({"id": vid, "date": vid[:15], "topic": topic["topic"],
                        "format": topic["format"], "title": plan.get("title"),
                        "status": "awaiting_motion_review"})
        log(f"• Ready for optional mask painting; no narration or video generated yet ({vid})")
        return meta
    except Exception:
        (folder / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        planner.record({"id": vid, "date": vid[:15], "topic": topic["topic"],
                        "format": topic["format"], "status": "preparation_error"})
        raise


def prepare_interactive(cfg):
    """Exactly one topic per click, including when preparation fails."""
    with RunLock():
        return [prepare_one(cfg)]


# ---------------------------------------------------------------- v3.8 one-click Auto
def _auto_masks(cfg, folder: Path, plan: dict, *, use_ai: bool) -> dict:
    """AI marks the parts of each picture that should move; the local detector fills the rest."""
    from . import auto_motion, scene_intel
    images = [folder / "images" / f"scene_{i:02d}.png" for i in range(1, len(plan["scenes"]) + 1)]
    intel = scene_intel.analyze_story(cfg, folder, plan, use_ai=use_ai, log=log)
    ac, mc = cfg.get("auto", {}), cfg.get("motion", {})
    budget = int(mc.get("auto_max_scenes", 5))
    saved = 0
    if ac.get("ai_motion_masks", True):
        saved = scene_intel.apply_motion_masks(images, intel, max_scenes=budget, log=log)
    local = 0
    if saved < budget and ac.get("local_motion_masks", True):
        try:
            rep = auto_motion.analyze_story(images, install=True, save=True, maximum_scenes=budget - saved, log=log)
            local = int(rep.get("saved", 0))
        except Exception as exc:
            log(f"  ! local motion detector skipped: {str(exc)[:160]}")
    return {"ai_vision_scenes": sum(x.get("source") == "gemini-vision" for x in intel),
            "ai_motion_scenes": saved, "local_motion_scenes": local}


def _duration_failed(result: dict) -> bool:
    return any(c.get("check") == "duration" and not c.get("ok") for c in result.get("qa", {}).get("checks", []))


def auto_make(cfg, progress=None, folder: Path | None = None) -> dict:
    """ONE click: topic -> research -> script -> fact check -> images -> AI scene marking and
    living-motion masks -> narration -> shots, explainer graphics, captions, sound -> QA ->
    automatic length repair -> upload package. Nothing waits for a person; approval to publish
    still happens in Review & upload (YouTube requires a human to own what goes live)."""
    step = progress or (lambda pct, msg: log(f"[{pct:3d}%] {msg}"))
    started = dt.datetime.now()
    mock = cfg["llm"].get("order", [""])[0] == "mock"
    with RunLock():
        step(3, "Choosing a topic, researching, writing and fact-checking the script")
        meta = prepare_one(cfg, folder=folder)
        vid = meta["id"]
        folder = OUTPUT / vid
        plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
        step(45, "AI is marking subjects, faces and the parts of each picture that should move")
        marks = _auto_masks(cfg, folder, plan, use_ai=not mock)
        strict = {**cfg, "motion": {**cfg.get("motion", {}), "auto_strict": True}}
        step(58, "Narrating, cutting shots, adding explanations, captions and sound")
        from . import doctor
        try:
            result = finalize_prepared(strict, vid)
        except RuntimeError as exc:
            # v4.4 doctor: an FFmpeg error from an effect layer gets ONE no-AI re-render without effect layers
            result = doctor.render_failed(strict, vid, exc, log)
            if result is None:
                raise
        state = {"repaired": False}

        def fix_length(c, v, res):
            dur = float(res["qa"].get("duration", 0))
            max_s = float(c["quality"].get("max_seconds", 50))
            if dur <= max_s or not c.get("auto", {}).get("auto_fix_length", True):
                return None
            cur = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
            words = planner.word_count(cur)
            target = int(words * (max_s - 3.5) / dur)
            step(80, f"Video is {dur:.0f}s; tightening the script to ~{target} words and re-voicing")
            new_plan = planner.tighten(c, cur, target, log)
            if new_plan is cur:
                return None
            if c["quality"].get("fact_check", True) and not mock:
                new_plan["_fact_check"] = planner.fact_check(c, new_plan, log)
            (folder / "plan.json").write_text(json.dumps(new_plan, ensure_ascii=False, indent=2), encoding="utf-8")
            save_meta(folder, {**res, "status": "awaiting_motion_review"})
            state["repaired"] = True
            return finalize_prepared(strict, vid)

        step(84, "Checking the video and repairing anything that failed")
        result = doctor.treat(strict, vid, result, plan_fixer=fix_length, log=log)
        plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
        repaired = state["repaired"]
        step(95, "Packaging title, description, tags and thumbnail for upload")
        try:
            export_upload_package(cfg, folder, plan, result)
        except Exception as exc:
            log(f"  ! upload package incomplete: {str(exc)[:160]}")
        result["auto"] = {**marks, "length_repaired": repaired,
                          "total_seconds": round((dt.datetime.now() - started).total_seconds())}
        save_meta(folder, result)
        step(100, "Ready for review" if result.get("qa", {}).get("passed") else "Finished with QA issues")
        return result


def export_upload_package(cfg, folder: Path, plan: dict, meta: dict) -> Path:
    """upload/ folder: copy-paste ready metadata plus a branded thumbnail frame."""
    up = folder / "upload"
    up.mkdir(exist_ok=True)
    (up / "title.txt").write_text(meta.get("title", ""), encoding="utf-8")
    (up / "description.txt").write_text(meta.get("description", ""), encoding="utf-8")
    (up / "tags.txt").write_text(", ".join(meta.get("tags", [])), encoding="utf-8")
    (up / "pinned_comment.txt").write_text(plan.get("pinned_comment", ""), encoding="utf-8")
    # v3.9: readiness score, checklist and title options for the review step
    report = youtube_ready.readiness(plan, meta, cfg)
    youtube_ready.write_report(folder, report)
    meta["readiness"] = {k: report[k] for k in ("score", "checks", "notes")}
    meta["title_options"] = report["title_options"]
    first = folder / "images" / "scene_01.png"
    hook = plan.get("hook_overlay") or plan.get("title", "")
    if first.is_file() and hook:
        rc = cfg["render"]
        W, H = int(rc["width"]), int(rc["height"])
        from . import smart_graphics
        ass = up / "thumb.ass"
        render.write_ass([], hook, ass, {**rc, "hook_seconds": 3.0}, 3.0, scene_images=[first])
        render.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-t", "2", "-i", first.resolve(), "-vf",
                    f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                    f"eq=contrast=1.08:saturation=1.12,ass={ass.name}", "-ss", "1.2", "-frames:v", "1",
                    "-q:v", "2", "thumbnail.jpg"], cwd=up)
        ass.unlink(missing_ok=True)
    return up


def incomplete_preparations() -> list[str]:
    """Recoverable attempts that have a topic but no completed image-review stage."""
    items = []
    for d in sorted(OUTPUT.iterdir(), reverse=True) if OUTPUT.is_dir() else []:
        if d.is_dir() and (d / "topic.json").is_file() and not (d / "prepared_visuals.json").exists() \
                and not (d / "final_video.mp4").exists():
            items.append(d.name)
    return items[:12]


def resume_preparation(cfg, vid: str) -> dict:
    if not re.fullmatch(r"[a-zA-Z0-9_\-]+", vid):
        raise ValueError("Invalid video ID")
    with RunLock():
        folder = OUTPUT / vid
        if not (folder / "topic.json").is_file() or (folder / "prepared_visuals.json").is_file():
            raise RuntimeError("This topic is not waiting for preparation retry")
        return prepare_one(cfg, folder=folder)


def finalize_prepared(cfg, vid: str, *, skip_motion: bool = False) -> dict:
    """Stage 2: render the SAME topic after optional masking; no new image calls.

    Failed finalization retains the plan/images for retry instead of selecting a
    new topic. Skip-motion disables only the manually painted masks on request.
    """
    if not re.fullmatch(r"[a-zA-Z0-9_\-]+", vid):
        raise ValueError("Invalid video ID")
    with RunLock():
        folder = OUTPUT / vid
        meta_path = folder / "meta.json"
        if not meta_path.is_file():
            raise RuntimeError("This video has not completed the preparation stage")
        previous = json.loads(meta_path.read_text(encoding="utf-8"))
        if previous.get("status") != "awaiting_motion_review":
            raise RuntimeError("This topic was already rendered or is not pending. Use review for existing videos.")
        plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
        topic = json.loads((folder / "topic.json").read_text(encoding="utf-8"))
        visual_path = folder / "prepared_visuals.json"
        if not visual_path.is_file():
            raise RuntimeError("Missing prepared image manifest. Resume preparation before rendering.")
        vis = json.loads(visual_path.read_text(encoding="utf-8"))
        if len(vis) != len(plan["scenes"]):
            raise RuntimeError("Prepared scenes differ from script; refusing incorrect audio sync")
        for i in range(1, len(vis)+1):
            if not (folder / "images" / f"scene_{i:02d}.png").is_file():
                raise RuntimeError(f"Missing prepared scene image {i}")
        mock = cfg["llm"].get("order", [""])[0] == "mock"
        started = dt.datetime.now()
        log("• Finalizing prepared history story with original narration and sound")
        audio = tts.narrate_all(cfg, plan["scenes"], folder, mock=mock,
                                workers=_workers(cfg, "tts_workers", 4), log=log)
        audio = enforce_runtime(audio, cfg, folder)
        vis = audit_scene_duplicates(vis, folder, cfg)
        shots, scene_meta = [], []
        for i, (sc, voice, finding) in enumerate(zip(plan["scenes"], audio, vis), 1):
            src = folder / "images" / f"scene_{i:02d}.png"
            shots.append({"kind": "image", "src": src, "motion": sc.get("motion", "zoom_in"),
                          "audio": voice, "fx": [x for x in (sc.get("fx") or []) if isinstance(x, str)],
                          "card": sc.get("info_card", ""), "delivery": sc.get("delivery", ""),
                          "narration": sc.get("narration", "")})
            scene_meta.append({**finding, "seconds": round(voice["duration"], 3)})
        render_cfg = cfg
        if skip_motion:
            # No mask files are deleted: skip is only for this render.
            render_cfg = {**cfg, "motion": {**cfg.get("motion", {}), "ignore_saved_masks": True}}
        try:
            result = _finish(render_cfg, folder, plan, topic, shots, scene_meta, [], audio, started)
            result["used_manual_motion"] = not skip_motion and any(
                __import__("studio.living", fromlist=["has_masks"]).has_masks(
                    folder / "images" / f"scene_{i:02d}.png") for i in range(1, len(vis)+1))
            save_meta(folder, result)
            return result
        except Exception:
            # No usable final output is exposed after a failed render.
            (folder / "final_video.mp4").unlink(missing_ok=True)
            meta_path.write_bytes(json.dumps(previous, ensure_ascii=False, indent=2).encode("utf-8"))
            raise

def create_review_storyboard(folder: Path, scenes: list[dict], issues: list[dict]) -> Path | None:
    """Quick human review grid built from existing source images; no AI calls required."""
    from PIL import Image, ImageDraw, ImageOps
    imgs = [(i + 1, Path(sc["src"])) for i, sc in enumerate(scenes)
            if sc.get("kind") == "image" and Path(sc["src"]).is_file()]
    if not imgs:
        return None
    cell_w, cell_h, margin = 180, 340, 14
    cols = min(6, len(imgs))
    rows = (len(imgs) + cols - 1) // cols
    page = Image.new("RGB", (cols * (cell_w + margin) + margin,
                             rows * (cell_h + margin) + margin), (22, 22, 26))
    draw = ImageDraw.Draw(page)
    by_id = {int(m["scene"]): m for m in issues if "scene" in m}
    for j, (scene_id, path) in enumerate(imgs):
        x, y = margin + (j % cols) * (cell_w + margin), margin + (j // cols) * (cell_h + margin)
        with Image.open(path) as im:
            tile = ImageOps.fit(im.convert("RGB"), (cell_w, cell_h - 36), method=Image.Resampling.LANCZOS)
            page.paste(tile, (x, y + 26))
        warnings = by_id.get(scene_id, {}).get("issues", [])
        color = (255, 120, 110) if any(not w.startswith("vision-unverified:") for w in warnings) else (230, 230, 230)
        draw.text((x + 4, y + 5), f"Scene {scene_id}" + (" - REVIEW" if warnings else ""), fill=color)
    out = folder / "review_storyboard.jpg"
    page.save(out, quality=89)
    return out


def _finish(cfg, folder, plan, topic, scenes, scene_meta, credits, audio, t_start,
            own_voice: Path | None = None, reuse_sound_bed: bool = False):
    vid, stamp = folder.name, folder.name[:15]
    scenes_p = plan["scenes"]
    log("• Sound design")
    rc, ac = cfg["render"], cfg.get("audio", {})
    raw_voice = folder / "narration_raw.wav"
    if own_voice:
        shutil.copy(own_voice, raw_voice) if own_voice.suffix.lower() == ".wav" else render.run(
            ["ffmpeg", "-y", "-v", "error", "-i", own_voice, "-ar", "48000", "-ac", "2", raw_voice])
    else:
        render.concat_audio([a["path"] for a in audio], raw_voice, folder)
    narration = folder / "narration.wav"
    audio_mod.master_voice(raw_voice, narration, ac) if ac.get("master_voice", True) else shutil.copy(raw_voice, narration)
    T = float(rc.get("transition_seconds", 0.3))
    music_cache = folder / "selected_music.txt"
    if music_cache.is_file():
        chosen = Path(music_cache.read_text(encoding="utf-8").strip())
        music = chosen if chosen.is_file() else None
    else:
        music = audio_mod.pick_music(rc, plan.get("music_mood", ""))
        if music:
            music_cache.write_text(str(music.resolve()), encoding="utf-8")

    hook = plan.get("hook_overlay") or plan.get("title", "")
    # Editorial graphics must never make unsupported figures appear proven.
    # The core narration still renders, but the optional fact/date cards are
    # suppressed when the research/fact-check stage was unavailable or disputed.
    fc = plan.get("_fact_check") or {}
    verified_cards = bool(fc.get("verdicts")) and not fc.get("skipped") and not planner.fact_problems(fc)
    if not verified_cards:
        for scene in scenes:
            scene["card"] = ""
        log("  ! Optional fact cards hidden (claims have not passed a usable verification report).")
    mc = {**cfg.get("motion", {}), "_shots": cfg.get("shots", {"enabled": True})}
    # v3.8: where is the subject in each picture, what can move, where text may go
    from . import explainer, scene_intel
    use_ai = cfg.get("intel", {}).get("ai_vision", True) and cfg["llm"].get("order", [""])[0] != "mock"
    for k, sc in enumerate(scenes):
        if sc.get("kind") == "image" and Path(sc["src"]).is_file():
            sc["intel"] = scene_intel.analyze(cfg, Path(sc["src"]), scenes_p[k] if k < len(scenes_p) else {},
                                              use_ai=use_ai)
    beat_plan = None
    if cfg.get("explainer", {}).get("enabled", True):
        try:
            beat_plan = explainer.plan_beats(cfg, plan, folder, card_ok=verified_cards, use_ai=use_ai, log=log)
        except Exception as exc:  # graphics must never stop a video
            log(f"  ! explainer skipped: {str(exc)[:160]}")
    from . import visual_director
    aid_plan = visual_director.get_or_create(folder, plan, maximum=int(cfg.get("visual_director", {}).get("max_aids", 3)))
    if not cfg.get("visual_director", {}).get("enabled", True):
        aid_plan = {**aid_plan, "enabled": False}
    # v4.1: a topic-fitting edit style, motivated transitions with their own sounds, and
    # animated effects (maps, clocks, timelines, weather) placed on the spoken word.
    template, styles, fades, fx = _edit_and_effects(cfg, folder, plan, topic, scenes, rc, beat_plan,
                                                    aid_plan, hook)
    if fx.get("graphic_scenes"):
        beat_plan = effects_mod.trim_beats(beat_plan, fx["graphic_scenes"])
        for k in fx["graphic_scenes"]:
            if 0 < k <= len(scenes):
                scenes[k - 1]["card"] = ""  # the map/clock card replaces the small fact tag there
    if template:
        rc = {**rc, "caption_highlight": template.get("highlight", rc.get("caption_highlight", "&H0000E5FF"))}
    try:  # v5.0: the question header and the stacking fact bar
        from . import top_bar
        tb = top_bar.build(plan, scenes, rc, cfg, hook_end=3.0 if hook else 0.0,
                           synth=audio_mod.history_kit(cfg),
                           sfx_db=float((template or {}).get("sfx_db", -16)) + 16)
        if tb["events"]:
            fx["ass"] = list(fx.get("ass") or []) + tb["events"]
            fx["cues"] = list(fx.get("cues") or []) + tb["cues"]
            rc = {**rc, "tag_lane": tb["tag_lane"]}
            log(f"  top bar: {'question' if tb['question'] else 'no question'}, {len(tb['chips'])} fact chips")
    except Exception as exc:  # the top bar must never stop a video
        log(f"  ! top bar skipped: {str(exc)[:140]}")
    if reuse_sound_bed:
        # Local editing must not request Freesound or regenerate already approved SFX.
        fx_file = folder / "fx_bed.wav"
        fx_bed = fx_file if fx_file.is_file() else None
        sound_credits = []  # Original description is retained by the safe editor.
    else:
        own_kit = bool(template) and styles is not None
        cues, sound_credits, total = audio_mod.plan_cues(audio, scenes_p, T, {**ac, "whooshes": False} if own_kit
                                                         else ac, log)
        if own_kit:
            cues += transitions.sfx_cues(styles, fades, [float(a["duration"]) for a in audio],
                                         audio_mod.history_kit(cfg), template)
        cues += fx.get("cues", [])
        fx_bed = audio_mod.build_fx_bed(folder / "fx_bed.wav", total, cues)
    log(f"• Rendering ({'living 2.5D motion + effects' if mc.get('engine', 'living') == 'living' else 'Ken Burns'})")
    video = render.assemble(folder, scenes, hook, rc, music, narration, fx_bed,
                            workers=_workers(cfg, "render_workers", 3), mc=mc,
                            cinematic=cfg.get("cinematic", {"enabled": True}),
                            visual_plan=aid_plan, beat_plan=beat_plan, template=template,
                            effects=fx, plan_scenes=scenes_p)
    for sm, sc in zip(scene_meta, scenes):
        if sc.get("shots"):
            sm["shots"] = [{"label": x["label"], "seconds": round(x["dur"], 2), "motion": x.get("motion", "")}
                           for x in sc["shots"]]
            sm["seconds"] = round(max(x["dur"] for x in sc["shots"]), 2)
        if sc.get("fx_used"):
            sm["fx"] = sc["fx_used"]

    create_review_storyboard(folder, scenes, scene_meta)
    log("• Quality checks")
    qa = quality.check_video(video, plan, cfg, scene_meta, edit={"fx": fx, "styles": styles})
    meta = build_meta(cfg, plan, credits, music, sound_credits,
                      photo_credits=photo_credits(folder))
    from . import continuity
    edit_plan = continuity.load(folder, len(scenes))
    if edit_plan is not None:
        meta["cinematic"] = {"cut_count": sum(b["style"] == "cut" for b in edit_plan["boundaries"]),
                             "dissolve_count": sum(b["style"] == "dissolve" for b in edit_plan["boundaries"]),
                             "continuous_camera": True}
    meta["explainer"] = {"overlays": sum(len(v) for v in (beat_plan or {}).get("beats", {}).values()),
                         "source": (beat_plan or {}).get("source", [])}
    if template:
        meta["edit_template"] = {"name": template["name"], "label": template.get("label", ""),
                                 "transitions": {st: (styles or []).count(st) for st in sorted(set(styles or []))}}
    meta["effects"] = {"count": len(fx.get("shown", [])), "items": fx.get("shown", []),
                       "minimum_met": bool(fx.get("min_ok")),
                       "assets": [x["type"] for x in fx.get("shown", []) if x.get("group") == "asset"],
                       "edit_moves": [{"type": m["type"], "at": m["start"]} for m in fx.get("moves") or []]}
    meta["edit_report"] = qa.get("edit", {})
    meta["visual_director"] = {"enabled": bool(aid_plan.get("enabled") and aid_plan.get("verified")),
                                "selected": sum(bool(a.get("enabled")) for a in aid_plan.get("aids", [])),
                                "zero_extra_api_calls": True}
    meta.update({"id": vid, "status": "ready_for_review" if qa["passed"] else "failed_qa",
                 "qa": qa, "scenes": scene_meta, "video": str(video),
                 "pinned_comment": plan.get("pinned_comment", ""),
                 "build_seconds": round((dt.datetime.now() - t_start).total_seconds())})
    ready = youtube_ready.readiness(plan, meta, cfg)  # v3.9: shown in Review & upload
    meta["readiness"] = {k: ready[k] for k in ("score", "checks", "notes")}
    meta["title_options"] = ready["title_options"]
    save_meta(folder, meta)
    for c in qa["checks"]:
        log(f"  {'OK ' if c['ok'] else ('FAIL' if c['blocking'] else 'warn')} {c['check']}: {c['detail']}")
    for p in (folder / "picture.mp4", raw_voice, folder / "audio_list.txt"):
        p.unlink(missing_ok=True)
    shutil.rmtree(folder / "scene_clips", ignore_errors=True)
    planner.record({"id": vid, "date": stamp, "topic": topic["topic"], "format": topic["format"],
                    "title": plan.get("title"), "status": meta["status"],
                    # v3.9: what the next video must not repeat
                    "hook": plan.get("hook") or (scenes_p[0].get("narration", "") if scenes_p else ""),
                    "first_shot": scenes_p[0].get("shot", "") if scenes_p else "",
                    "music_mood": plan.get("music_mood", ""), "angle": plan.get("angle", "")})
    log(f"  built in {meta['build_seconds']}s")
    return meta


def _edit_and_effects(cfg, folder, plan, topic, scenes, rc, beat_plan, aid_plan, hook):
    """v4.1: returns (template, transition styles, transition lengths, effects). Never raises."""
    template, styles, fades = None, None, None
    fx = {"ass": [], "overlays": [], "cues": [], "shown": [], "graphic_scenes": [], "min_ok": False}
    ec = cfg.get("edit", {})
    if ec.get("templates", True):
        try:
            template = edit_templates.get_or_create(folder, plan, topic=topic, output_dir=OUTPUT,
                                                    forced=str(ec.get("force_template") or ""))
            log(f"  edit style: {template.get('label', template['name'])}")
            if str(cfg.get("shots", {}).get("pace", "calm")).lower() == "calm":
                template = {**template, "calm": True}  # v5.2: no fast slides between pictures
        except Exception as exc:
            log(f"  ! edit style skipped: {str(exc)[:160]}")
            template = None
    fps = int(rc.get("fps", 30))
    if cfg.get("cinematic", {"enabled": True}).get("enabled", True):
        try:
            from . import continuity
            edit_plan = continuity.get_or_create(folder, scenes, template=template, plan_scenes=plan["scenes"])
            fades = continuity.fade_lengths(edit_plan, scenes, fps)
            styles = [b["style"] for b in edit_plan["boundaries"]]
            styles = [st if (st == "cut" or f >= 2 / fps) else "cut" for st, f in zip(styles, fades)]
            fades = [f if st != "cut" else round(1.0 / fps, 8) for st, f in zip(styles, fades)]
        except Exception as exc:
            log(f"  ! transition plan skipped: {str(exc)[:160]}")
            styles, fades = None, None
    if cfg.get("effects", {}).get("enabled", True):
        try:
            total = sum(float(s["audio"]["duration"]) for s in scenes)
            hook_end = min(float(rc.get("hook_seconds", 3.0)), total) if hook else 0.0
            avoid = {int(a["scene"]) for a in (aid_plan or {}).get("aids", []) if a.get("enabled")} \
                if (aid_plan or {}).get("enabled") and (aid_plan or {}).get("verified") else set()
            fx = effects_mod.build(folder, plan, scenes, template, rc, audio_mod.history_kit(cfg), cfg=cfg,
                                   beat_plan=beat_plan, hook_end=hook_end, avoid_scenes=avoid, log=log)
            if template and fx is not None:
                fx["grade"] = edit_templates.grade_filter(template)
            if fx is not None and cfg.get("effects", {}).get("era_grade", True):  # v5.0 H12 look per era
                from . import era_look
                eg = era_look.era_grade(plan)
                if eg:
                    fx["grade"] = ",".join(x for x in (eg, fx.get("grade", "")) if x)
                    log(f"  era look: {era_look.era_key(plan)}")
        except Exception as exc:
            log(f"  ! effects skipped: {str(exc)[:160]}")
    elif template:
        fx["grade"] = edit_templates.grade_filter(template)
    return template, styles, fades, fx


def photo_credits(folder: Path) -> list[dict]:
    """v4.0: credits of the real photos used in this video (written next to each image when it was fetched)."""
    out = []
    for side in sorted((Path(folder) / "images").glob("scene_*.archival.json")):
        try:
            out.append(json.loads(side.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return out


def build_meta(cfg, plan, credits, music, sound_credits=(), photo_credits=()) -> dict:
    lines = [plan.get("hook", "").strip(), "", plan.get("description", "").strip(), ""]
    srcs = plan.get("_research", {}).get("sources", [])[:5]
    if srcs:
        lines.append("Sources:")
        lines += [f"- {s.get('title') or s['url']}: {s['url']}" for s in srcs]
        lines.append("")
    if credits:
        lines.append("Stock footage: " + "; ".join(f"{c['creator']} (Pexels)" for c in credits))
    if music and "music_synth" not in str(music):
        lines.append(f"Music: {music.stem}")
    if sound_credits:
        lines.append("Sound effects: " + "; ".join(sound_credits[:6]))
    for pc in photo_credits:  # CC BY asks for title, author, licence and a link
        lines.append(f"Real photo: {pc.get('credit', '')} {pc.get('page', '')}".strip())
    if photo_credits:
        lines.append("Other visuals are AI-generated illustrations, not archival footage. Research and script are "
                     "reviewed by the channel.")
    else:
        lines.append("Visuals are AI-generated illustrations, not archival footage. Research and script are reviewed "
                     "by the channel.")
    tags = [h if h.startswith("#") else "#" + h for h in plan.get("hashtags", [])]
    tags = ["#shorts"] + [t.replace(" ", "") for t in tags if t.lower() != "#shorts"][:4]
    tags_line = " ".join(tags)
    lines += ["", tags_line]
    title = plan.get("title", "").strip()
    if len(title) > 70:
        title = title[:70].rsplit(" ", 1)[0]
    out_en = {}
    if str(plan.get("title_en") or "").strip():  # v4.0: English title for viewers searching in English
        out_en = {"title_en": str(plan["title_en"]).strip()[:100],
                  "description_en": str(plan.get("description_en") or "").strip()[:4900]}
    return {**out_en, "title": title, "description": "\n".join(lines),
            "tags": [t.lstrip("#") for t in plan.get("tags", [])],
            "language_code": LANG_CODES.get(cfg["channel"]["language"], "hi")}


def save_meta(folder, meta):
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def load_meta(vid) -> tuple:
    folder = OUTPUT / vid
    return folder, json.loads((folder / "meta.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- scheduling + upload
def next_publish_slot(cfg) -> str:
    sc = cfg["schedule"]
    tz = sc.get("timezone_offset", "+05:30")
    sign = 1 if tz[0] == "+" else -1
    hh, mm = map(int, tz[1:].split(":"))
    zone = dt.timezone(sign * dt.timedelta(hours=hh, minutes=mm))
    now = dt.datetime.now(zone)
    taken = set()
    for d in OUTPUT.iterdir() if OUTPUT.exists() else []:
        m = d / "meta.json"
        if m.exists():
            meta = json.loads(m.read_text(encoding="utf-8"))
            if meta.get("publish_at"):
                taken.add(meta["publish_at"])
    for day in range(0, 30):
        date = (now + dt.timedelta(days=day)).date()
        for t in sc.get("publish_times", ["09:30", "18:30"]):
            h, m = map(int, t.split(":"))
            slot = dt.datetime(date.year, date.month, date.day, h, m, tzinfo=zone)
            iso = slot.isoformat()
            if slot > now + dt.timedelta(minutes=45) and iso not in taken:
                return iso
    raise RuntimeError("No free publish slot")


def upload_video(cfg, vid, mode: str | None = None, progress=None) -> str:
    """v4.0: uploads with the dashboard's YouTube settings (schedule / public now / private), then adds the
    playlist and the question comment."""
    from . import youtube
    folder, meta = load_meta(vid)
    if meta.get("youtube_id"):
        raise RuntimeError(f"Already uploaded: https://youtu.be/{meta['youtube_id']}")
    yc = youtube.settings(cfg)
    mode = mode or yc.get("publish_mode", "schedule")
    slot = next_publish_slot(cfg) if mode == "schedule" else None
    yt_id = youtube.upload(folder / "final_video.mp4", meta, cfg, publish_at=slot, mode=mode, progress=progress)
    meta.update({"status": "uploaded", "youtube_id": yt_id, "publish_at": slot or "",
                 "publish_mode": mode, "uploaded_at": dt.datetime.now().isoformat(timespec="seconds")})
    save_meta(folder, meta)  # saved before the extras, so a failed comment never loses the video id
    extra = youtube.after_upload(yt_id, meta, cfg, log)
    meta.update({"youtube_playlist": extra.get("playlist_id"), "comment_id": extra.get("comment_id"),
                 "upload_pending": extra.get("pending", [])})
    save_meta(folder, meta)
    planner.record({**{k: meta.get(k) for k in ("id", "title")}, "status": "uploaded", "youtube_id": yt_id,
                    "topic": meta.get("title"), "date": vid[:15]})
    when = {"schedule": f"goes public {slot}", "public_now": "public now",
            "private": "private: publish it in YouTube Studio"}.get(mode, "")
    log(f"Uploaded https://youtu.be/{yt_id} ({when})")
    return yt_id


def post_pending_comment(cfg, vid) -> str:
    """For a scheduled video: post the question comment once it is public."""
    from . import youtube
    folder, meta = load_meta(vid)
    if not meta.get("youtube_id") or not meta.get("pinned_comment"):
        raise RuntimeError("Nothing to post: not uploaded yet or no question comment.")
    cid = youtube.post_comment(meta["youtube_id"], meta["pinned_comment"])
    meta["comment_id"] = cid
    meta["upload_pending"] = [p for p in meta.get("upload_pending", []) if p != "comment"]
    save_meta(folder, meta)
    return cid


def approve(cfg, vid, override_qa: bool = False, mode: str | None = None, progress=None):
    """Approve a reviewed video, and upload it when YouTube is connected.

    v4.0: a video that failed QA can still be approved when you confirm you checked the problems
    (override_qa=True). The override and the problems are kept in meta.json and upload/READINESS.md."""
    from . import youtube
    folder, meta = load_meta(vid)
    status = meta.get("status")
    passed = bool(meta.get("qa", {}).get("passed"))
    if status not in ("ready_for_review", "failed_qa"):
        raise RuntimeError(f"This video is '{status}', not waiting for review.")
    if not passed and not override_qa:
        raise RuntimeError("This video did not pass QA. Tick 'I checked the problems' to upload it anyway.")
    if not passed:
        meta["qa_override"] = {"at": dt.datetime.now().isoformat(timespec="seconds"),
                               "problems": [c.get("check", "") + ": " + str(c.get("detail", ""))[:120]
                                            for c in meta.get("qa", {}).get("checks", [])
                                            if not c.get("ok") and c.get("blocking")]}
    meta["status"] = "approved"
    save_meta(folder, meta)
    if youtube.settings(cfg).get("enabled"):
        return upload_video(cfg, vid, mode=mode, progress=progress)
    log("Approved. YouTube is not connected, so upload final_video.mp4 yourself (files in the upload folder).")


def queue():
    items = []
    for d in sorted(OUTPUT.iterdir()) if OUTPUT.exists() else []:
        m = d / "meta.json"
        if m.exists():
            items.append(json.loads(m.read_text(encoding="utf-8")))
    return items


def make_interactive(cfg):
    """Legacy one-click API; new dashboard uses prepare_interactive for staged workflow."""
    with RunLock():
        return [make_one(cfg)]


def make(cfg, count):
    with RunLock():
        return _make(cfg, count)


def _make(cfg, count):
    made = 0
    attempts = 0
    max_attempts = count * int(cfg["quality"].get("max_attempts_per_video", 2))
    results = []
    pending = unfinished()
    while made < count and attempts < max_attempts:
        attempts += 1
        folder = pending.pop(0) if pending else None
        log(f"=== Video {made + 1}/{count} (attempt {attempts}{', resuming' if folder else ''}) ===")
        try:
            if folder is None and cfg.get("auto", {}).get("daily_uses_auto", True):
                meta = auto_make(cfg)
            else:
                meta = make_one(cfg, folder)
            results.append(meta)
            if meta["status"] == "ready_for_review":
                made += 1
                from . import youtube
                yc = youtube.settings(cfg)
                if yc.get("enabled") and not yc.get("require_manual_approval", True):
                    upload_video(cfg, meta["id"])  # only videos that passed QA are ever uploaded unattended
        except Exception as e:
            log(f"!! Video failed: {str(e)[:600]}")
            if folder is not None:
                (folder / "resume_failed").write_text(str(e)[:2000], encoding="utf-8")
    log(f"Done: {made}/{count} videos passed quality checks.")
    return results


def rerender(cfg, vid, voice: str | None = None, cached_only: bool = False) -> dict:
    """Rebuild a video from its saved plan, narration and images. With --voice, your own recording
    replaces the AI narration (the strongest originality signal you can add)."""
    folder = OUTPUT / vid
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    topic = json.loads((folder / "topic.json").read_text(encoding="utf-8")) if (folder / "topic.json").exists() \
        else plan.get("_topic", {"topic": vid, "format": ""})
    scenes_p = plan["scenes"]
    own = Path(voice).resolve() if voice else None
    if own:
        trimmed = folder / "own_voice_trimmed.wav"
        render.run(["ffmpeg", "-y", "-v", "error", "-i", own, "-af",
                    "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
                    "silenceremove=start_periods=1:start_threshold=-45dB,areverse", "-ar", "48000", "-ac", "2", trimmed])
        total = tts.probe_duration(trimmed)
        counts = [max(1, len(s["narration"].split())) for s in scenes_p]
        audio = []
        for s, c in zip(scenes_p, counts):
            d = total * c / sum(counts)
            audio.append({"duration": d, "words": tts.even_word_timings(s["narration"], d)})
        own = trimmed
        log(f"• Using your narration ({total:.1f}s); captions are spread evenly per scene, check them")
    elif cached_only:
        # NEVER trigger TTS, vision, research or other AI services for local edits.
        audio = []
        for i, scene in enumerate(scenes_p, 1):
            wav = folder / "audio" / f"scene_{i:02d}.wav"
            cache = wav.with_suffix(".json")
            if not wav.is_file() or not cache.is_file():
                raise RuntimeError(f"Cached narration missing for scene {i}; local edit blocked")
            data = json.loads(cache.read_text(encoding="utf-8"))
            if data.get("text") != scene["narration"]:
                raise RuntimeError(f"Cached narration mismatch for scene {i}; local edit blocked")
            audio.append({**data, "path": wav})
        audio = enforce_runtime(audio, cfg, folder)
    else:
        audio = [tts.speak_scene(cfg, s["narration"], folder / "audio" / f"scene_{i:02d}.wav",
                                 delivery=s.get("delivery", "")) for i, s in enumerate(scenes_p, 1)]
        # Match the original production path: preserve gentle tempo correction
        # and word-aligned captions when a 55s script was slightly too long.
        audio = enforce_runtime(audio, cfg, folder)
    previous = {}
    old_meta_path = folder / "meta.json"
    if old_meta_path.exists():
        old_meta = json.loads(old_meta_path.read_text(encoding="utf-8"))
        previous = {int(x["scene"]): x for x in old_meta.get("scenes", []) if "scene" in x}
    scenes, scene_meta = [], []
    for i, (s, a) in enumerate(zip(scenes_p, audio), 1):
        img = folder / "images" / f"scene_{i:02d}.png"
        clips = sorted((folder / "stock").glob("*.mp4"))
        if img.exists():
            scenes.append({"kind": "image", "src": img, "motion": s.get("motion", "zoom_in"), "audio": a,
                           "fx": s.get("fx") or [], "card": s.get("info_card", ""),
                           "delivery": s.get("delivery", ""), "narration": s.get("narration", "")})
        elif clips:
            scenes.append({"kind": "video", "src": clips[min(i - 1, len(clips) - 1)], "audio": a,
                           "delivery": s.get("delivery", ""), "narration": s.get("narration", "")})
        else:
            raise RuntimeError(f"Scene {i} has no image; run: python -m studio.pipeline resume {vid}")
        # A rerender must never erase the original image-screening findings.
        prior = previous.get(i, {})
        scene_meta.append({"scene": i, "kind": scenes[-1]["kind"],
                           "issues": list(prior.get("issues", [])),
                           "provider": prior.get("provider", "cached"), "seconds": a["duration"]})
    return _finish(cfg, folder, plan, topic, scenes, scene_meta, [], audio, dt.datetime.now(),
                   own_voice=own, reuse_sound_bed=cached_only)


def rerender_masked(cfg, vid):
    """Reuse the SAME topic, source images and cached voice; restore on any failure."""
    from . import living
    if not re.fullmatch(r"[a-zA-Z0-9_\-]+", vid):
        raise ValueError("Invalid video ID")
    with RunLock():
        folder = OUTPUT / vid
        old_video = folder / "final_video.mp4"
        old_meta = folder / "meta.json"
        if not old_video.is_file() or not old_meta.is_file():
            raise RuntimeError("Generate and review the original video first")
        current_meta = json.loads(old_meta.read_text(encoding="utf-8"))
        if current_meta.get("youtube_id") or current_meta.get("status") not in ("ready_for_review", "failed_qa"):
            raise RuntimeError("Only unpublished videos awaiting review can be modified")
        plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
        selected = [i for i in range(1, len(plan["scenes"]) + 1)
                    if living.has_masks(folder / "images" / f"scene_{i:02d}.png")]
        if not selected:
            raise RuntimeError("Paint and save at least one mask first")
        # Avoid unexpected paid/free model calls and protect the original narration.
        for i, s in enumerate(plan["scenes"], 1):
            wav = folder / "audio" / f"scene_{i:02d}.wav"
            js = wav.with_suffix(".json")
            if not wav.exists() or not js.exists():
                raise RuntimeError(f"Cached scene {i} narration is missing; refusing to regenerate it")
            data = json.loads(js.read_text(encoding="utf-8"))
            if data.get("text") != s["narration"]:
                raise RuntimeError(f"Cached scene {i} script differs; refusing to change the narration")
        baseline = folder / "video_before_living_motion.mp4"
        baseline_meta = folder / "meta_before_living_motion.json"
        # Preserve the true unedited version even if the user improves masks
        # several times. A separate, short-lived backup protects EACH attempt.
        if not baseline.exists():
            shutil.copy2(old_video, baseline)
            baseline_meta.write_bytes(old_meta.read_bytes())
        elif not baseline_meta.exists():
            raise RuntimeError("Original video metadata backup is missing. Refusing to modify it")
        attempt_backup = folder / "video_before_last_living_attempt.mp4"
        shutil.copy2(old_video, attempt_backup)
        original_meta = old_meta.read_bytes()
        try:
            result = rerender(cfg, vid, cached_only=True)
            if result.get("status") != "ready_for_review" or not result.get("qa", {}).get("passed"):
                raise RuntimeError("Selective-motion re-render failed mandatory video QA")
            result["living_masked_scenes"] = selected
            result["status"] = "ready_for_review"  # manual review again
            save_meta(folder, result)
            return result
        except Exception:
            shutil.copy2(attempt_backup, old_video)
            old_meta.write_bytes(original_meta)
            raise
        finally:
            attempt_backup.unlink(missing_ok=True)


def rerender_cinematic(cfg, vid: str) -> dict:
    """Apply saved continuity plan using ONLY cached narration and original images.

    Preserve both the first pre-polish video and the immediately previous edit.
    Revert if FFmpeg or mandatory video QA fails. No additional topics or AI calls.
    """
    from . import continuity
    if not re.fullmatch(r"[a-zA-Z0-9_\-]+", vid):
        raise ValueError("Invalid video ID")
    with RunLock():
        folder = OUTPUT / vid
        final = folder / "final_video.mp4"
        meta_path = folder / "meta.json"
        if not final.is_file() or not meta_path.is_file():
            raise RuntimeError("Generate and review a video first")
        old_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if old_meta.get("youtube_id") or old_meta.get("status") not in ("ready_for_review", "failed_qa"):
            raise RuntimeError("Only unpublished, unapproved videos may be polished")
        plan_data = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
        if continuity.load(folder, len(plan_data["scenes"])) is None:
            raise RuntimeError("Save the transition plan before applying")
        # Refuse to switch to an online engine if cached audio is incomplete.
        for i, scene in enumerate(plan_data["scenes"], 1):
            wave = folder / "audio" / f"scene_{i:02d}.wav"
            cache = wave.with_suffix(".json")
            if not wave.is_file() or not cache.is_file() or \
                    json.loads(cache.read_text(encoding="utf-8")).get("text") != scene["narration"]:
                raise RuntimeError(f"Missing or mismatched voice cache for scene {i}")
        baseline = folder / "video_before_cinematic_polish.mp4"
        baseline_meta = folder / "meta_before_cinematic_polish.json"
        if not baseline.is_file():
            shutil.copy2(final, baseline)
            baseline_meta.write_bytes(meta_path.read_bytes())
        elif not baseline_meta.is_file():
            raise RuntimeError("Missing cinematic baseline metadata; refusing to overwrite")
        attempt = folder / "video_before_last_polish_attempt.mp4"
        shutil.copy2(final, attempt)
        previous_meta = meta_path.read_bytes()
        try:
            result = rerender(cfg, vid, cached_only=True)
            if result.get("status") != "ready_for_review" or not result.get("qa", {}).get("passed"):
                raise RuntimeError("Cinematic polish did not pass mandatory QA")
            result["description"] = old_meta.get("description", result.get("description", ""))
            result["cinematic_polish"] = "locally edited, pending human review"
            save_meta(folder, result)
            return result
        except Exception:
            shutil.copy2(attempt, final)
            meta_path.write_bytes(previous_meta)
            raise
        finally:
            attempt.unlink(missing_ok=True)


def rerender_visual_director(cfg, vid: str) -> dict:
    """Rebuild a previously generated Short using existing cache and safe rollback."""
    from . import continuity
    if not re.fullmatch(r"[a-zA-Z0-9_\-]+", vid):
        raise ValueError("Invalid video ID")
    folder = OUTPUT / vid
    plan_file = folder / "plan.json"
    if not plan_file.is_file():
        raise RuntimeError("Missing saved plan")
    scenes_plan = json.loads(plan_file.read_text(encoding="utf-8"))["scenes"]
    clips = [{"kind": "image", "src": folder / "images" / f"scene_{i:02d}.png",
              "delivery": s.get("delivery", "")} for i, s in enumerate(scenes_plan, 1)]
    continuity.get_or_create(folder, clips)
    return rerender_cinematic(cfg, vid)


def restore_pre_cinematic(vid: str) -> Path:
    """Restore the video and metadata as they were before first polish."""
    if not re.fullmatch(r"[a-zA-Z0-9_\-]+", vid):
        raise ValueError("Invalid video ID")
    with RunLock():
        folder = OUTPUT / vid
        baseline = folder / "video_before_cinematic_polish.mp4"
        baseline_meta = folder / "meta_before_cinematic_polish.json"
        if not baseline.is_file() or not baseline_meta.is_file():
            raise RuntimeError("No pre-polish video to restore")
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        if meta.get("youtube_id") or meta.get("status") not in ("ready_for_review", "failed_qa"):
            raise RuntimeError("Cannot replace an approved/uploaded video")
        shutil.copy2(baseline, folder / "final_video.mp4")
        (folder / "meta.json").write_bytes(baseline_meta.read_bytes())
        return folder / "final_video.mp4"


def restore_original_video(vid):
    """Explicit user-initiated, lossless rollback to the pre-cinemagraph video.

    Does not generate new media or incur API calls. Saved masks remain editable.
    """
    if not re.fullmatch(r"[a-zA-Z0-9_\-]+", vid):
        raise ValueError("Invalid video ID")
    with RunLock():
        folder = OUTPUT / vid
        baseline = folder / "video_before_living_motion.mp4"
        baseline_meta = folder / "meta_before_living_motion.json"
        if not baseline.is_file() or not baseline_meta.is_file():
            raise RuntimeError("No original video backup to restore")
        # Never overwrite the local copy after upload or final approval.
        current = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        if current.get("youtube_id") or current.get("status") not in ("ready_for_review", "failed_qa"):
            raise RuntimeError("Cannot replace an approved or uploaded video")
        shutil.copy2(baseline, folder / "final_video.mp4")
        (folder / "meta.json").write_bytes(baseline_meta.read_bytes())
        return folder / "final_video.mp4"



def unfinished(limit_days=2) -> list[Path]:
    """Folders from recent runs that crashed before a video was made."""
    out = []
    cutoff = dt.datetime.now() - dt.timedelta(days=limit_days)
    for d in sorted(OUTPUT.iterdir()) if OUTPUT.exists() else []:
        if (d / "topic.json").exists() and not (d / "meta.json").exists() and not (d / "resume_failed").exists():
            try:
                if dt.datetime.strptime(d.name[:15], "%Y%m%d_%H%M%S") > cutoff:
                    out.append(d)
            except ValueError:
                pass
    return out


def _pid_alive(pid: int) -> bool:
    """True if a process with this PID is running (Windows-safe: never sends a signal there)."""
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


class RunLock:
    """Stops two runs (scheduler + dashboard) from fighting over the free quotas.
    Self-healing: a lock left by a crashed or closed run (its process is gone) is removed automatically."""
    path = ROOT / "data" / "run.lock"
    _depth = 0  # v3.8: re-entrant inside one process (Auto = prepare + finalize under one lock)

    def __enter__(self):
        if RunLock._depth > 0:
            RunLock._depth += 1
            return self
        self.path.parent.mkdir(exist_ok=True)
        if self.path.exists():
            try:
                info = json.loads(self.path.read_text(encoding="utf-8"))
            except Exception:
                info = {}
            pid = int(info.get("pid", 0) or 0)
            age = dt.datetime.now().timestamp() - self.path.stat().st_mtime
            if pid and _pid_alive(pid) and pid != os.getpid() and age < 4 * 3600:
                raise RuntimeError(f"Another run is in progress (PID {pid}, started {info.get('started')}). "
                                   "Wait for it to finish, or close it first.")
            log(f"  removed stale lock from a run that is no longer active (PID {pid or 'unknown'})")
            self.path.unlink(missing_ok=True)
        self.path.write_text(json.dumps({"pid": os.getpid(), "started": dt.datetime.now().isoformat(timespec="seconds")}),
                             encoding="utf-8")
        RunLock._depth = 1
        return self

    def __exit__(self, *exc):
        RunLock._depth = max(0, RunLock._depth - 1)
        if RunLock._depth > 0:
            return
        if exc and exc[0] is not None and exc[0] is not KeyboardInterrupt:
            log("!! Run stopped by error: " + "".join(traceback.format_exception(*exc))[-1500:])
        self.path.unlink(missing_ok=True)


def check(cfg):
    from . import quota
    q = quota.summary()
    print(f"Free quota used today (Pacific day {q['day']}):", q["count"] or "nothing yet",
          "| exhausted:", q["exhausted"] or "none")
    print("Text providers ready:", llm.available(cfg) or "NONE - add GEMINI_API_KEY or GROQ_API_KEY to .env, or start Ollama")
    img = []
    if secret("CLOUDFLARE_ACCOUNT_ID") and secret("CLOUDFLARE_API_TOKEN"):
        img.append("cloudflare")
    if (ROOT / cfg["images"].get("comfyui_workflow", "")).exists():
        img.append("comfyui (if running)")
    if secret("OPENAI_API_KEY"):
        img.append("openai (paid)")
    print("Image providers configured:", img or "NONE - add Cloudflare keys to .env or set up ComfyUI")
    print("Pexels stock footage:", "yes" if secret("PEXELS_API_KEY") else "no (optional)")
    print("FFmpeg:", shutil.which("ffmpeg") or "MISSING", "| NVENC:", render.nvenc_ok())
    music = [p for p in (ROOT / cfg["render"].get("music_dir", "assets/music")).rglob("*")
             if p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg", ".flac"}]
    print("Freesound CC0 sound effects:", "yes" if secret("FREESOUND_API_KEY") else
          "no (optional; built-in synthetic whooshes/hits still work)")
    print("Music tracks:", len(music), "(licensed tracks only)" if music else
          "-> 0: a simple built-in background bed is used. For better sound add 10-15 free tracks from "
          "YouTube Studio > Audio Library into assets\\music\\<mood>\\")
    from . import youtube
    print("YouTube upload:", "on" if youtube.settings(cfg).get("enabled") else "off",
          "| connected:", youtube.TOKEN.exists(), "| client_secret.json:", youtube.CLIENT.exists(),
          "(set it up in the dashboard tab 'YouTube channel')")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="studio.pipeline")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    m = sub.add_parser("make")
    m.add_argument("--count", type=int, default=1)
    sub.add_parser("daily")
    sub.add_parser("auto")
    sub.add_parser("list")
    a = sub.add_parser("approve")
    a.add_argument("id")
    a.add_argument("--override-qa", action="store_true", help="approve even though QA failed (you checked it)")
    u = sub.add_parser("upload")
    u.add_argument("id")
    sub.add_parser("auth")
    r = sub.add_parser("resume")
    r.add_argument("id")
    rr = sub.add_parser("rerender")
    rr.add_argument("id")
    rr.add_argument("--voice", help="your own narration recording (wav/mp3/m4a)")
    args = ap.parse_args(argv)
    cfg = load_config()
    if args.cmd == "check":
        check(cfg)
    elif args.cmd == "make":
        make(cfg, args.count)
    elif args.cmd == "daily":
        make(cfg, int(cfg["schedule"].get("videos_per_day", 2)))
    elif args.cmd == "auto":
        auto_make(cfg)
    elif args.cmd == "list":
        for it in queue():
            print(f"{it['id']:55} {it['status']:18} {it.get('title', '')}")
    elif args.cmd == "approve":
        approve(cfg, args.id, override_qa=args.override_qa)
    elif args.cmd == "upload":
        upload_video(cfg, args.id)
    elif args.cmd == "resume":
        with RunLock():
            make_one(cfg, OUTPUT / args.id)
    elif args.cmd == "rerender":
        rerender(cfg, args.id, args.voice)
    elif args.cmd == "auth":
        from . import youtube
        youtube.authorise()


if __name__ == "__main__":
    sys.exit(main())
