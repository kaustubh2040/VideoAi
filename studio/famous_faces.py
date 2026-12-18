"""v5.2 Famous faces: a well-known historical person looks like their known portraits, in every video.

Before, the script writer invented a look for each person ("a man with a beard and a turban"), so Chhatrapati
Shivaji Maharaj could look like anyone. Now:

1. A registry of well-known Indian historical figures gives each one a fixed English look taken from their
   known portraits, photos or (where no portrait exists) the standard traditional depiction.
2. That look replaces the invented one in the plan, so every picture prompt uses it.
3. A face library gives each person one portrait image that is sent to the picture model as a reference
   (Cloudflare FLUX.2 takes reference images), so the same recognisable face comes back in every video:
     a) a picture YOU put in the faces folder (e.g. faces/shivaji.jpg) is always used first;
     b) otherwise a public-domain portrait from Wikimedia Commons (old paintings, pre-1950 photos);
     c) otherwise one portrait made once from the fixed look and kept for every later video.
   The faces folder is kept outside the app (see studio/user_data.py), so new zips keep it.
"""
from __future__ import annotations

import io
import json
import re
from pathlib import Path

from . import user_data

# key: (aliases, English name, look, source, Commons search)
# source: "portrait" (period paintings), "painting" (later paintings), "photo" (real photographs), "tradition" (no portrait from life
# survives; the standard depiction in statues and paintings is used so viewers recognise the person).
REGISTRY: dict[str, dict] = {
    "shivaji": {
        "aliases": ["shivaji", "shivaji maharaj", "chhatrapati shivaji", "शिवाजी", "शिवाजी महाराज", "छत्रपति शिवाजी",
                    "शिवराय", "शिवबा"],
        "name_en": "Chhatrapati Shivaji Maharaj",
        "look": ("Chhatrapati Shivaji Maharaj as in his 17th-century portraits: lean face, sharp aquiline nose, "
                 "large bright eyes, neat pointed beard and upturned moustache, tall Maratha jire-top pagadi "
                 "turban with a pearl string (tura) and jewelled sarpech, a pearl bhikbali earring, long "
                 "white or saffron angarakha with a cummerbund, pearl necklace, sword (Bhavani talwar) at the side"),
        "source": "portrait", "commons": "Shivaji portrait painting",
    },
    "sambhaji": {
        "aliases": ["sambhaji", "sambhaji maharaj", "संभाजी", "संभाजी महाराज", "शंभूराजे", "शंभुराजे"],
        "name_en": "Chhatrapati Sambhaji Maharaj",
        "look": ("Chhatrapati Sambhaji Maharaj as in traditional Maratha portraits: young man, broad strong face, "
                 "thick moustache and short dark beard, Maratha pagadi turban with pearl tura and sarpech, pearl "
                 "earrings, royal angarakha with cummerbund, sword"),
        "source": "tradition", "commons": "Sambhaji portrait painting",
    },
    "jijabai": {
        "aliases": ["jijabai", "jijamata", "jija bai", "जिजाबाई", "जिजामाता", "जिजाऊ"],
        "name_en": "Rajmata Jijabai",
        "look": ("Rajmata Jijabai as traditionally shown: dignified middle-aged Maratha woman, calm strong face, "
                 "red kumkum on the forehead, nine-yard nauvari saree with the pallu over her head, gold nath "
                 "nose ring and simple gold jewellery"),
        "source": "tradition", "commons": "",
    },
    "tanaji": {
        "aliases": ["tanaji", "tanaji malusare", "तानाजी", "तानाजी मालुसरे"],
        "name_en": "Tanaji Malusare",
        "look": ("Tanaji Malusare as traditionally shown: strong, broad-shouldered Maratha warrior in his forties, "
                 "thick curled moustache, no beard, Maratha pagadi turban, cotton angarakha with cummerbund, "
                 "round dhal shield and talwar"),
        "source": "tradition", "commons": "",
    },
    "bajirao": {
        "aliases": ["bajirao", "baji rao", "peshwa bajirao", "बाजीराव", "पेशवा बाजीराव"],
        "name_en": "Peshwa Bajirao I",
        "look": ("Peshwa Bajirao I as in his portraits: young man with a round face, thick black moustache, no "
                 "beard, vertical tilak on the forehead, Peshwa-style pagadi turban with a pearl tura, white "
                 "angarakha, pearl necklaces, sword"),
        "source": "portrait", "commons": "Bajirao I portrait",
    },
    "ahilyabai": {
        "aliases": ["ahilyabai", "ahilya bai", "ahilyabai holkar", "अहिल्याबाई", "अहिल्याबाई होलकर"],
        "name_en": "Ahilyabai Holkar",
        "look": ("Ahilyabai Holkar as in her portraits: elderly woman with a calm, kind face, plain white saree "
                 "with the pallu over her head, no jewellery, often holding a small Shiva linga"),
        "source": "portrait", "commons": "Ahilyabai Holkar portrait",
    },
    "lakshmibai": {
        "aliases": ["lakshmibai", "laxmibai", "rani of jhansi", "jhansi ki rani", "लक्ष्मीबाई", "झांसी की रानी",
                    "रानी लक्ष्मीबाई"],
        "name_en": "Rani Lakshmibai of Jhansi",
        "look": ("Rani Lakshmibai of Jhansi as in her portraits: young woman in her late twenties, round face, "
                 "determined eyes, small bindi, Maratha-style turban (pheta) over tied hair in battle, nauvari "
                 "saree tucked for riding, pearl necklace, sword in hand"),
        "source": "portrait", "commons": "Rani of Jhansi portrait",
    },
    "pratap": {
        "aliases": ["maharana pratap", "rana pratap", "महाराणा प्रताप", "राणा प्रताप"],
        "name_en": "Maharana Pratap",
        "look": ("Maharana Pratap as in his portraits: tall, powerful Rajput king, thick moustache with curled "
                 "ends and side whiskers, Mewar-style turban with a plume, chain-mail armour over an angarakha, "
                 "long spear (bhala) and sword"),
        "source": "portrait", "commons": "Maharana Pratap painting",
    },
    "prithviraj": {
        "aliases": ["prithviraj", "prithviraj chauhan", "पृथ्वीराज", "पृथ्वीराज चौहान"],
        "name_en": "Prithviraj Chauhan",
        "look": ("Prithviraj Chauhan as traditionally shown: young Rajput king, thick moustache, no beard, "
                 "jewelled Rajput turban, chain-mail armour, bow and sword"),
        "source": "tradition", "commons": "",
    },
    "razia": {
        "aliases": ["razia sultan", "razia sultana", "raziya", "razia", "रज़िया सुल्तान", "रजिया सुल्तान", "रज़िया",
                    "रजिया"],
        "name_en": "Razia Sultan",
        "look": ("Razia Sultan as in later paintings of the Delhi Sultanate: young woman ruler with a firm, calm face, "
                 "a Turkic-style cap or small turban over a veil, long tunic (qaba) and cloak like a man's court dress, "
                 "a sword at the belt, no heavy jewellery"),
        "source": "painting", "commons": "Razia Sultan painting",
    },
    "alauddin": {
        "aliases": ["alauddin khilji", "alauddin khalji", "allauddin khilji", "अलाउद्दीन खिलजी", "अलाउद्दीन ख़िलजी",
                    "अलाउद्दीन"],
        "name_en": "Alauddin Khalji",
        "look": ("Sultan Alauddin Khalji as in later paintings: middle-aged ruler with a full dark beard and "
                 "moustache, Sultanate turban with a jewel, long robe (qaba) with a belt, a sword"),
        "source": "painting", "commons": "Alauddin Khalji painting",
    },
    "akbar": {
        "aliases": ["akbar", "अकबर"],
        "name_en": "Emperor Akbar",
        "look": ("Emperor Akbar as in Mughal miniatures: moustache only and clean-shaven chin, oval face, "
                 "small tight Mughal turban with a jewelled sarpech and plume, long white or pale jama tied at "
                 "the side, patka sash, pearl necklaces"),
        "source": "portrait", "commons": "Akbar Mughal miniature portrait",
    },
    "jahangir": {
        "aliases": ["jahangir", "जहाँगीर", "जहांगीर"],
        "name_en": "Emperor Jahangir",
        "look": ("Emperor Jahangir as in Mughal miniatures: moustache, clean-shaven chin, heavy-lidded eyes, "
                 "jewelled turban with a plume, rich jama, large pearls and an emerald pendant"),
        "source": "portrait", "commons": "Jahangir Mughal miniature portrait",
    },
    "shahjahan": {
        "aliases": ["shah jahan", "shahjahan", "शाहजहाँ", "शाहजहां"],
        "name_en": "Emperor Shah Jahan",
        "look": ("Emperor Shah Jahan as in Mughal miniatures: full dark beard and moustache, jewelled turban with "
                 "a plume and sarpech, rich jama, ropes of pearls, a golden halo in court paintings"),
        "source": "portrait", "commons": "Shah Jahan Mughal portrait",
    },
    "aurangzeb": {
        "aliases": ["aurangzeb", "alamgir", "औरंगज़ेब", "औरंगजेब", "आलमगीर"],
        "name_en": "Emperor Aurangzeb",
        "look": ("Emperor Aurangzeb as in Mughal portraits: long beard (dark when young, white in old age), "
                 "thin face, plain white turban with a small sarpech, simple pale jama, prayer beads"),
        "source": "portrait", "commons": "Aurangzeb portrait miniature",
    },
    "babur": {
        "aliases": ["babur", "babar", "बाबर"],
        "name_en": "Emperor Babur",
        "look": ("Emperor Babur as in Mughal miniatures: Central Asian features, short dark beard and moustache, "
                 "Timurid turban, long coat, sword"),
        "source": "portrait", "commons": "Babur Mughal miniature",
    },
    "humayun": {
        "aliases": ["humayun", "हुमायूँ", "हुमायूं"],
        "name_en": "Emperor Humayun",
        "look": ("Emperor Humayun as in Mughal miniatures: short dark beard and moustache, Taj-i-Izzat style "
                 "tall turban, long jama and sash"),
        "source": "portrait", "commons": "Humayun Mughal miniature",
    },
    "tipu": {
        "aliases": ["tipu sultan", "tipu", "टीपू सुल्तान", "टीपू"],
        "name_en": "Tipu Sultan",
        "look": ("Tipu Sultan as in his portraits: round full face, thin moustache, clean-shaven chin, large "
                 "jewelled turban, green or white jama with tiger-stripe patterns, sword with a tiger hilt"),
        "source": "portrait", "commons": "Tipu Sultan portrait",
    },
    "ranjit": {
        "aliases": ["ranjit singh", "maharaja ranjit singh", "रणजीत सिंह", "महाराजा रणजीत सिंह"],
        "name_en": "Maharaja Ranjit Singh",
        "look": ("Maharaja Ranjit Singh as in his portraits: small man, long white beard, blind in the left eye "
                 "with pockmarked skin, simple white Sikh turban, plain white robes, often seated"),
        "source": "portrait", "commons": "Ranjit Singh portrait",
    },
    "krishnadevaraya": {
        "aliases": ["krishnadevaraya", "krishna deva raya", "कृष्णदेवराय", "कृष्णदेव राय"],
        "name_en": "Krishnadevaraya",
        "look": ("Krishnadevaraya as in his Tirumala statue: tall conical kulayi cap, moustache, dhoti, bare "
                 "chest with necklaces and armlets, hands folded"),
        "source": "portrait", "commons": "",
    },
    "ashoka": {
        "aliases": ["ashoka", "samrat ashok", "अशोक", "सम्राट अशोक"],
        "name_en": "Emperor Ashoka",
        "look": ("Emperor Ashoka as in early Indian reliefs: draped unstitched cloth (antariya, uttariya), large "
                 "cloth turban with a front knot, heavy earrings and necklaces, moustache, no beard"),
        "source": "tradition", "commons": "",
    },
    "chandragupta": {
        "aliases": ["chandragupta maurya", "चंद्रगुप्त मौर्य", "चन्द्रगुप्त"],
        "name_en": "Chandragupta Maurya",
        "look": ("Chandragupta Maurya as traditionally shown: young king, moustache, no beard, draped "
                 "unstitched cloth, cloth turban with a front knot, gold ornaments"),
        "source": "tradition", "commons": "",
    },
    "tilak": {
        "aliases": ["lokmanya tilak", "bal gangadhar tilak", "लोकमान्य तिलक", "बाल गंगाधर तिलक", "लोकमान्य"],
        "name_en": "Lokmanya Bal Gangadhar Tilak",
        "look": ("Lokmanya Tilak as in his photographs: older man, white walrus moustache, no beard, red Puneri "
                 "pagadi, white uparna shawl over a long coat, stern eyes"),
        "source": "photo", "commons": "Bal Gangadhar Tilak photograph",
    },
    "gandhi": {
        "aliases": ["mahatma gandhi", "gandhiji", "bapu", "महात्मा गांधी", "गांधीजी", "गाँधीजी", "बापू"],
        "name_en": "Mahatma Gandhi",
        "look": ("Mahatma Gandhi as in his photographs: thin older man, bald head, round wire-rimmed spectacles, "
                 "small grey moustache, white khadi dhoti and shawl, walking stick"),
        "source": "photo", "commons": "Mahatma Gandhi photograph",
    },
    "bhagatsingh": {
        "aliases": ["bhagat singh", "भगत सिंह"],
        "name_en": "Bhagat Singh",
        "look": ("Bhagat Singh as in his 1929 photograph: young man in his early twenties, thin moustache, "
                 "clean-shaven chin, felt hat tilted to one side, white shirt and coat, calm steady eyes"),
        "source": "photo", "commons": "Bhagat Singh 1929 photograph",
    },
    "azad": {
        "aliases": ["chandrashekhar azad", "chandra shekhar azad", "चंद्रशेखर आज़ाद", "चंद्रशेखर आजाद"],
        "name_en": "Chandrashekhar Azad",
        "look": ("Chandrashekhar Azad as in his photograph: young man with a thick twirled moustache, bare chest "
                 "with a sacred thread, dhoti, hand on his moustache, short hair"),
        "source": "photo", "commons": "Chandrashekhar Azad photograph",
    },
    "bose": {
        "aliases": ["subhas chandra bose", "netaji", "subhash chandra bose", "सुभाष चंद्र बोस", "नेताजी"],
        "name_en": "Netaji Subhas Chandra Bose",
        "look": ("Netaji Subhas Chandra Bose as in his photographs: round face, clean-shaven, round spectacles, "
                 "Indian National Army uniform with a peaked military cap"),
        "source": "photo", "commons": "Subhas Chandra Bose photograph",
    },
    "patel": {
        "aliases": ["sardar patel", "vallabhbhai patel", "सरदार पटेल", "वल्लभभाई पटेल"],
        "name_en": "Sardar Vallabhbhai Patel",
        "look": ("Sardar Patel as in his photographs: older man, clean-shaven stern face, very short grey hair, "
                 "white khadi dhoti-kurta and a shawl"),
        "source": "photo", "commons": "Vallabhbhai Patel photograph",
    },
    "ambedkar": {
        "aliases": ["ambedkar", "babasaheb", "dr ambedkar", "आंबेडकर", "अंबेडकर", "बाबासाहेब"],
        "name_en": "Dr B. R. Ambedkar",
        "look": ("Dr B. R. Ambedkar as in his photographs: clean-shaven, round face, short neat hair, round "
                 "spectacles, dark three-piece suit and tie"),
        "source": "photo", "commons": "B. R. Ambedkar photograph",
    },
    "vivekananda": {
        "aliases": ["vivekananda", "swami vivekananda", "विवेकानंद", "स्वामी विवेकानंद"],
        "name_en": "Swami Vivekananda",
        "look": ("Swami Vivekananda as in his 1893 photographs: young man, clean-shaven, large deep eyes, "
                 "saffron turban, saffron robe, arms folded"),
        "source": "photo", "commons": "Swami Vivekananda 1893 photograph",
    },
    "nehru": {
        "aliases": ["nehru", "jawaharlal nehru", "नेहरू", "जवाहरलाल नेहरू"],
        "name_en": "Jawaharlal Nehru",
        "look": ("Jawaharlal Nehru as in his photographs: clean-shaven, white Gandhi cap, long achkan coat with a "
                 "rose in the buttonhole"),
        "source": "photo", "commons": "Jawaharlal Nehru photograph",
    },
    "birsa": {
        "aliases": ["birsa munda", "बिरसा मुंडा"],
        "name_en": "Birsa Munda",
        "look": ("Birsa Munda as in his only photograph: young tribal leader, lean face, simple cloth turban, "
                 "white cloth wrapped over the body"),
        "source": "photo", "commons": "Birsa Munda photograph",
    },
}


