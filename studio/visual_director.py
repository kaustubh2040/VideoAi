"""v3.6 Visual Director: verified, lightweight factual motion graphics.

All words/numbers come from the already generated story; no new LLM call or
new fact is introduced here. Only the plan's fact-checked info_cards qualify.
ASS vector graphics are rendered in the existing libass pass, so there is no
per-frame Python loop, GPU load, image credit, or second video encoding pass.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

FILENAME = "visual_director.json"
YEARS = re.compile(r"(?<!\d)(?:1\d{3}|20\d{2}|[5-9]\d{2})(?!\d)")
NUMBER = re.compile(r"(?<!\d)\d[\d,]*(?:\.\d+)?\+?(?!\d)")
ALLOWED = {"timeline", "comparison", "milestone", "route"}


def _safe(text: str, limit: int = 100) -> str:
    # Never permit model/user ASS injection. Narration is not modified.
    cleaned = re.sub(r"[{}\\\r\n\x00-\x1f]", " ", str(text))
    return re.sub(r"\s+", " ", cleaned).strip()[:limit]


def _verified(plan: dict) -> bool:
    fc = plan.get("_fact_check") or {}
    research = plan.get("_research") or {}
    if fc.get("skipped") or not fc.get("verdicts") or not research.get("grounded") or not research.get("sources"):
        return False
    from .planner import fact_problems
    verdicts = fc.get("verdicts", [])
    if not isinstance(verdicts, list) or not verdicts:
        return False
    if any(not isinstance(v, dict) or (str(v.get("status", "")).lower() not in ("supported", "disputed")) or
           (str(v.get("status", "")).lower() == "disputed" and not v.get("framed_as_legend_in_narration"))
           for v in verdicts):
        return False
    return not fact_problems(fc)


def _comparison_parts(text: str) -> list[tuple[str, str]]:
    chunks = re.split(r"\s*[•|]\s*", text)
    if len(chunks) != 2:
        return []
    found = []
    for chunk in chunks:
        m = NUMBER.search(chunk)
        if not m or len(chunk) > 42:
            return []
        value = _safe(m.group(0), 14)
        label = _safe((chunk[:m.start()] + chunk[m.end():]).strip(" -–—:;"), 27)
        if not label:
            return []
        found.append((value, label))
    return found


def propose(plan: dict, *, maximum: int = 3) -> dict:
    scenes = plan.get("scenes") or []
    result = {"schema_version": 1, "enabled": True, "scene_count": len(scenes),
              "verified": _verified(plan), "aids": [], "reason": ""}
    if not result["verified"]:
        result["reason"] = "No source-grounded, clean fact-check report: avoid authoritative graphics."
        return result
    cards = []
    for i, scene in enumerate(scenes, 1):
        text = _safe(scene.get("info_card") or "", 90)
        if text and i > 1 and i < len(scenes) and not re.search(r"कहा जाता|legend|दावा|अफवाह", text, flags=re.I):
            cards.append((i, text))
    date_cards = [(i, text, YEARS.search(text).group(0)) for i, text in cards if YEARS.search(text)]
    # A visual timeline requires multiple dated beats in their story order.
    timeline_ok = len({x[2] for x in date_cards}) >= 2 and len(date_cards) <= 5 and \
        [int(x[2]) for x in date_cards] == sorted(int(x[2]) for x in date_cards)
    candidates = []
    for i, text in cards:
        comparison = _comparison_parts(text)
        year_match = YEARS.search(text)
        if comparison:
            kind, importance = "comparison", 5
        elif year_match:
            kind, importance = "timeline" if timeline_ok else "milestone", 4
        elif NUMBER.search(text):
            kind, importance = "milestone", 3
        else:
            continue  # Names alone do not justify another floating label.
        candidates.append({"scene": i, "kind": kind, "text": text, "enabled": True,
                           "rank": importance, "reason": "Existing fact-checked information card"})
    # Choose high-value beats with spacing, not repetitive template overlays.
    chosen = []
    for item in sorted(candidates, key=lambda it: (-it["rank"], it["scene"])):
        if any(abs(item["scene"] - other["scene"]) <= 1 for other in chosen):
            continue
        chosen.append(item)
        if len(chosen) >= max(0, min(int(maximum), 4)):
            break
    chosen.sort(key=lambda it: it["scene"])
    for item in chosen:
        item.pop("rank", None)
    result["aids"] = chosen
    result["timeline_years"] = list(dict.fromkeys(x[2] for x in date_cards))[:4] if timeline_ok else []
    return result


def validate(data: dict, scene_count: int) -> dict:
    if not isinstance(data, dict) or int(data.get("scene_count", -1)) != scene_count:
        raise ValueError("Visual Director scene count changed; regenerate the graphic plan")
    out = {"schema_version": 1, "enabled": bool(data.get("enabled", True)),
           "scene_count": scene_count, "verified": bool(data.get("verified", False)),
           "reason": _safe(data.get("reason", ""), 160), "aids": []}
    known = set()
    for aid in data.get("aids", []):
        if not isinstance(aid, dict):
            raise ValueError("Invalid aid")
        i = int(aid.get("scene", 0))
        kind = aid.get("kind")
        if not 1 <= i <= scene_count or i in known or kind not in ALLOWED:
            raise ValueError("Invalid graphic scene, duplicate, or type")
        known.add(i)
        out["aids"].append({"scene": i, "kind": kind,
                            "text": _safe(aid.get("text", ""), 90),
                            "stops": [_safe(x, 23) for x in aid.get("stops", [])][:4] if isinstance(aid.get("stops", []), list) else [],
                            "enabled": bool(aid.get("enabled", True)),
                            "reason": _safe(aid.get("reason", ""), 130)})
    if len(out["aids"]) > 4:
        raise ValueError("At most four informational overlays per Short")
    for aid in out["aids"]:
        if aid["kind"] == "route":
            if not 2 <= len(aid["stops"]) <= 4:
                raise ValueError("Route requires 2-4 user-verified places")
            limit = 20 if len(aid["stops"]) == 2 else (15 if len(aid["stops"]) == 3 else 11)
            if any(len(stop) > limit for stop in aid["stops"]):
                raise ValueError(f"Route stop labels must be at most {limit} characters for this many stops")
    years = data.get("timeline_years", [])
    out["timeline_years"] = [_safe(x, 8) for x in years][:4] if isinstance(years, list) else []
    return out


def save(folder: Path, data: dict) -> Path:
    folder = Path(folder)
    checked = validate(data, data["scene_count"])
    file = folder / FILENAME
    tmp = file.with_suffix(".tmp")
    tmp.write_text(json.dumps(checked, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(file)
    return file


def get_or_create(folder: Path, plan: dict, *, maximum: int = 3) -> dict:
    file = Path(folder) / FILENAME
    if file.is_file():
        try:
            data = validate(json.loads(file.read_text(encoding="utf-8")), len(plan.get("scenes", [])))
            # An editor must not be able to bypass a missing fact-check by writing verified=true.
            if not _verified(plan):
                data["verified"] = False
                data["aids"] = []
            else:
                # Prevent stale/manually altered AI facts masquerading as verified.
                for a in data["aids"]:
                    if a["kind"] != "route" and a["text"] != _safe(plan["scenes"][a["scene"]-1].get("info_card", ""), 90):
                        a["enabled"] = False
                        a["reason"] = "Story fact changed: regenerate/review this graphic"
            return data
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            file.rename(file.with_suffix(".invalid.json"))
    result = propose(plan, maximum=maximum)
    save(folder, result)
    return result


def _asstime(t: float) -> str:
    t = max(0, t)
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def styles(font: str, H: int) -> list[str]:
    z = H / 1920
    def style(name, size, color, bold=1):
        return (f"Style: {name},{font},{round(size*z)},&H00{color},&H00{color},&H00201511,&H70000000,"
                f"{bold},0,0,0,100,100,0,0,1,4,2,5,50,50,0,1")
    return [style("VLabel", 41, "D0D5DE"), style("VNumber", 66, "66DAFF"),
            style("VYear", 49, "66DAFF"), style("VSmall", 34, "FFFFFF"),
            style("VLine", 20, "66DAFF")]


def _event(level: int, start: float, end: float, style: str, contents: str) -> str:
    return f"Dialogue: {level},{_asstime(start)},{_asstime(end)},{style},,0,0,0,,{contents}"


def events(data: dict, scenes: list[dict], rc: dict) -> tuple[list[str], set[int]]:
    """Return ASS dialogue lines and original card indices to suppress.

    This is a single libass pass, no temporary video files or frame loops.
    """
    if not data.get("enabled") or not data.get("verified"):
        return [], set()
    from .smart_graphics import overlay_y
    W, H = int(rc.get("width", 1080)), int(rc.get("height", 1920))
    sx, sy = W/1080, H/1920
    active = {int(a["scene"]): a for a in data.get("aids", []) if a.get("enabled")}
    lines, used = [], set()
    offset = 0.0
    for i, shot in enumerate(scenes, 1):
        duration = float(shot["audio"]["duration"])
        aid = active.get(i)
        if not aid or duration < 2.4 or shot.get("kind") != "image":
            offset += duration
            continue
        # Not first scene; no collision with opening hook. Finish before a scene change.
        start = offset + min(.35, duration * .12)
        end = offset + min(duration - .30, 3.65)
        if end - start < 1.4:
            offset += duration
            continue
        yy = overlay_y(Path(shot["src"]), kind="card", output_height=H)
        yy = max(int(145*sy), min(yy, int(850*sy)))
        midx = W//2
        kind = aid["kind"]
        txt = _safe(aid["text"], 90)
        fade = r"\fad(200,260)"
        if kind == "route":
            stops = aid.get("stops", [])
            if not 2 <= len(stops) <= 4:
                offset += duration
                continue
            yline = yy + round(5*sy)
            startx, width = round(145*sx), round(790*sx)
            lines.append(_event(5, start, end, "VSmall",
                                rf"{{\an5\pos({midx},{yy-round(80*sy)}){fade}}}सांकेतिक क्रम · वास्तविक पैमाने पर नहीं"))
            lines.append(_event(4, start+.12, end, "VLine",
                                rf"{{\an7\pos({startx},{yline})\p1\alpha&H50&{fade}\fscx10\t(0,450,\fscx100)}}"
                                rf"m 0 0 l {width} 0 l {width} {max(2, round(4*sy))} l 0 {max(2,round(4*sy))}{{\p0}}"))
            for j, stop in enumerate(stops):
                xx = startx + int(width*j/(len(stops)-1))
                lines.append(_event(6, start+.09*j, end, "VLine",
                                    rf"{{\an5\pos({xx},{yline}){fade}}}●"))
                lines.append(_event(5, start+.10*j, end, "VSmall",
                                    rf"{{\an5\pos({xx},{yy+round(59*sy)}){fade}}}{_safe(stop, 22)}"))
        elif kind == "comparison":
            parts = _comparison_parts(txt)
            if len(parts) != 2:
                offset += duration
                continue
            lines.append(_event(5, start, end, "VSmall",
                                rf"{{\an5\pos({midx},{yy-round(80*sy)}){fade}}}संख्याओं में"))
            for j, (value, name) in enumerate(parts):
                xx = round(W * (.285 if j == 0 else .715))
                lines.append(_event(5, start+.12*j, end, "VNumber",
                                    rf"{{\an5\pos({xx},{yy}){fade}\fscx86\fscy86\t(0,350,\fscx100\fscy100)}}{value}"))
                lines.append(_event(5, start+.12*j, end, "VLabel",
                                    rf"{{\an5\pos({xx},{yy+round(72*sy)}){fade}}}{name}"))
            # Hairline between verified numbers, not a giant opaque card.
            cx = midx
            lines.append(_event(4, start, end, "VLine",
                                rf"{{\an7\pos({cx},{yy-round(34*sy)})\p1\alpha&H70&{fade}}}"
                                rf"m 0 0 l {round(2*sx)} 0 l {round(2*sx)} {round(130*sy)} l 0 {round(130*sy)}{{\p0}}"))
        elif kind == "timeline" and len(data.get("timeline_years", [])) >= 2:
            years = data["timeline_years"]
            yline = yy + round(16*sy)
            startx, width = round(180*sx), round(720*sx)
            lines.append(_event(4, start, end, "VLine",
                                rf"{{\an7\pos({startx},{yline})\p1\alpha&H65&{fade}\fscx15\t(0,420,\fscx100)}}"
                                rf"m 0 0 l {width} 0 l {width} {max(2,round(3*sy))} l 0 {max(2,round(3*sy))}{{\p0}}"))
            for j, year in enumerate(years):
                xx = startx + int(width*j/(len(years)-1))
                labelcolor = "&H0066DAFF&" if year in txt else "&H00FFFFFF&"
                lines.append(_event(5, start+.10*j, end, "VYear",
                                    rf"{{\an5\pos({xx},{yy-round(42*sy)})\c{labelcolor}{fade}}}{year}"))
                lines.append(_event(6, start+.10*j, end, "VLine",
                                    rf"{{\an5\pos({xx},{yline}){fade}}}●"))
            current_year = next((y for y in years if y in txt), "")
            context = _safe(txt.replace(current_year, "").replace("ई.", "").strip(" •,–—-:;"), 38)
            lines.append(_event(5, start, end, "VSmall",
                                rf"{{\an5\pos({midx},{yy+round(83*sy)}){fade}}}{context or 'ऐतिहासिक समयरेखा'}"))
        else:
            # A single date or vetted number; do not repeat the old subtitle box.
            val = YEARS.search(txt) or NUMBER.search(txt)
            if not val:
                offset += duration
                continue
            big = _safe(val.group(0), 20)
            rest = _safe((txt[:val.start()] + txt[val.end():]).strip(" •,–—-:;"), 56)
            lines.append(_event(5, start, end, "VNumber",
                                rf"{{\an5\pos({midx},{yy-round(28*sy)}){fade}\fscx87\fscy87\t(0,300,\fscx100\fscy100)}}{big}"))
            if rest:
                lines.append(_event(5, start+.12, end, "VLabel",
                                    rf"{{\an5\pos({midx},{yy+round(50*sy)}){fade}}}{rest}"))
        used.add(i)
        offset += duration
    return lines, used
