"""Updates your config.toml in place (a backup is saved first).

  python configure.py --upgrade            add v3.7 settings and set 40-second videos (10 scenes, max 50 s)
  python configure.py --add-missing        only add new settings, change nothing (run by START_STUDIO.bat)
  python configure.py --preset rahasya     switch the channel niche (history | rahasya | trend_explainer)
  python configure.py --show               print the current niche and the presets

Only the lines it changes are touched; your keys, voice and times stay as they are."""
import argparse
import re
import shutil
import sys
import tomllib
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CFG = ROOT / "config.toml"

PRESETS = {
    # the current channel
    "history": {
        "niche": "Untold stories from Indian history: Maratha, Mughal, Ahom, Chola, ancient and medieval India",
        "audience": "Curious Indian viewers aged 16-40 who like history, told with energy and accuracy",
        "visual_style": "photorealistic cinematic historical film still, dramatic natural lighting, 35mm lens, "
                        "rich detail, period-accurate costumes",
        "formats": ["untold story with a twist ending", "myth vs fact", "one decision that changed history",
                    "3 surprising facts", "what really happened at", "the person history forgot",
                    "the true story behind a trending film or series"],
    },
    # recommended: wider curiosity pull, same skills and visuals
    "rahasya": {
        "niche": "India's mysteries and hidden history: the real history behind famous temples, forts, epics and "
                 "legends, ancient Indian science, unsolved mysteries and forgotten heroes, with sources",
        "audience": "Indian viewers aged 16-45 who love rahasya, itihas and 'sach kya hai' stories; Hindi, fast, "
                    "respectful of faith, clear about what is history and what is belief",
        "visual_style": "photorealistic cinematic documentary film still, dramatic natural light, 35mm lens, rich "
                        "detail, period-accurate clothing and architecture, real Indian locations",
        "formats": ["the mystery and what evidence says", "myth vs history: sach kya hai",
                    "the true story behind a trending film or series", "a place with a secret",
                    "3 facts about this you were never taught", "the forgotten person behind a famous story",
                    "how did ancient India do this"],
    },
    # background explainers on what India is searching today (not breaking news)
    "trend_explainer": {
        "niche": "The story behind what India is talking about: short, sourced Hindi explainers on the history, "
                 "science and facts behind trending films, sports, places, launches and anniversaries (no politics, "
                 "crime or tragedy coverage)",
        "audience": "Indian viewers aged 16-40 who want to understand the real story behind a trend in 40 seconds",
        "visual_style": "photorealistic cinematic documentary still, clean bright lighting, 35mm lens, rich detail",
        "formats": ["the true story behind a trending film or series", "3 facts behind today's trend",
                    "explained in 40 seconds", "what really happened", "the history of this in India",
                    "myth vs fact"],
    },
}

UPGRADE = {  # section: {key: (toml value, force)}; force=True overwrites the old default with --upgrade
    "quality": {"target_seconds": ("40", False), "max_seconds": ("50", True), "fact_check_rounds": ("3", False)},
    "images": {"scenes": ("10", True), "era_look": ("true", False), "famous_faces": ("true", False)},
    "render": {"synth_music": ("true", False), "max_mbps": ("16", False)},
    "script": {"target_seconds": ("55", False), "min_seconds": ("45", False), "max_seconds": ("62", False),
               "scenes": ("16", False), "smooth": ("true", False),
               "detail_lock": ("true", False), "simple_story": ("true", False)},
    "shots": {"enabled": ("true", False), "split_seconds": ("3.0", False), "three_shot_seconds": ("5.4", False),
              "max_zoom": ("1.9", False), "max_hold": ("6.5", False), "pace": ('"calm"', False)},
    "effects": {"map_stage": ("true", False), "map_look": ('"auto"', False), "evidence_card": ("true", False),
                "hook_drone": ("true", False), "era_grade": ("true", False),
                "icons_avoid_people": ("true", False), "calm_extra_graphics": ("1", False),
                "calm_extra_assets": ("2", False), "calm_punches": ("2", False), "living_sounds": ("true", False),
                "card_sounds": ("true", False), "battle_maps": ("true", False), "sky_dial": ("true", False),
                "old_era_sky_dial": ("true", False)},
    "motion": {"alive": ("true", False), "blink": ("true", False), "move_scale": ("0.85", False),
               "layered": ("true", False), "fallback_parallax": ("0.6", False)},
    "audio": {"sound_kit": ('"history"', False), "synth_fallback": ("true", False)},
    "intel": {"ai_vision": ("true", False)},
    "explainer": {"enabled": ("true", False), "max_beats": ("8", False), "ai_director": ("true", False),
                  "question_header": ("true", False), "fact_bar": ("true", False),
                  "question_header_seconds": ("0", False), "keyword_popups": ("false", False),
                  "intro_cards": ("true", False)},
    "auto": {"ai_motion_masks": ("true", False), "local_motion_masks": ("true", False),
             "auto_fix_length": ("true", False), "daily_uses_auto": ("true", False)},
    "trends": {"enabled": ("true", False), "geo": ('"IN"', False), "trend_videos_per_day": ("1", False),
               "max_items": ("20", False)},
}


