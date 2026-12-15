"""Story ideas for the young adult section: stories/topics.txt first, then a bank of original premises from many
different places, then fresh AI ideas. Every premise here is original (no film, series, book or game plots)."""
from __future__ import annotations

import json
import random
import re
import time

from . import config as sc

GENRES = {
    "adventure": "a bold journey with real danger, a clever escape and a reward worth it",
    "mystery": "a strange event, fair clues the viewer can catch, and a reveal that makes them rewatch",
    "survival": "one person against nature (snow, sea, desert, jungle), surviving by wits, not luck",
    "thriller": "a race against time with rising tension and a smart last-second turn, no gore",
    "sci-fi": "a near-future or space idea with one simple rule and a twist on that rule",
    "folklore": "an Indian village legend retold for today, eerie but not gory, with a human twist",
    "heist": "a clever plan to take back something that was stolen, with a twist on who fooled whom",
    "emotional": "a small, real moment between people that hits hard, with a surprising, warm ending",
}

SETTINGS = [
    "a snowed-in pass in Ladakh", "the Thar desert near Jaisalmer at night", "the Sundarbans mangroves",
    "Kerala backwaters in the monsoon", "a crowded Mumbai local train at midnight", "an old haveli in Jaipur",
    "a tea estate in Darjeeling in fog", "the Andaman sea", "a hill train in Shimla", "a Varanasi ghat before dawn",
    "a Bengaluru tech office after hours", "a fishing village in Goa in a storm", "a Meghalaya living-root bridge",
    "a dhaba on a Himalayan highway", "a space station above India", "a small-town cyber café in Bihar",
    "the Rann of Kutch on a full-moon night", "an abandoned fort in Madhya Pradesh", "a Delhi metro stuck in a tunnel",
    "a Kolkata tram depot", "a Hyderabad old-city market", "a lighthouse on the Konkan coast",
    "a Spiti valley village", "a train across Siberia", "a research ship near Antarctica", "the streets of Tokyo",
]

BANK = [
    # (idea, genre, setting)
    ("आख़िरी बस में बैठा वो आदमी सबके नाम जानता था", "mystery", "a snowed-in pass in Ladakh"),
    ("दादाजी का कम्पास जो कभी उत्तर नहीं दिखाता था", "adventure", "the Thar desert near Jaisalmer at night"),
    ("सुंदरबन में आधी रात को चमकती तीन रोशनियाँ", "survival", "the Sundarbans mangroves"),
    ("मेट्रो सुरंग में रुकी, और घड़ियाँ उल्टी चलने लगीं", "sci-fi", "a Delhi metro stuck in a tunnel"),
    ("वो चोरी जिसमें कुछ चुराया ही नहीं गया", "heist", "an old haveli in Jaipur"),
    ("लाइटहाउस का आख़िरी सिग्नल", "thriller", "a lighthouse on the Konkan coast"),
    ("कोहरे के बागान में गायब हुई चाय तोड़ने वाली", "mystery", "a tea estate in Darjeeling in fog"),
    ("स्पेस स्टेशन पर किसी ने खिड़की पर दस्तक दी", "sci-fi", "a space station above India"),
    ("ढाबे पर रोज़ रात आने वाला ट्रक ड्राइवर", "emotional", "a dhaba on a Himalayan highway"),
    ("जड़ों का पुल जो सिर्फ़ सच बोलने वालों को पार करने देता था", "folklore", "a Meghalaya living-root bridge"),
    ("तूफ़ान में फँसी नाव और एक ग़लत रेडियो कॉल", "survival", "a fishing village in Goa in a storm"),
    ("साइबर कैफ़े का वो कंप्यूटर जो कल की ख़बरें दिखाता था", "sci-fi", "a small-town cyber café in Bihar"),
    ("घाट पर मिला एक ख़त, जो 1987 में लिखा गया था", "mystery", "a Varanasi ghat before dawn"),
    ("पूरे चाँद की रात रण में दिखने वाला कारवाँ", "folklore", "the Rann of Kutch on a full-moon night"),
    ("ऑफ़िस में रात 2 बजे लॉगिन हुआ एक बंद अकाउंट", "thriller", "a Bengaluru tech office after hours"),
    ("मानसून में बहकर आई एक बंद तिजोरी", "adventure", "Kerala backwaters in the monsoon"),
    ("पुराने किले की दीवार पर हर साल बदलता नक्शा", "adventure", "an abandoned fort in Madhya Pradesh"),
    ("ट्राम डिपो में खड़ी वो ट्राम जो कभी चलाई नहीं गई", "folklore", "a Kolkata tram depot"),
    ("बाज़ार में ग़लत पते पर पहुँचा एक पार्सल", "heist", "a Hyderabad old-city market"),
    ("शिमला की टॉय ट्रेन में दो अजनबी और एक ही टिकट", "emotional", "a hill train in Shimla"),
    ("स्पीति में बर्फ़ के नीचे दबा एक पुराना रेडियो", "survival", "a Spiti valley village"),
    ("साइबेरिया की ट्रेन में भारतीय लड़की और एक ख़ामोश यात्री", "thriller", "a train across Siberia"),
    ("अंटार्कटिका के जहाज़ पर बर्फ़ में जमा एक संदेश", "sci-fi", "a research ship near Antarctica"),
    ("टोक्यो की गलियों में खोया फ़ोन और माँ के मैसेज", "emotional", "the streets of Tokyo"),
    ("अंडमान के समुद्र में डूबा जहाज़ और उसकी घंटी", "adventure", "the Andaman sea"),
    ("लोकल ट्रेन में छूटा बैग, जिसमें किसी की पूरी ज़िंदगी थी", "mystery", "a crowded Mumbai local train at midnight"),
]


