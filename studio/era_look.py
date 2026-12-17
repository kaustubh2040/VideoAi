"""v5.0 Period-correct look (History, H9) and one fixed look per person (H8).

Image models dress every Indian warrior in the same generic armour and put every camp in a tent field.
This adds a short, era-specific line about clothing, arms and buildings to each picture prompt, picked
from the plan's "period" (and the narration), and repeats each named person's fixed look whenever that
person is named in the scene, with a seed of their own so the same face comes back.
"""
from __future__ import annotations

import hashlib
import re

# (key, match on the period/narration, English line added to the prompt)
ERAS = [
    ("maratha", r"maratha|shivaji|sambhaji|peshwa|bajirao|मराठा|शिवाजी|संभाजी|पेशवा|बाजीराव|मावळ|मावले|swarajya|स्वराज्य",
     "17th-18th century Maratha dress: cotton angarakha or knee-length tunic, dhoti or tight trousers, cloth "
     "pagadi turban (Maratha style, often saffron, white or maroon), cummerbund sash, light cotton or quilted "
     "armour at most, curved talwar or pata sword, round dhal shield, spears; Deccan basalt forts with bastions, "
     "wooden wadas with carved pillars and inner courtyards"),
    ("mughal", r"mughal|akbar|aurangzeb|shah jahan|jahangir|babur|humayun|shaista|मुग़ल|मुगल|अकबर|औरंगज़ेब|औरंगजेब|"
     r"शाहजहाँ|जहाँगीर|बाबर|हुमायूँ|शाइस्ता",
     "Mughal dress: long jama tied at the side, patka sash, small turban with jewelled sarpech, pyjama trousers, "
     "mail-and-plate armour (char-aina) only for soldiers in battle; red sandstone and white marble buildings, "
     "cusped arches, jharokha balconies, Persian carpets, tents only for an army on the march"),
    ("rajput", r"rajput|mewar|marwar|prithviraj|pratap|chittor|राजपूत|मेवाड़|मारवाड़|पृथ्वीराज|प्रताप|चित्तौड़",
     "Rajput dress: angarakha, colourful safa turban, moustache, leheriya or bandhani cloth, talwar and dhal; "
     "sandstone hill forts, carved jharokhas, stepwells"),
    ("sultanate", r"sultanate|khilji|tughlaq|lodi|alauddin|सल्तनत|ख़िलजी|खिलजी|तुग़लक|तुगलक|लोदी|अलाउद्दीन",
     "Delhi Sultanate dress: long robes, turbans, chain mail for soldiers; rubble-stone forts and early "
     "Indo-Islamic arches and domes"),
    ("vijayanagara", r"vijayanagar|hampi|krishnadeva|विजयनगर|हम्पी|कृष्णदेव",
     "Vijayanagara dress: tall kulayi cap for nobles, dhoti, bare-chested soldiers with shields; granite "
     "temples with carved pillars and gopurams, boulder landscape"),
    ("british", r"british|east india company|1857|raj\b|viceroy|अंग्रेज़|अंग्रेज|ब्रिटिश|कंपनी|वायसराय|गांधी|gandhi|"
     r"bhagat singh|भगत सिंह|azad|आज़ाद|subhas|सुभाष",
     "British India dress matching the year: Indian men in dhoti or kurta-pyjama with a cap or turban, "
     "Europeans in period uniforms or suits; colonial brick buildings, railway, telegraph only after 1850s"),
    ("ancient", r"maurya|ashoka|chandragupta|gupta|kalinga|nalanda|मौर्य|अशोक|चंद्रगुप्त|गुप्त|कलिंग|नालंदा|"
     r"vedic|वैदिक|harappa|हड़प्पा|indus|सिंधु",
     "Ancient Indian dress: draped unstitched cloth (antariya and uttariya), simple turbans or bare heads, "
     "jewellery of beads and gold; brick and timber buildings, stupas, no medieval domes or arches"),
]


def era_line(plan: dict, narration: str = "") -> str:
    text = f"{plan.get('period', '')} {plan.get('title', '')} {plan.get('title_en', '')}".lower()
    for _key, pat, line in ERAS:
        if re.search(pat, text):
            return line
    text2 = narration.lower()
    for _key, pat, line in ERAS:
        if re.search(pat, text2):
            return line
    return ""


def era_key(plan: dict) -> str:
    text = f"{plan.get('period', '')} {plan.get('title', '')} {plan.get('title_en', '')}".lower()
    return next((k for k, pat, _ in ERAS if re.search(pat, text)), "")


def _name_in(name: str, narration: str) -> bool:
    name = str(name or "").strip()
    if not name:
        return False
    if name in narration:
        return True
    first = name.split()[0]
    return len(first) >= 3 and re.search(rf"(^|[\s,.।!?'\"]){re.escape(first)}", narration) is not None


def people_in(plan: dict, scene: dict) -> list[dict]:
    """The plan's named people (name in the script language + fixed English look) heard in this scene."""
    out = []
    for p in plan.get("people") or []:
        if isinstance(p, dict) and p.get("look") and _name_in(p.get("name", ""), scene.get("narration", "")):
            out.append(p)
    return out[:2]


def person_seed(look: str) -> int:
    return int(hashlib.sha1(str(look).encode("utf-8")).hexdigest()[:8], 16) % (2**31 - 1) or 1


# v5.0 H12: a light colour look per era, added after the edit template's grade. Old eras get an aged, warm
# print look; the British period a slightly faded one. Gentle on purpose: faces must still look natural.
ERA_GRADES = {
    "ancient": "colorchannelmixer=rr=0.92:rg=0.08:gr=0.06:gg=0.88:gb=0.06:br=0.06:bg=0.12:bb=0.78,eq=saturation=0.9",
    "sultanate": "colorchannelmixer=rr=0.94:rg=0.06:gr=0.05:gg=0.9:gb=0.05:br=0.05:bg=0.1:bb=0.82,eq=saturation=0.92",
    "vijayanagara": "colorchannelmixer=rr=0.94:rg=0.06:gr=0.05:gg=0.9:gb=0.05:br=0.05:bg=0.1:bb=0.82,eq=saturation=0.92",
    "maratha": "colorbalance=rm=0.03:gm=0.01:bm=-0.04",
    "mughal": "colorbalance=rm=0.03:gm=0.01:bm=-0.04",
    "rajput": "colorbalance=rm=0.03:gm=0.01:bm=-0.04",
    "british": "eq=saturation=0.9:contrast=1.03,colorbalance=rh=0.02:bh=-0.02",
}
OLD_ERAS = {"ancient", "sultanate", "vijayanagara"}


def era_grade(plan: dict) -> str:
    return ERA_GRADES.get(era_key(plan), "")