def enabled(cfg: dict) -> bool:
    return bool((cfg.get("images") or {}).get("famous_faces", True))


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "").lower()).strip()


def _hit(alias: str, text: str) -> bool:
    a = _norm(alias)
    if not a:
        return False
    if re.fullmatch(r"[a-z .]+", a):
        return re.search(rf"\b{re.escape(a)}\b", text) is not None
    return re.search(rf"(^|[\s,.।!?'\"(]){re.escape(a)}", text) is not None


def find(name: str) -> str | None:
    """The registry key for a name (any script), or None."""
    text = _norm(name)
    best, best_len = None, 0
    for key, e in REGISTRY.items():
        for a in e["aliases"]:
            if len(a) > best_len and _hit(a, text):
                best, best_len = key, len(a)
    return best


def mentioned(text: str) -> list[str]:
    """Registry keys mentioned in a text, first mention first."""
    t = _norm(text)
    found = []
    for key, e in REGISTRY.items():
        pos = [t.find(_norm(a)) for a in e["aliases"] if _hit(a, t)]
        if pos:
            found.append((min(pos), key))
    return [k for _, k in sorted(found)]


HONORIFIC_AFTER = {"महाराज", "जी", "साहब", "साहिब", "बादशाह", "सुल्तान", "पेशवा", "राजे"}