def _norm(s: str) -> str:
    return re.sub(r"[^\wऀ-ॿ]+", "", str(s).lower())


def history() -> list[dict]:
    try:
        return json.loads(sc.HISTORY.read_text(encoding="utf-8")) if sc.HISTORY.exists() else []
    except (OSError, ValueError):
        return []


def remember(entry: dict) -> None:
    items = history() + [{**entry, "time": time.strftime("%Y-%m-%d %H:%M")}]
    sc.HISTORY.parent.mkdir(parents=True, exist_ok=True)
    sc.HISTORY.write_text(json.dumps(items[-500:], ensure_ascii=False, indent=1), encoding="utf-8")


def used() -> set[str]:
    return {_norm(h.get("topic", "")) for h in history()}


def _file_topics() -> list[tuple[str, str]]:
    out = []
    if sc.TOPICS.exists():
        for raw in sc.TOPICS.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if line and not line.startswith("#"):
                idea, _, genre = line.partition("|")
                genre = genre.strip().lower()
                out.append((idea.strip(), genre if genre in GENRES else ""))
    return out


def stock() -> dict:
    u = used()
    return {"file": sum(_norm(t) not in u for t, _ in _file_topics()), "bank": sum(_norm(b[0]) not in u for b in BANK)}


def _recent(key: str, n: int) -> list[str]:
    return [h.get(key, "") for h in history()[-n:]]


def _rotate(allowed: list[str]) -> str:
    options = [g for g in allowed if g not in _recent("genre", 2)] or allowed
    return random.choice(options)


def pick(cfg: dict, log=print) -> dict:
    """Next idea: {"topic", "genre", "setting", "source"}. Genres and places rotate so no two videos look alike."""
    u = used()
    allowed = [g for g in cfg.get("channel", {}).get("genres", list(GENRES)) if g in GENRES] or list(GENRES)
    only = allowed[0] if len(allowed) == 1 else None
    for idea, genre in _file_topics():
        if _norm(idea) not in u and not (only and genre and genre != only):
            log(f"Story idea from stories/topics.txt: {idea}")
            return {"topic": idea, "genre": only or genre or _rotate(allowed), "setting": "", "source": "your list"}
    places = set(_recent("setting", 4))
    fresh = [b for b in BANK if _norm(b[0]) not in u and b[1] in allowed]
    pool = [b for b in fresh if b[1] not in _recent("genre", 2) and b[2] not in places] or fresh
    if pool:
        b = random.choice(pool)
        log(f"Story idea from the bank: {b[0]} ({b[1]})")
        return {"topic": b[0], "genre": b[1], "setting": b[2], "source": "original"}
    return _ai_idea(cfg, allowed, u, log)


IDEA_SYS = ("You invent ORIGINAL short story ideas for a Hindi YouTube Shorts channel watched by 18-24 year-olds in "
            "India. Each idea must be gripping in one line, set somewhere vivid and different (Indian states, cities, "
            "villages, the sea, mountains, space, other countries), and never copy a film, series, book or game. "
            "No gore, no sexual content, no real people or real crimes. Answer JSON: {\"ideas\": [{\"topic\": "
            "\"Hindi one-line premise\", \"genre\": \"one of the genres\", \"setting\": \"English place\"}]}")


def _ai_idea(cfg: dict, allowed: list[str], u: set[str], log=print) -> dict:
    from .. import llm
    genre = _rotate(allowed)
    past = [h.get("topic", "") for h in history()[-40:]]
    user = (f"Genres: {', '.join(allowed)}. Give 8 ideas, at least 3 in '{genre}' ({GENRES[genre]}). "
            f"Places to choose from or go beyond: {random.sample(SETTINGS, 8)}. Do not repeat: {past}")
    try:
        data, _, _ = llm.generate(cfg, IDEA_SYS, user, want_json=True, log=log, role="check")
        for it in (data or {}).get("ideas") or []:
            if isinstance(it, dict) and it.get("topic") and _norm(it["topic"]) not in u:
                g = it.get("genre") if it.get("genre") in GENRES else genre
                log(f"Story idea from AI: {it['topic']}")
                return {"topic": str(it["topic"]), "genre": g, "setting": str(it.get("setting") or ""),
                        "source": "original"}
    except Exception as e:  # noqa: BLE001
        log(f"  ! AI ideas failed: {str(e)[:160]}")
    b = random.choice(BANK)
    log(f"Story idea (told in a new way): {b[0]}")
    return {"topic": b[0] + " (एक नए अंदाज़ में)", "genre": b[1], "setting": random.choice(SETTINGS), "source": "original"}
