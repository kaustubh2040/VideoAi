"""Kids story topics: kids/topics.txt first, then a bank of well-loved public-domain stories, then AI ideas.

Every bank story is old enough to be free to retell (Panchatantra, Jataka, Hitopadesha, folk tales of
Akbar-Birbal and Tenali Raman, Aesop) or is an original idea. Each has a gentle note so the retelling stays
kind: nobody is hurt, the lesson is shown, not preached.
"""
from __future__ import annotations

import json
import random
import re
import time

from . import config as kc

FORMATS = {
    "fable": "animal fable with a clear, kind lesson",
    "clever": "a clever child or animal solves a problem with a smart idea",
    "adventure": "a small, safe adventure with a surprise and a happy ending",
    "why": "a playful 'why does it happen?' story that explains one simple nature fact",
    "habit": "a funny story that makes a good habit (brushing, sharing, sleeping on time) feel exciting",
    "bedtime": "a calm, cosy bedtime story with soft words and a sleepy ending",
}

BANK = [
    # (idea, format, source, gentle note)
    ("प्यासा कौआ और घड़े के कंकड़", "clever", "Aesop / Indian folk", "the crow thinks, tries, and wins with patience"),
    ("खरगोश और कछुए की दौड़", "fable", "Aesop", "slow and steady; the hare learns, no one is mocked cruelly"),
    ("शेर और नन्हा चूहा", "fable", "Aesop", "the mouse frees the lion from a net by nibbling it; small friends matter"),
    ("चींटी और टिड्डा", "fable", "Aesop", "the ant shares food in winter and the grasshopper learns to plan"),
    ("उत्तरी हवा और सूरज की शर्त", "why", "Aesop", "warm kindness works better than force"),
    ("लालची कुत्ता और पानी में परछाईं", "fable", "Aesop", "the dog drops the bone in water, laughs, learns not to be greedy"),
    ("लोमड़ी और खट्टे अंगूर", "fable", "Aesop", "funny excuse; lesson about trying again instead of giving up"),
    ("बंदर और मगरमच्छ की दोस्ती", "clever", "Panchatantra", "the monkey's quick idea keeps him safe; they part as friends"),
    ("बातूनी कछुआ और दो हंस", "fable", "Panchatantra", "the tortoise talks while flying on a stick, lands softly in a haystack"),
    ("कबूतरों का जाल और चूहा दोस्त", "fable", "Hitopadesha", "pigeons fly up together with the net; the mouse friend frees them"),
    ("हाथी और चूहों की दोस्ती", "fable", "Panchatantra", "mice help elephants out of a net; friendship has no size"),
    ("शेर और चालाक खरगोश", "clever", "Panchatantra", "the lion sees his reflection in a well and promises to be kind; nobody falls"),
    ("नीला सियार", "fable", "Panchatantra", "the jackal gets painted blue, pretends to be king, then happily chooses to be himself"),
    ("सोने का हंस", "fable", "Jataka", "a golden swan shares feathers; being greedy makes them stop shining"),
    ("बंदरों का पुल", "adventure", "Jataka", "the monkey king makes a bridge so all monkeys cross the river safely"),
    ("बीरबल और कौवों की गिनती", "clever", "Akbar-Birbal folk tale", "Birbal's funny clever answer about crows visiting relatives"),
    ("बीरबल की खिचड़ी", "clever", "Akbar-Birbal folk tale", "a pot far from the fire never cooks; kindness to a poor man"),
    ("तेनाली राम और बगीचे के चोर", "clever", "Tenali Raman folk tale", "Tenali tricks the thieves into watering his garden all night"),
    ("तेनाली राम और जादुई घड़ा", "clever", "Tenali Raman folk tale", "an honest answer wins over a boastful trick"),
    ("चाँद अपना आकार क्यों बदलता है?", "why", "original", "the moon plays hide and seek with sunlight"),
    ("बारिश कहाँ से आती है?", "why", "original", "a little water drop travels up as vapour and comes back as rain"),
    ("नन्हा बीज कैसे पेड़ बना?", "why", "original", "a seed needs soil, water, sunlight and patience"),
    ("इंद्रधनुष में सात रंग क्यों?", "why", "original", "sunlight passes through raindrops and splits into colours"),
    ("मधुमक्खी शहद कैसे बनाती है?", "why", "original", "bees visit flowers and work as a team"),
    ("दांतू दांत और मीठे कीटाणु", "habit", "original", "brushing twice makes the sugar germs run away, funny and not scary"),
    ("खिलौने बाँटने वाला भालू", "habit", "original", "sharing makes play twice as much fun"),
    ("सब्ज़ी वाले सुपरहीरो", "habit", "original", "carrot and spinach give energy for play, no junk-food shaming"),
    ("जादुई शब्द: कृपया और धन्यवाद", "habit", "original", "polite words open every door with a smile"),
    ("नन्हा हाथी और खोई हुई मम्मी", "adventure", "original", "friends help the baby elephant follow footprints home"),
    ("छोटा बादल जो बरसना चाहता था", "adventure", "original", "the little cloud grows by gathering friends and rains on a dry field"),
    ("पतंग जो आसमान तक गई", "adventure", "original", "a kite meets birds and comes back safely to the child"),
    ("तारों को गिनता नन्हा उल्लू", "bedtime", "original", "the owl counts stars slowly until everyone is sleepy"),
    ("चाँद मामा की लोरी", "bedtime", "original", "the moon sings softly to all the sleepy animals"),
    ("नींद वाली नाव", "bedtime", "original", "a small boat floats on a calm river of dreams"),
    ("गिलहरी और बादाम का पेड़", "clever", "original", "the squirrel plants a nut and the whole forest gets a tree"),
    ("मोर क्यों नाचता है?", "why", "original", "the peacock dances when rain clouds come"),
    ("जुगनू की नन्ही रोशनी", "bedtime", "original", "a firefly learns a small light can guide friends home"),
    ("मछली रानी का जन्मदिन", "adventure", "original", "underwater friends plan a surprise party"),
]