def spoken(text: str) -> list[tuple[str, str]]:
    """v5.2: famous people named in a narration, as (registry key, the words exactly as spoken),
    first mention first. Used for the character-intro card, so the card shows the spoken name."""
    raw = str(text or "")
    t = _norm(raw)
    out = []
    for key in mentioned(raw):
        best = ""
        for a in REGISTRY[key]["aliases"]:
            if _hit(a, t) and len(a) > len(best) and not re.fullmatch(r"[a-z .]+", _norm(a)):
                best = a
        if not best:
            continue
        m = re.search(re.escape(best), raw, re.I)
        if not m:
            continue
        surface = raw[m.start():m.end()]
        after = raw[m.end():].split()
        if after and after[0].strip(",।.!?") in HONORIFIC_AFTER and not surface.endswith(after[0].strip(",।.!?")):
            surface += " " + after[0].strip(",।.!?")
        out.append((key, surface))
    return out


def apply(plan: dict, log=print) -> dict:
    """Give every famous person in the plan their known look. Safe to run twice."""
    people = [dict(p) for p in plan.get("people") or [] if isinstance(p, dict)]
    seen = set()
    for p in people:
        key = find(p.get("name_en", "")) or find(p.get("name", ""))
        if key and key not in seen:
            e = REGISTRY[key]
            if p.get("look") != e["look"]:
                log(f"  famous face: {e['name_en']} gets the look from their {e['source']}s")
            p.update({"look": e["look"], "name_en": e["name_en"], "famous": key})
            seen.add(key)
    # a famous person who is named in the script but missing from people[]
    narration = " ".join(str(s.get("narration", "")) for s in plan.get("scenes") or [])
    for key in mentioned(narration):
        if key in seen or len(people) >= 4:
            continue
        e = REGISTRY[key]
        name = next((a for a in e["aliases"] if _hit(a, _norm(narration)) and not re.fullmatch(r"[a-z .]+", a)), None)
        name = name or next((a for a in e["aliases"] if _hit(a, _norm(narration))), e["name_en"])
        people.append({"name": name, "name_en": e["name_en"], "look": e["look"], "famous": key})
        seen.add(key)
    plan["people"] = people
    # the main character, when the story is about a famous person
    title = f"{plan.get('title_en', '')} {plan.get('title', '')} {plan.get('character_sheet', '')}"
    main = next(iter(mentioned(title)), None)
    if main and plan.get("character_sheet"):
        look = REGISTRY[main]["look"]
        if plan["character_sheet"] != look:
            plan["character_sheet"] = look
            plan["main_famous"] = main
    return plan


