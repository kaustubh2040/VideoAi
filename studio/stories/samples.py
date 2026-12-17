"""Two hand-written original stories for practice runs (no AI text or picture credits are used)."""
from __future__ import annotations

import copy
import random


def _sc(beat, narration, delivery, shot, chars, place, **more):
    return {"beat": beat, "narration": narration, "delivery": delivery, "shot": shot, "characters": chars,
            "place": place, **more}


SUNDARBANS = {
    "title": "सुंदरबन की आधी रात और तीन चमकती रोशनियाँ 🌊",
    "title_en": "Three lights in the Sundarbans at midnight",
    "description": "एक लड़की, एक नाव और अंधेरे में चमकता एक संदेश। यह एक मौलिक काल्पनिक कहानी है।",
    "tags": ["हिंदी कहानी", "सुंदरबन", "रहस्य", "hindi story", "suspense", "original story", "shorts", "adventure"],
    "genre": "survival", "setting": "the Sundarbans mangroves", "music_mood": "tense",
    "logline": "A young boatwoman follows a light in the mangroves and finds the SOS her father taught the village.",
    "clue": "तीन छोटी, तीन लंबी रोशनियाँ: बाबा का सिखाया हुआ SOS",
    "characters": [
        {"id": "tara", "name": "तारा", "age": "22", "look": "a 22-year-old Bengali woman, sun-browned skin, sharp dark eyes, long braided black hair, faded red cotton saree tied for work, a brass bangle"},
        {"id": "rintu", "name": "रिंटू", "age": "9", "look": "a thin 9-year-old Bengali boy, messy hair, torn blue vest, wet shorts, holding a steel plate"},
    ],
    "places": [
        {"id": "river", "look": "a wide dark river in the Sundarbans mangrove forest at midnight, moonlight on the water, mist"},
        {"id": "creek", "look": "a narrow mangrove creek, twisted roots rising from black mud, deep shadows, moonlight through leaves"},
        {"id": "village", "look": "a riverside village in the Sundarbans at night, mud houses, hanging lanterns, wooden jetty"},
    ],
    "scenes": [
        _sc("hook", "आधी रात, सुंदरबन के पानी में एक रोशनी तीन बार चमकी।", "whisper",
            "wide aerial shot of a tiny wooden boat on a dark misty river, a faint light blinking far away in the mangroves", ["tara"], "river"),
        _sc("world", "तारा बाईस साल की थी, और पहली बार अकेले नाव लेकर मछली पकड़ने निकली थी।", "calm",
            "medium shot of Tara rowing a small wooden boat, moonlight on her face, nets piled behind her", ["tara"], "river", stamp="रात 12:40 · सुंदरबन"),
        _sc("stakes", "बाबा ने कहा था, अंधेरे में चमकती रोशनी के पीछे कभी मत जाना। वहाँ बाघ रहते हैं।", "tense",
            "close-up of Tara's worried eyes lit by moonlight, mangrove shadows behind her", ["tara"], "river"),
        _sc("rising", "लेकिन रोशनी फिर चमकी: तीन छोटी, तीन लंबी, फिर तीन छोटी।", "tense",
            "over the shoulder shot from behind Tara looking at three small flashes of light deep in the mangroves", ["tara"], "river"),
        _sc("rising", "तारा की साँस रुक गई, क्योंकि ये बाबा का सिखाया हुआ SOS था।", "dramatic",
            "extreme close-up of Tara's hand gripping the wooden oar, knuckles white", ["tara"], "river"),
        _sc("turn", "वो नाव को उन तंग गलियों में ले गई, जहाँ कीचड़ में बाघ के ताज़ा पंजों के निशान थे।", "whisper",
            "low angle shot of fresh tiger paw prints in black mud by the creek, the boat gliding past in the background", ["tara"], "creek"),
        _sc("twist", "तभी रोशनी उसके चेहरे पर पड़ी। एक टूटी नाव पर छोटा लड़का, हाथ में स्टील की थाली।", "reveal",
            "medium shot of a small boy on a broken boat reflecting moonlight with a steel plate towards the camera", ["rintu"], "creek", punch_word="थाली"),
        _sc("climax", "तारा ने उसे खींचकर अपनी नाव में बिठाया, और बिना आवाज़ किए चप्पू चलाती रही।", "tense",
            "wide shot of Tara rowing silently with the boy crouched in the boat, mist and dark roots around", ["tara", "rintu"], "creek"),
        _sc("payoff", "किनारे पर लालटेनें जलीं, और एक बूढ़ा आदमी दौड़कर अपने लापता पोते से लिपट गया।", "warm",
            "medium shot of an old fisherman hugging the boy on a wooden jetty under warm lanterns, Tara watching", ["tara", "rintu"], "village"),
        _sc("last_line", "वो बूढ़ा वही था, जिसने सालों पहले तारा के बाबा को SOS सिखाया था।", "reveal",
            "close-up of Tara smiling with tears in her eyes, lantern light on her face", ["tara"], "village"),
    ],
}

