"""Rule checks that keep every kids' story safe, kind and within YouTube's kids & family quality principles.

YouTube's low-quality list for "made for kids" (support.google.com/youtube/answer/10774223) gives limited or no
ads, and a channel full of it loses the Partner Program: heavily promotional, encouraging negative behaviour
(dangerous acts, bullying, dishonesty, unhealthy eating), deceptively educational, hard to follow,
sensational or bizarre, and strange use of well-known children's characters. The writer is told these rules;
this module checks the result without any AI call.
"""
from __future__ import annotations

import re

# Scary, violent or adult themes: never in a story for 3-12 year olds.
HARM = re.compile(r"खून|ख़ून|हत्या|मार डाल|मार दिया|जान से|लाश|कत्ल|क़त्ल|बंदूक|पिस्तौल|गोली मार|चाकू|छुरा|तलवार से काट|"
                  r"भूत|चुड़ैल|डायन|पिशाच|राक्षस ने खा|शैतान|मौत|मर गया|मर गई|मर गए|आत्महत्या|ज़हर|जहर|शराब|सिगरेट|"
                  r"नशा|जुआ|प्यार हो गया|किस किया|गर्लफ्रेंड|बॉयफ्रेंड|कोड़े|पिटाई|थप्पड़|गाली|बेवकूफ़ लड़की|मोटा कहीं का", re.I)
# Things a small child might copy at home.
DANGER = re.compile(r"माचिस|आग से खेल|आग लगा|लाइटर|बिजली के तार|स्विच में उंगली|प्लग में|छत से कूद|खिड़की से कूद|"
                    r"सड़क पर दौड़|गाड़ी के आगे|दवाई खा ली|दवा खा ली|गोलियाँ खा|प्लास्टिक की थैली|अकेले नदी में|"
                    r"गहरे पानी में कूद|अजनबी के साथ चल|अनजान के साथ चल|कुएँ में झांक|चाकू से खेल", re.I)
UNHEALTHY = re.compile(r"(रोज़|रोज|हर दिन|हमेशा)\s+(?:\S+\s+){0,3}(चिप्स|कोल्ड ड्रिंक|टॉफ़ी|टॉफी|चॉकलेट|बर्गर|पिज़्ज़ा|पिज्जा)", re.I)
# Well-known (copyrighted) children's characters: never use them (YouTube: "strange use of children's characters").
KNOWN_CHARACTERS = re.compile(
    r"छोटा भीम|chhota bheem|मोटू|पतलू|motu patlu|डोरेमोन|doraemon|नोबिता|शिनचैन|shinchan|पेप्पा|peppa|मिकी माउस|"
    r"mickey|मिन्नी|डोनाल्ड डक|टॉम एंड जेरी|tom and jerry|ऑगी|oggy|पोकेमॉन|पिकाचु|pokemon|pikachu|स्पाइडरमैन|"
    r"spider-?man|बैटमैन|batman|सुपरमैन|superman|एल्सा|elsa|frozen|बार्बी|barbie|पॉ पेट्रोल|paw patrol|"
    r"ब्लूई|bluey|कोकोमेलन|cocomelon|बेबी शार्क|baby shark|मिनियन|minion|सोनिक|sonic|मारियो|mario|हनुमान जी के कार्टून", re.I)
PROMO = re.compile(r"खरीदो|ख़रीदो|खरीदें|डिस्काउंट|ऑफ़र|ऑफर|ब्रांड|लिंक पर क्लिक|डाउनलोड करो|ऐप डाउनलोड|subscribe|सब्सक्राइब", re.I)
SCARY_ART = re.compile(r"\b(blood|gore|weapon|gun|knife|sword|skull|ghost|zombie|monster|demon|scary|horror|"
                       r"injur|wound|dead|death|fire burning|crying in fear|cage|chains|realistic|photo)\b", re.I)


def text_problems(story: dict) -> list[str]:
    """Hard safety problems in the spoken lines, on-screen text and title."""
    out = []
    lines = [str(s.get("line") or "") for s in story.get("scenes") or [] if isinstance(s, dict)]
    lines += [str(story.get(k) or "") for k in ("title", "moral", "end_question", "description")]
    for s in story.get("scenes") or []:
        it = (s or {}).get("interaction") or {}
        lines += [str(it.get("prompt") or "")] + [str(o) for o in it.get("options") or []]
    text = " ".join(lines)
    for rx, why in ((HARM, "SAFETY: scary, violent or adult words for small children"),
                    (DANGER, "SAFETY: shows something dangerous a child could copy at home"),
                    (UNHEALTHY, "SAFETY: makes unhealthy food look like an everyday habit"),
                    (KNOWN_CHARACTERS, "SAFETY: uses a well-known (copyrighted) children's character"),
                    (PROMO, "SAFETY: promotional words or calls to subscribe/buy are not allowed for kids")):
        m = rx.search(text)
        if m:
            out.append(f"{why} ('{m.group(0)}'); rewrite it kindly")
    return out


def art_problems(story: dict) -> list[str]:
    out = []
    looks = [str(c.get("look") or "") for c in story.get("cast") or [] if isinstance(c, dict)]
    looks += [str(p.get("look") or "") for p in story.get("places") or [] if isinstance(p, dict)]
    for t in looks:
        m = SCARY_ART.search(t)
        if m:
            out.append(f"SAFETY: picture description has '{m.group(0)}'; describe a bright, friendly picture")
    return out


def all_problems(story: dict) -> list[str]:
    return text_problems(story) + art_problems(story)