def faces_dir() -> Path:
    d = user_data.folder("faces")
    readme = d / "README.txt"
    if not readme.exists():
        try:
            readme.write_text(
                "Put one clear portrait per person here to fix how they look in every video.\n"
                "Name the file with the person's key, for example shivaji.jpg or lakshmibai.png.\n"
                "Use only pictures you are allowed to use (your own, public domain, or licensed).\n"
                "Keys: " + ", ".join(sorted(REGISTRY)) + "\n"
                "The 'auto' folder holds portraits the studio found or made; delete one to get a new one.\n",
                encoding="utf-8")
        except OSError:
            pass
    return d


def _user_file(key: str) -> Path | None:
    d = faces_dir()
    for ext in ("jpg", "jpeg", "png", "webp"):
        p = d / f"{key}.{ext}"
        if p.exists():
            return p
    return None


def _public_domain(short: str) -> bool:
    s = (short or "").strip().lower()
    return s.startswith(("public domain", "pd", "cc0", "cc zero", "no restrictions"))


def _from_commons(e: dict, out: Path, log=print) -> bool:
    if not e.get("commons"):
        return False
    from . import archival
    import requests
    from PIL import Image
    words = [w for w in re.findall(r"[a-z]+", e["name_en"].lower()) if len(w) > 3]
    for r in archival.search(e["commons"], limit=10):
        if not _public_domain(r.get("license", "")) or r.get("mime") not in ("image/jpeg", "image/png"):
            continue
        if min(r.get("width") or 0, r.get("height") or 0) < 300 or not r.get("url"):
            continue
        if words and not any(w in r.get("title", "").lower() for w in words):
            continue
        data = requests.get(r["url"], headers=archival.HEADERS, timeout=60)
        data.raise_for_status()
        im = Image.open(io.BytesIO(data.content)).convert("RGB")
        im.thumbnail((768, 768))
        out.parent.mkdir(parents=True, exist_ok=True)
        im.save(out, "PNG")
        out.with_suffix(".json").write_text(json.dumps({k: r.get(k) for k in ("title", "license", "author", "page")},
                                                       ensure_ascii=False), encoding="utf-8")
        log(f"  famous face: public-domain portrait '{r['title'][:60]}' for {e['name_en']}")
        return True
    return False