def _norm(s: str) -> str:
    return re.sub(r"[^\wऀ-ॿ]+", "", str(s).lower())


def history() -> list[dict]:
    if kc.HISTORY.exists():
        try:
            return json.loads(kc.HISTORY.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
    return []


def remember(entry: dict) -> None:
    items = history()
    items.append({**entry, "time": time.strftime("%Y-%m-%d %H:%M")})
    kc.HISTORY.parent.mkdir(parents=True, exist_ok=True)
    kc.HISTORY.write_text(json.dumps(items[-500:], ensure_ascii=False, indent=1), encoding="utf-8")


def used() -> set[str]:
    return {_norm(h.get("topic", "")) for h in history()}


def _file_topics() -> list[tuple[str, str]]:
    out = []
    if kc.TOPICS.exists():
        for raw in kc.TOPICS.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            idea, _, fmt = line.partition("|")
            fmt = fmt.strip().lower()
            out.append((idea.strip(), fmt if fmt in FORMATS else ""))
    return out


def stock(cfg: dict | None = None) -> dict:
    u = used()
    return {"file": sum(_norm(t) not in u for t, _ in _file_topics()),
            "bank": sum(_norm(b[0]) not in u for b in BANK)}


def _last_formats(n: int = 2) -> list[str]:
    return [h.get("format", "") for h in history()[-n:]]


def pick(cfg: dict, log=print, avoid_format: bool = True) -> dict:
    """Next story idea: {"topic", "format", "source", "note"}. Rotates formats so videos never feel templated."""
    u = used()
    allowed = [f for f in cfg.get("channel", {}).get("formats", list(FORMATS)) if f in FORMATS] or list(FORMATS)
    only = allowed[0] if len(allowed) == 1 else None  # the dashboard asked for one format
    for idea, fmt in _file_topics():
        if _norm(idea) not in u and not (only and fmt and fmt != only):
            log(f"Kids topic from kids/topics.txt: {idea}")
            return {"topic": idea, "format": only or fmt or _rotate(allowed), "source": "your list", "note": ""}
    recent = _last_formats() if avoid_format else []
    fresh = [b for b in BANK if _norm(b[0]) not in u and b[1] in allowed]
    pool = [b for b in fresh if b[1] not in recent] or fresh
    if pool:
        b = random.choice(pool)
        log(f"Kids topic from the story bank: {b[0]} ({b[2]})")
        return {"topic": b[0], "format": b[1], "source": b[2], "note": b[3]}
    return _ai_idea(cfg, allowed, u, log)


def _rotate(allowed: list[str]) -> str:
    recent = _last_formats()
    options = [f for f in allowed if f not in recent] or allowed
    return random.choice(options)


IDEA_SYS = ("You suggest ORIGINAL short story ideas for a Hindi YouTube channel for children aged 3 to 12. "
            "Ideas must be kind, safe, funny or wonder-filled, never scary, and never use well-known cartoon "
            "characters. Answer JSON: {\"ideas\": [{\"topic\": \"Hindi title\", \"format\": \"one of the formats\", "
            "\"note\": \"one line on the gentle lesson\"}]}")


def _ai_idea(cfg: dict, allowed: list[str], u: set[str], log=print) -> dict:
    from .. import llm
    fmt = _rotate(allowed)
    past = [h.get("topic", "") for h in history()[-40:]]
    user = (f"Formats: {', '.join(allowed)}. Give 8 ideas, at least 3 in the '{fmt}' format "
            f"({FORMATS[fmt]}). Do not repeat these: {past}")
    try:
        data, _, _ = llm.generate(cfg, IDEA_SYS, user, want_json=True, log=log, role="check")
        for it in (data or {}).get("ideas") or []:
            if isinstance(it, dict) and it.get("topic") and _norm(it["topic"]) not in u:
                f = it.get("format") if it.get("format") in FORMATS else fmt
                log(f"Kids topic from AI ideas: {it['topic']}")
                return {"topic": str(it["topic"]), "format": f, "source": "original", "note": str(it.get("note", ""))}
    except Exception as e:  # noqa: BLE001
        log(f"  ! AI ideas failed: {str(e)[:160]}")
    b = random.choice(BANK)  # every bank story used: retell one in a new way rather than stop
    log(f"Kids topic (retold in a new way): {b[0]}")
    return {"topic": b[0], "format": b[1], "source": b[2], "note": b[3] + "; tell it in a fresh new way"}