COMPASS = {
    "title": "दादाजी का कम्पास जो कभी उत्तर नहीं दिखाता था 🧭",
    "title_en": "Grandpa's compass never pointed north",
    "description": "रेगिस्तान, एक पुराना कम्पास और एक गाँव की प्यास। यह एक मौलिक काल्पनिक कहानी है।",
    "tags": ["हिंदी कहानी", "रेगिस्तान", "रहस्य", "hindi story", "adventure", "original story", "shorts", "thar desert"],
    "genre": "adventure", "setting": "the Thar desert near Jaisalmer", "music_mood": "epic",
    "logline": "A young man follows his grandfather's broken compass into a sandstorm and finds the village's lost stepwell.",
    "clue": "सुई हमेशा दक्षिण दिखाती थी, उत्तर नहीं",
    "characters": [
        {"id": "arjun", "name": "अर्जुन", "age": "21", "look": "a 21-year-old Rajasthani man, lean, sun-tanned skin, short black hair, light stubble, white kurta, orange bandhani scarf around his neck"},
    ],
    "places": [
        {"id": "home", "look": "an old mud house in a Thar desert village, a wooden trunk, warm light through a small window"},
        {"id": "dunes", "look": "endless golden sand dunes of the Thar desert under a harsh sun, a dark sandstorm rising"},
        {"id": "well", "look": "an ancient stone stepwell half buried in sand at the foot of a dune, cool blue water inside"},
    ],
    "scenes": [
        _sc("hook", "दादाजी का कम्पास हमेशा ग़लत दिशा दिखाता था।", "whisper",
            "extreme close-up of an old brass compass in a young man's palm, the needle trembling", ["arjun"], "home"),
        _sc("world", "जैसलमेर के पास एक गाँव में, अर्जुन को ये कम्पास दादाजी के पुराने संदूक में मिला।", "calm",
            "medium shot of Arjun kneeling by an open wooden trunk in a dim mud house, dust in a beam of light", ["arjun"], "home",
            stamp="जैसलमेर · मई की दोपहर"),
        _sc("stakes", "गाँव का कुआँ तीन महीने से सूखा था, और पानी का टैंकर हफ़्ते में बस एक बार आता था।", "tense",
            "wide shot of villagers with empty steel pots waiting by a dry well in the hot sun", ["arjun"], "home"),
        _sc("rising", "सुई कभी उत्तर नहीं दिखाती थी, हमेशा दक्षिण, रेत के उस ऊँचे टीले की तरफ़।", "calm",
            "over the shoulder shot of Arjun holding the compass towards a huge distant sand dune", ["arjun"], "dunes"),
        _sc("rising", "अर्जुन ने पानी की दो बोतलें लीं और सुई के पीछे रेगिस्तान में निकल पड़ा।", "fast",
            "low angle shot of Arjun walking up a golden dune, scarf flying, two water bottles at his belt", ["arjun"], "dunes",
            phone={"kind": "chat", "name": "माँ", "messages": [
                {"from": "them", "text": "इस धूप में कहाँ जा रहा है?"},
                {"from": "me", "text": "पानी ढूँढने, माँ।"}, {"from": "them", "text": "जल्दी लौटना।"}]}),
        _sc("turn", "दोपहर तक रेत की आँधी उठी, और पीछे के सारे निशान मिट गए।", "dramatic",
            "wide shot of a giant dark sandstorm swallowing the dunes behind a small running figure", ["arjun"], "dunes",
            stamp="दोपहर 1:30 · थार"),
        _sc("twist", "टीले के नीचे रेत में दबा एक पत्थर था, और उस पर दादाजी का नाम खुदा था।", "reveal",
            "close-up of a carved stone half buried in sand with old Hindi carving, Arjun's hand brushing sand away", ["arjun"], "well",
            punch_word="दादाजी"),
        _sc("climax", "अर्जुन ने हाथों से रेत हटाई, और नीचे एक पुरानी बावड़ी थी, ठंडे पानी से भरी।", "dramatic",
            "aerial shot of an ancient stone stepwell revealed in the sand, blue water shining, Arjun at the edge", ["arjun"], "well"),
        _sc("payoff", "शाम को पूरा गाँव टीले पर था, और बच्चे पहली बार इतना पानी देखकर नाच रहे थे।", "warm",
            "wide shot at golden hour of villagers and children celebrating around the stepwell, water splashing", ["arjun"], "well"),
        _sc("last_line", "कम्पास टूटा नहीं था। दादाजी ने सुई जानबूझकर उल्टी लगाई थी, सिर्फ़ अपनों के लिए।", "reveal",
            "close-up of Arjun smiling at the compass in the sunset light, the needle pointing south", ["arjun"], "well"),
    ],
}

SAMPLES = [SUNDARBANS, COMPASS]


def pick(idea: dict | None = None) -> dict:
    idea = idea or {}
    for s in SAMPLES:
        if idea.get("genre") == s["genre"]:
            return copy.deepcopy(s)
    return copy.deepcopy(random.choice(SAMPLES))
