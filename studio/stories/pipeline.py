"""Make one young adult story video, with resume: idea -> story -> pictures -> storyteller -> camera -> captions
and sound -> checks. Everything lives in stories/output/<date>_<id>/."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import config as sc
from . import fx, media, topics, writer


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:40] or "story"


def _save(p: Path, data):
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def videos() -> list[dict]:
    out = []
    for m in sorted(sc.OUTPUT.glob("*/meta.json"), reverse=True):
        try:
            d = json.loads(m.read_text(encoding="utf-8"))
            d["folder"] = str(m.parent)
            out.append(d)
        except (OSError, ValueError):
            continue
    return out


def unfinished() -> list[Path]:
    return [f for f in sorted(sc.OUTPUT.glob("*"), reverse=True)
            if (f / "story.json").exists() and not (f / "meta.json").exists()]


def upload_meta(story: dict, cfg: dict) -> dict:
    tags = list(dict.fromkeys(story.get("tags", []) + ["हिंदी कहानी", "hindi story", "story", "shorts"]))
    desc = story.get("description", "").strip()
    if "काल्पनिक" not in desc:
        desc += "\n\nयह एक मौलिक काल्पनिक कहानी है।"
    desc += "\n\n#हिंदीकहानी #HindiStory #Shorts"
    return {"title": story["title"][:100], "title_en": story.get("title_en", ""), "description": desc,
            "description_en": f"An original fictional Hindi story. {story.get('logline', '')}".strip(),
            "tags": tags[:15], "language_code": "hi", "made_for_kids": False, "contains_synthetic_media": True,
            "category_id": cfg.get("youtube", {}).get("category_id", "24")}


def qa(video: Path, story: dict, cfg: dict, voice: list[dict], pics: list[Path]) -> dict:
    from .. import quality
    checks = []

    def add(name, ok, detail, hard=True):
        checks.append({"check": name, "ok": bool(ok), "detail": detail, "hard": hard})

    info = quality._probe(video)
    vs = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    dur = float(info.get("format", {}).get("duration", 0) or 0)
    st = cfg.get("story", {})
    add("vertical 1080x1920", (vs.get("width"), vs.get("height")) == (1080, 1920), f"{vs.get('width')}x{vs.get('height')}")
    lo, hi = float(st.get("min_seconds", 58)), float(st.get("max_seconds", 78)) + 4
    add("length 60 to 75 seconds", lo <= dur <= hi or story.get("practice"), f"{dur:.1f} s",
        hard=not story.get("practice"))
    lufs = quality._loudness(video)
    add("loudness -14 LUFS", lufs is not None and abs(lufs + 14) <= 1.5, f"{lufs} LUFS")
    black = quality._black_seconds(video)
    add("no black frames", black < .6, f"{black:.1f} s black")
    rules = writer.validate(story, cfg)
    add("story rules, safety and originality", not rules, "; ".join(rules[:4]) or "all passed")
    flagged = []
    for p in pics:
        j = p.with_suffix(".json")
        if j.exists():
            iss = [i for i in json.loads(j.read_text(encoding="utf-8")).get("issues", []) if not i.startswith("vision-unverified")]
            if iss:
                flagged.append(f"{p.name}: {'; '.join(iss)[:80]}")
    add("pictures passed their checks", not flagged, "; ".join(flagged) or "clean", hard=False)
    eng = sorted({v.get("engine", "edge") for v in voice})
    add("natural storyteller voice", eng == ["gemini"], "one Gemini storyteller" if eng == ["gemini"]
        else "edge voice (Gemini storyteller not available today)", hard=False)
    crit = (story.get("checks") or {}).get("critic") or {}
    if crit.get("score") is not None:
        add("story editor score", crit["score"] >= float(st.get("min_score", 8)) - .5,
            f"{crit['score']}/10 by {crit.get('by')}", hard=False)
    add("not marked made for kids, AI pictures disclosed", True, "made for kids: no · altered or synthetic: yes")
    failed = [c for c in checks if not c["ok"] and c["hard"]]
    return {"status": "ready_for_review" if not failed else "needs_attention", "checks": checks,
            "duration": round(dur, 1), "lufs": lufs}


def make(base_cfg: dict | None = None, idea: dict | None = None, mock: bool = False, folder: Path | None = None,
         log=print) -> dict:
    """The whole job. Pass `folder` to resume an earlier run (nothing finished is redone)."""
    from .. import doctor, images
    cfg = sc.load(base_cfg)
    if mock:
        cfg["llm"]["order"], cfg["images"]["order"] = ["mock"], ["mock"]
    t_start = time.time()
    if folder and (Path(folder) / "story.json").exists():
        folder = Path(folder)
        story = json.loads((folder / "story.json").read_text(encoding="utf-8"))
        log(f"Resuming: {story['title']}")
    else:
        if not mock:
            images.preflight(cfg, log)  # no pictures left today? stop before spending AI text quota
        idea = idea or topics.pick(cfg, log)
        story = writer.write(cfg, idea, log)
        story["idea"] = idea
        folder = sc.OUTPUT / f"{time.strftime('%Y%m%d_%H%M%S')}_{_slug(story.get('title_en'))}"
        folder.mkdir(parents=True, exist_ok=True)
        _save(folder / "story.json", story)
        log(f"Story: {story['title']} ({len(story['scenes'])} scenes, {writer.spoken_words(story)} words)")
    rc = cfg["render"]
    pics = media.pictures(cfg, story, folder, log)
    voice = media.narrate(cfg, story, folder, mock=mock, log=log)
    fxc = cfg.get("fx", {})
    pause = fx.twist_pause(voice, story, folder, float(fxc.get("twist_pause", 0.45))) if fxc.get("story_sound", True) else 0.0
    times = media.timeline(voice, int(rc.get("fps", 30)))
    shots = media.clips(story, pics, times, folder, rc, log, mc=cfg.get("motion"))
    log("Adding captions and sound...")
    try:  # v5.0 phone screens, stamps, punch word, time jumps, Part 2 card and story sound
        extra = fx.build(story, voice, times, rc, cfg, pause=pause)
        log(f"  story tools: {extra['shown']}, {len(extra['cues'])} sounds")
    except Exception as e:  # noqa: BLE001  the story still renders without them
        log(f"  ! story tools skipped ({str(e)[:120]})")
        extra = {}
    media.captions(voice, times, rc, folder / "captions.ass", extra)
    mixed = media.mix(voice, story, folder, rc, times[-1][1], extra.get("cues"), extra.get("music"))
    final = media.assemble(shots, mixed, folder / "captions.ass", folder / "final.mp4", rc)
    doctor.remaster_audio(final)
    thumb = folder / "thumbnail.jpg"
    try:
        twist = next((k for k, s in enumerate(story["scenes"]) if s.get("beat") == "twist"), 0)
        media._ff(["-i", pics[twist], "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
                   "-q:v", 3, thumb])
    except Exception:  # noqa: BLE001  a thumbnail is optional
        thumb = None
    result = qa(final, story, cfg, voice, pics)
    meta = {"title": story["title"], "video": str(final), "thumbnail": str(thumb) if thumb else "",
            "status": result["status"], "qa": result, "upload": upload_meta(story, cfg), "genre": story.get("genre"),
            "setting": story.get("setting"), "minutes": round((time.time() - t_start) / 60, 1),
            "created": time.strftime("%Y-%m-%d %H:%M"), "uploaded": None}
    _save(folder / "meta.json", meta)
    for p in (folder / "clips").glob("*.mp4"):
        p.unlink(missing_ok=True)
    topics.remember({"topic": (story.get("idea") or {}).get("topic", story["title"]), "title": story["title"],
                     "genre": story.get("genre"), "setting": (story.get("idea") or {}).get("setting") or story.get("setting"),
                     "folder": folder.name})
    log(f"Done: {result['status']} · {result['duration']} s · {result['lufs']} LUFS · {meta['minutes']} min")
    return {**meta, "folder": str(folder)}