# v5.1: values that only change when the file still holds the old default (a value you chose stays)
BUMPS = {("script", "scenes"): ("12", "16"),
         # v5.2: calmer pictures. Only the untouched v5.0/v5.1 line moves (its old comment is the marker); the
         # comment is replaced too, so a "fast" you set yourself later is never changed back.
         ("shots", "pace"): ('"fast"', '"calm"', "v5.0: a new framing",
                             '# v5.2: each picture holds about 3-6 s with slower moves; "fast" = v5.0 (a new framing '
                             'every 2 s), "live" = v4.3, "classic" = v4.2'),
         ("shots", "max_hold"): ("3.2", "6.5", "v5.0: the quality report",
                                 '# the quality report warns when one framing stays longer than this (3.2 for "fast")')}


def bump_defaults(lines) -> list[str]:
    changed = []
    for (sec, key), spec in BUMPS.items():
        old, new = spec[0], spec[1]
        marker, comment = (spec[2], spec[3]) if len(spec) > 3 else ("", "")
        start, end = section_span(lines, sec)
        if start is None:
            continue
        for i in range(start + 1, end):
            m = re.match(rf"^(\s*{re.escape(key)}\s*=\s*)([^#]*?)(\s*(#.*)?)$", lines[i])
            if m:
                if m.group(2).strip() == old and (not marker or marker in (m.group(4) or "")):
                    tail = m.group(3) or ""
                    if marker:
                        gap = len(tail) - len(tail.lstrip())
                        tail = " " * max(1, gap) + comment
                    lines[i] = f"{key} = {new}{tail}"
                    changed.append(f"[{sec}] {key} = {new}")
                break
    return changed


def toml_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def section_span(lines, name):
    start = next((i for i, l in enumerate(lines) if l.strip() == f"[{name}]"), None)
    if start is None:
        return None, None
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"^\s*\[[^\]]+\]\s*$", lines[i])), len(lines))
    return start, end


def set_key(lines, section, key, value, force=True):
    start, end = section_span(lines, section)
    if start is None:
        lines += ["", f"[{section}]", f"{key} = {value}"]
        return True
    for i in range(start + 1, end):
        m = re.match(rf"^\s*{re.escape(key)}\s*=", lines[i])
        if m:
            if not force:
                return False
            j = i
            if re.search(r"=\s*\[", lines[i]) and "]" not in lines[i].split("#")[0]:
                while j < end and "]" not in lines[j].split("#")[0]:
                    j += 1
            lines[i:j + 1] = [f"{key} = {value}"]
            return True
    k = end
    while k > start + 1 and not lines[k - 1].strip():
        k -= 1
    lines.insert(k, f"{key} = {value}")
    return True


def load_lines():
    if not CFG.exists():
        example = ROOT / "config.example.toml"
        if not example.exists():
            sys.exit("config.toml not found. Start the studio once with START_STUDIO.bat first.")
        shutil.copy(example, CFG)
    return CFG.read_text(encoding="utf-8").splitlines()


def save(lines):
    backup = CFG.with_name(f"config.backup_{datetime.now():%Y%m%d_%H%M%S_%f}.toml")
    shutil.copy(CFG, backup)
    text = "\n".join(lines) + "\n"
    tomllib.loads(text)  # never write a broken file
    CFG.write_text(text, encoding="utf-8")
    print(f"Saved config.toml (backup: {backup.name})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--upgrade", action="store_true")
    ap.add_argument("--add-missing", action="store_true")
    ap.add_argument("--preset", choices=sorted(PRESETS))
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    lines = load_lines()
    before = list(lines)
    if a.add_missing:
        for sec, kv in UPGRADE.items():
            for k, (v, _force) in kv.items():
                set_key(lines, sec, k, v, False)
        for c in bump_defaults(lines):
            print(f"  {c} (new default)")
        if lines != before:
            save(lines)
        return
    if a.show or not (a.upgrade or a.preset):
        cfg = tomllib.loads("\n".join(lines))
        print("Current niche:", cfg.get("channel", {}).get("niche"))
        print("Presets:", ", ".join(PRESETS), "(recommended: rahasya)")
        return
    if a.upgrade:
        for sec, kv in UPGRADE.items():
            for k, (v, force) in kv.items():
                if set_key(lines, sec, k, v, force):
                    print(f"  [{sec}] {k} = {v}")
        for c in bump_defaults(lines):
            print(f"  {c} (new default)")
    if a.preset:
        p = PRESETS[a.preset]
        for k in ("niche", "audience", "visual_style"):
            set_key(lines, "channel", k, toml_str(p[k]))
        fm = "[\n" + "\n".join(f"  {toml_str(f)}," for f in p["formats"]) + "\n]"
        set_key(lines, "channel", "formats", fm)
        print(f"  niche set to preset '{a.preset}'")
    save(lines)


if __name__ == "__main__":
    main()
