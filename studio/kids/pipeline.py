"""Make one kids' video from start to finish, with resume: story -> pictures -> voices -> animation -> final.

Everything lives in kids/output/<date>_<id>/ and never touches the history channel's folders.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from PIL import Image

from . import animate, art, judge, render, safety, topics, voices, writer
from . import config as kc


def _slug(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")
    return s[:40] or "story"


def new_folder(story: dict) -> Path:
    f = kc.OUTPUT / f"{time.strftime('%Y%m%d_%H%M%S')}_{_slug(story.get('title_en') or 'kids-story')}"
    f.mkdir(parents=True, exist_ok=True)
    return f


def _save(p: Path, data):
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def videos() -> list[dict]:
    out = []
    for m in sorted(kc.OUTPUT.glob("*/meta.json"), reverse=True):
        try:
            d = json.loads(m.read_text(encoding="utf-8"))
            d["folder"] = str(m.parent)
            out.append(d)
        except (OSError, ValueError):
            continue
    return out


def upload_meta(story: dict, cfg: dict) -> dict:
    tags = list(dict.fromkeys(story.get("tags", []) + ["बच्चों की कहानी", "hindi kahani", "kids story", "cartoon"]))
    desc = story.get("description", "").strip()
    if story.get("moral") and story["moral"] not in desc:
        desc += f"\n\nसीख: {story['moral'].replace('सीख:', '').strip()}"
    desc += "\n\n#बच्चोंकीकहानी #HindiKahani #KidsStory"
    return {"title": story["title"][:100], "title_en": story.get("title_en", ""), "description": desc,
            "description_en": f"A gentle animated Hindi story for kids. Lesson: {story.get('title_en', '')}",
            "tags": tags[:15], "language_code": "hi", "made_for_kids": True,
            "category_id": cfg.get("youtube", {}).get("category_id", "1")}


def qa(video: Path, story: dict, cfg: dict, voice: list[dict], stats: dict, cast: dict) -> dict:
    from .. import quality
    checks = []

    def add(name, ok, detail, hard=True):
        checks.append({"check": name, "ok": bool(ok), "detail": detail, "hard": hard})

    info = quality._probe(video)
    vs = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    dur = float(info.get("format", {}).get("duration", 0) or 0)
    add("vertical 1080x1920", (vs.get("width"), vs.get("height")) == (1080, 1920), f"{vs.get('width')}x{vs.get('height')}")
    add("length fits Shorts (15 s to 3 min)", 15 <= dur <= 180, f"{dur:.1f} s")
    lufs = quality._loudness(video)
    add("loudness -14 LUFS", lufs is not None and abs(lufs + 14) <= 1.5, f"{lufs} LUFS")
    black = quality._black_seconds(video)
    add("no black frames", black < .6, f"{black:.1f} s black")
    rules = writer.validate(story, cfg)
    add("story rules and safety", not rules, "; ".join(rules[:4]) or "all passed")
    add("kids safety words", not safety.all_problems(story), "; ".join(safety.all_problems(story)[:3]) or "clean")
    if writer.quiz_on(cfg):
        pauses = render.interaction_seconds(voice)
        add("child gets a turn to answer", pauses > 0, f"{pauses:.1f} s of thinking time")
    add("a lesson the story shows", bool(story.get("moral")), story.get("moral", "")[:60])
    eng = sorted({v.get("engine", "edge") for v in voice})
    add("natural storyteller voice", eng == ["gemini"], "one Gemini storyteller" if eng == ["gemini"]
        else "edge voices (Gemini storyteller not available today)", hard=False)
    add("cartoon assets used", len(stats.get("assets_used", [])) >= 3, f"{len(stats.get('assets_used', []))}: "
        + ", ".join(stats.get("assets_used", [])[:12]))
    bad = [f"{k}: {'; '.join(v['problems'])}" for k, v in cast.items() if v.get("problems")]
    add("character pictures cut out cleanly", not bad, "; ".join(bad) or "clean", hard=False)
    add("marked Made for Kids", True, "uploads are always marked made for kids (COPPA)")
    crit = (story.get("checks") or {}).get("critic") or {}
    if crit.get("score") is not None:
        add("kids critic score", crit["score"] >= float(cfg.get("story", {}).get("min_score", 7.5)) - .5,
            f"{crit['score']}/10 by {crit.get('by')}", hard=False)
    failed = [c for c in checks if not c["ok"] and c["hard"]]
    return {"status": "ready_for_review" if not failed else "needs_attention", "checks": checks,
            "duration": round(dur, 1), "lufs": lufs}


def make(base_cfg: dict | None = None, idea: dict | None = None, mock: bool = False, folder: Path | None = None,
         log=print) -> dict:
    """The whole job. Pass `folder` to resume an earlier run (nothing finished is redone)."""
    from .. import doctor, images
    cfg = kc.load(base_cfg)
    if mock:
        cfg["llm"]["order"], cfg["images"]["order"] = ["mock"], ["mock"]
    t_start = time.time()
    took: dict[str, float] = {}  # v4.7: minutes per stage, so a slow PC shows which step to speed up
    mark = [time.time()]

    def lap(name: str):
        now = time.time()
        took[name] = round((now - mark[0]) / 60, 2)
        mark[0] = now
        log(f"  [{name}: {took[name]:.1f} min]")

    story = None
    if folder and (Path(folder) / "story.json").exists():
        folder = Path(folder)
        story = json.loads((folder / "story.json").read_text(encoding="utf-8"))
        log(f"Resuming: {story['title']}")
    else:
        if not mock:
            images.preflight(cfg, log)  # pictures used up today? stop before spending any AI text quota
        idea = idea or topics.pick(cfg, log)
        lib = art.library()
        story = writer.write(cfg, idea, lib, log)
        story["idea"] = idea
        folder = new_folder(story)
        _save(folder / "story.json", story)
        log(f"Story: {story['title']} ({len(story['scenes'])} scenes, {writer.spoken_words(story)} words)")
    lap("story")
    meta_p = folder / "meta.json"
    rc = cfg["render"]
    # pictures
    need = art.credits_needed(cfg, story)
    if need["characters"] or need["places"]:
        log(f"Pictures to draw: {need['characters']} characters, {need['places']} places "
            f"(about {need['credits']} Cloudflare credits)")
    cast, sprites = {}, {}
    for c in story["cast"]:
        m = art.character(cfg, c, mock=mock, log=log)
        cast[c["id"]] = m
        im = Image.open(m["sprite"])
        sprites[c["id"]] = {"path": m["sprite"], "size": im.size, "cast_size": c.get("size", "medium"),
                            "flip": m.get("flip", False)}
    backgrounds = {p["id"]: art.background(cfg, p, mock=mock, log=log) for p in story["places"]}
    lap("pictures")
    # voices, animation, overlays, sound
    voice = voices.narrate(cfg, story, folder / "audio", mock=mock, log=log)
    lap("voices")
    times = render.timeline(voice, int(rc.get("fps", 30)))
    jobs = animate.build_jobs(story, voice, sprites, backgrounds, folder, rc)
    todo = [j for j in jobs if not Path(j["out"]).exists()]
    if todo:
        animate.render_all(todo, log=log)
    lap("animation")
    log("Adding captions, cartoon effects and quiz moments...")
    cues, stats = render.build_ass(story, voice, times, sprites, rc, folder / "captions.ass")
    mix = render.mix_audio(voice, times, cues, story, folder, rc)
    final = render.assemble([j["out"] for j in jobs], mix, folder / "captions.ass", folder / "final.mp4", rc)
    doctor.remaster_audio(final)
    thumb = render.thumbnail(final, story, voice, times, folder / "thumbnail.jpg")
    lap("captions, sound and final video")
    result = qa(final, story, cfg, voice, stats, cast)
    log("Judging the finished video (motion, pacing, colour, variety)...")
    verdict = judge.judge(final, story, voice, times, stats, topics.history())
    judge.save(folder, verdict)
    result["checks"].append({"check": "video judge (lively, easy to follow, varied)", "ok": verdict["score"] >= 65,
                             "detail": f"{verdict['score']}/100 ({verdict['verdict']})"
                             + "".join(f"; {i['check']}: {i['fix']}" for i in verdict["items"] if not i["ok"])[:400],
                             "hard": True})
    if verdict["score"] < 65:
        result["status"] = "needs_attention"
    result["judge"] = verdict["score"]
    lap("checks")
    meta = {"title": story["title"], "video": str(final), "thumbnail": str(thumb) if thumb else "",
            "status": result["status"], "qa": result, "upload": upload_meta(story, cfg), "stats": stats,
            "format": story.get("format"), "minutes": round((time.time() - t_start) / 60, 1), "stage_minutes": took,
            "cast": {k: {"name": v.get("name"), "reused": v.get("reused")} for k, v in cast.items()},
            "created": time.strftime("%Y-%m-%d %H:%M"), "uploaded": None}
    _save(meta_p, meta)
    for j in jobs:  # the scene clips are inside final.mp4 now
        Path(j["out"]).unlink(missing_ok=True)
    topics.remember({"topic": (story.get("idea") or {}).get("topic", story["title"]), "title": story["title"],
                     "folder": folder.name, **judge.fingerprint(story)})
    log(f"Done: {result['status']} · {result['duration']} s · {result['lufs']} LUFS · "
        f"{len(stats['assets_used'])} effects · judge {result.get('judge')}/100 · {meta['minutes']} min")
    return {**meta, "folder": str(folder)}