def portrait(cfg: dict, key: str, log=print, mock: bool = False) -> Path | None:
    """The reference portrait for a famous person: yours, then a public-domain one, then one made once."""
    e = REGISTRY.get(key)
    if not e or not enabled(cfg):
        return None
    mine = _user_file(key)
    if mine:
        return mine
    if mock:
        return None  # a test run never writes to the kept face library
    out = faces_dir() / "auto" / f"{key}.png"
    if out.exists():
        return out
    if cfg.get("archival", {}).get("enabled", True):
        try:
            if _from_commons(e, out, log):
                return out
        except Exception as exc:  # the library is a bonus: never stop a video
            log(f"  ! famous face portrait search skipped: {str(exc)[:120]}")
    try:
        from . import images
        out.parent.mkdir(parents=True, exist_ok=True)
        meta = images.generate(cfg, "Realistic historical portrait, chest-up, facing camera, evenly lit, plain "
                               f"dark background: {e['look']}. Style: {cfg['channel'].get('visual_style', '')}. "
                               "No text.", out, log=log)
        if out.exists() and meta.get("provider") not in ("best-effort",):
            out.with_suffix(".json").write_text(json.dumps({"made_from": "look", "provider": meta.get("provider")}),
                                                encoding="utf-8")
            return out
    except Exception as exc:
        log(f"  ! famous face portrait skipped: {str(exc)[:120]}")
    return out if out.exists() else None
