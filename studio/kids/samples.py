"""Hand-written sample stories: very different on purpose (ages, formats, casts, places, questions).

They drive the offline "practice run" (so practice videos vary like real ones) and the tests that prove the
pipeline is generic: 1 to 3 characters, animals, birds, fish, children, adults and objects, indoor, outdoor,
night and underwater places, and every kind of question for the child.
"""
from __future__ import annotations

import copy
import hashlib
import re


def _stage(spec: str) -> list[dict]:
    out = []
    for part in spec.split():
        cid, pos, action, face = (part.split(":") + ["", "", "", ""])[:4]
        out.append({"id": cid, "pos": pos or "center", "action": action or "idle", "face": face or "right"})
    return out


def S(beat, place, speaker, line, mood, stage, fx=(), it=None):
    return {"beat": beat, "place": place, "speaker": speaker, "line": line, "mood": mood, "on_stage": _stage(stage),
            "fx": list(fx), "interaction": it}


def C(cid, name, kind, size, voice, look):
    return {"id": cid, "name": name, "kind": kind, "size": size, "voice": voice, "look": look}


SAMPLES = [
    {   # 0: fable, two animals, choose
        "title": "गोलू और लाल सेब 🐰", "title_en": "Golu the bunny and the red apple", "format": "fable",
        "age_band": "4-8", "moral": "मिलकर काम करें तो हर मुश्किल आसान हो जाती है।",
        "end_question": "तुम किसके साथ सेब बाँटोगे?",
        "description": "गोलू खरगोश और टिम्मी कछुए की प्यारी कहानी। सीख: मिलकर काम करें तो हर मुश्किल आसान।",
        "tags": ["बच्चों की कहानी", "hindi kids story", "kahani", "moral story", "cartoon", "गोलू खरगोश"],
        "cast": [C("golu", "गोलू खरगोश", "animal", "medium", "small_animal",
                   "a small fluffy white bunny with long pink ears and a tiny red scarf"),
                 C("timmy", "टिम्मी कछुआ", "animal", "medium", "big_animal",
                   "a friendly green turtle with a round brown shell and small round glasses")],
        "places": [{"id": "forest", "look": "a sunny green forest clearing with mushrooms and flowers"},
                   {"id": "river", "look": "a bright blue river bank with stones and tall grass under a blue sky"}],
        "scenes": [
            S("hook", "forest", "narrator", "अरे! पेड़ पर लाल-लाल सेब?", "surprised", "golu:center:peek", ["surprise_marks", "apple_drop"]),
            S("meet", "forest", "golu", "मैं हूँ गोलू! मुझे मीठे सेब बहुत पसंद हैं।", "happy", "golu:center:hop", ["hearts"]),
            S("problem", "forest", "narrator", "पर सेब तो बहुत ऊँची डाल पर लटका था।", "curious", "golu:center:think:left", ["question_bounce"]),
            S("try", "forest", "golu", "मैं उछलूँगा! एक, दो, तीन... धप्प!", "funny", "golu:center:jump", ["dizzy_stars"]),
            S("ask", "forest", "narrator", "बच्चों, बताओ, गोलू अब क्या करे?", "curious", "golu:center:think", ["think_cloud"],
              {"type": "choose", "prompt": "गोलू क्या करे?", "options": ["रोने लगे", "दोस्त को बुलाए"],
               "answer": "दोस्त को बुलाए!", "reveal": "हाँ! सही जवाब, दोस्त को बुलाओ!"}),
            S("twist", "forest", "timmy", "गोलू, मैं हूँ ना! मेरी पीठ पर चढ़ जाओ।", "brave", "golu:left:idle timmy:right:walk_in:left", ["idea_bulb"]),
            S("solve", "forest", "narrator", "गोलू चढ़ा, हाथ बढ़ाया, और सेब मिल गया!", "excited", "golu:left:jump timmy:right:nod:left", ["sparkle"]),
            S("celebrate", "river", "golu", "आधा तुम्हारा, आधा मेरा! चलो नाचें!", "happy", "golu:left:dance timmy:right:dance:left", ["confetti", "music_notes"]),
            S("moral", "river", "narrator", "सीख: मिलकर काम करें तो हर मुश्किल आसान!", "proud", "golu:left:wave timmy:right:wave:left", ["star_burst"]),
            S("goodbye", "river", "timmy", "और तुम किसके साथ सेब बाँटोगे?", "happy", "golu:left:bounce timmy:right:wave:left", ["hearts"]),
        ]},
    {   # 1: clever, a single bird, count
        "title": "प्यासा कौआ और कंकड़ 🐦", "title_en": "The thirsty crow and the pebbles", "format": "clever",
        "age_band": "7-12", "moral": "हार मत मानो, सोचो, तो रास्ता मिल जाता है।",
        "end_question": "तुम्हें प्यास लगे तो तुम क्या करोगे?",
        "description": "प्यासे कालू कौए ने अपनी समझदारी से पानी कैसे पिया? सीख: हार मत मानो, सोचो।",
        "tags": ["प्यासा कौआ", "thirsty crow", "hindi kahani", "kids story", "moral story", "panchatantra"],
        "cast": [C("kalu", "कालू कौआ", "bird", "medium", "funny",
                   "a cute shiny black crow with big round eyes and a small yellow beak"),
                 C("ghada", "घड़ा", "object", "small", "narrator", "a round brown clay water pot with a narrow neck")],
        "places": [{"id": "field", "look": "a hot sunny village field with dry yellow grass and a big shady tree"}],
        "scenes": [
            S("hook", "field", "narrator", "उफ़! इतनी गर्मी, और पानी कहीं नहीं!", "surprised", "kalu:center:fly", ["sun", "sweat_drop"]),
            S("meet", "field", "kalu", "मैं कालू! मुझे बहुत ज़ोर की प्यास लगी है।", "sad", "kalu:center:wobble", ["sweat_drop"]),
            S("problem", "field", "narrator", "कालू को एक घड़ा मिला, पर पानी बहुत नीचे था।", "curious", "kalu:left:peek ghada:right:idle:left", ["question_bounce"]),
            S("try", "field", "kalu", "चोंच डालूँ... अरे! पहुँचती ही नहीं!", "funny", "kalu:left:shake ghada:right:idle:left", ["dizzy_stars"]),
            S("ask", "field", "narrator", "देखो! पास में कितने कंकड़ पड़े हैं? गिनो!", "curious", "kalu:left:think ghada:right:idle:left", [],
              {"type": "count", "prompt": "कितने कंकड़ हैं?", "count": 4, "item": "pebble", "answer": "चार कंकड़!", "reveal": "एक, दो, तीन, चार! शाबाश!"}),
            S("twist", "field", "kalu", "तभी आइडिया आया! कंकड़ घड़े में डालूँ!", "excited", "kalu:left:hop ghada:right:idle:left", ["idea_bulb"]),
            S("solve", "field", "narrator", "टप, टप! कंकड़ नीचे गए, तो पानी ऊपर आया।", "excited", "kalu:left:bounce ghada:right:idle:left", ["sparkle", "bubbles"]),
            S("celebrate", "field", "kalu", "वाह! ठंडा-ठंडा पानी! काँव काँव!", "happy", "kalu:center:dance", ["music_notes", "confetti"]),
            S("moral", "field", "narrator", "सीख: हार मत मानो, सोचो, तो रास्ता मिलता है।", "proud", "kalu:center:nod", ["star_burst"]),
            S("goodbye", "field", "kalu", "तुम्हें प्यास लगे, तो तुम क्या करोगे?", "happy", "kalu:center:wave", ["hearts"]),
        ]},
    {   # 2: habit, ages 3-5, child + mother indoors, repeat
        "title": "चिंटू और चमकते दाँत 🪥", "title_en": "Chintu and his shiny teeth", "format": "habit",
        "age_band": "3-5", "moral": "रोज़ सुबह और रात ब्रश करो।",
        "end_question": "तुमने आज ब्रश किया?",
        "description": "चिंटू ब्रश करना भूल गया, फिर क्या हुआ? सीख: रोज़ सुबह और रात ब्रश करो।",
        "tags": ["ब्रश करो", "good habits", "kids hindi", "बच्चों की कहानी", "toddler story", "cartoon"],
        "cast": [C("chintu", "चिंटू", "child", "small", "child",
                   "a cheerful little Indian boy with messy black hair, a yellow t-shirt and blue shorts"),
                 C("mummy", "मम्मी", "adult", "big", "mother",
                   "a kind smiling Indian mother with a long braid and a pink kurta")],
        "places": [{"id": "bathroom", "look": "a bright clean cartoon bathroom with a blue sink, a mirror and tiles"},
                   {"id": "bedroom", "look": "a cosy colourful kids bedroom with a bed, toys and a window"}],
        "scenes": [
            S("hook", "bedroom", "narrator", "ओहो! चिंटू के मुँह से बदबू?", "surprised", "chintu:center:peek", ["surprise_marks"]),
            S("meet", "bedroom", "chintu", "मैं चिंटू! मुझे खेलना पसंद है!", "happy", "chintu:center:bounce", ["happy_burst"]),
            S("problem", "bedroom", "narrator", "पर चिंटू ब्रश करना भूल गया।", "curious", "chintu:center:shake", ["question_bounce"]),
            S("try", "bedroom", "chintu", "टॉफ़ी खाई, तो... ऊँ! दाँत में दर्द!", "funny", "chintu:center:wobble", ["dizzy_stars"]),
            S("ask", "bathroom", "mummy", "आओ बच्चों, साथ में बोलो!", "excited", "chintu:left:walk_in mummy:right:wave:left", ["clap_hands"],
              {"type": "repeat", "prompt": "बोलो: ब्रश करो, चमको!", "answer": "ब्रश करो, चमको!", "reveal": "ब्रश करो, चमको! बहुत अच्छे!"}),
            S("twist", "bathroom", "mummy", "देखो, ऊपर-नीचे, गोल-गोल ब्रश करो।", "calm", "chintu:left:nod mummy:right:idle:left", ["bubbles"]),
            S("solve", "bathroom", "narrator", "चिंटू ने ब्रश किया। दाँत चमक उठे!", "excited", "chintu:left:spin mummy:right:nod:left", ["sparkle", "star_twinkle"]),
            S("celebrate", "bathroom", "chintu", "मेरे दाँत चमकीले! हीही!", "happy", "chintu:left:dance mummy:right:cheer:left", ["happy_burst", "thumbs_up"]),
            S("moral", "bathroom", "narrator", "सीख: रोज़ सुबह और रात ब्रश करो।", "proud", "chintu:left:nod mummy:right:nod:left", ["check_tick"]),
            S("goodbye", "bedroom", "chintu", "और तुमने आज ब्रश किया?", "happy", "chintu:center:wave", ["hearts"]),
        ]},
    {   # 3: bedtime, owl at night, sound
        "title": "नन्हा उल्लू और चंदा मामा 🌙", "title_en": "Little owl and the moon", "format": "bedtime",
        "age_band": "3-5", "moral": "रात को आराम से सोना भी ज़रूरी है।",
        "end_question": "तुम्हें कौन लोरी सुनाता है?",
        "description": "नन्हे उल्लू ऊलू को नींद नहीं आ रही थी। चंदा मामा ने क्या किया? सोने से पहले की प्यारी कहानी।",
        "tags": ["bedtime story", "लोरी", "hindi kids story", "उल्लू", "moon", "सोने की कहानी"],
        "cast": [C("oolu", "ऊलू उल्लू", "bird", "small", "small_animal",
                   "a tiny round brown baby owl with huge sleepy yellow eyes and a little blue nightcap")],
        "places": [{"id": "night", "look": "a calm starry night forest with a big smiling full moon and a cosy tree hole"}],
        "scenes": [
            S("hook", "night", "narrator", "श्श्श... जंगल में सब सो रहे हैं।", "calm", "oolu:center:peek", ["night_sky", "zzz_sleep"]),
            S("meet", "night", "oolu", "मैं ऊलू! पर मुझे नींद नहीं आती।", "sleepy", "oolu:center:wobble", ["star_twinkle"]),
            S("problem", "night", "narrator", "ऊलू ने करवट ली, इधर, फिर उधर।", "calm", "oolu:center:shake", ["moon"]),
            S("try", "night", "oolu", "मैं भेड़ें गिनूँ? एक, दो... भूल गया!", "funny", "oolu:center:think", ["question_bounce"]),
            S("ask", "night", "narrator", "चलो, ऊलू के साथ उल्लू की आवाज़ निकालो!", "curious", "oolu:center:hop", ["sound_waves"],
              {"type": "sound", "prompt": "उल्लू कैसे बोलता है?", "answer": "हू... हू...", "reveal": "हू... हू... बहुत प्यारा!"}),
            S("twist", "night", "narrator", "तभी चंदा मामा मुस्कुराए और लोरी गाई।", "calm", "oolu:center:idle", ["moon", "music_notes"]),
            S("solve", "night", "narrator", "ऊलू की आँखें धीरे-धीरे बंद होने लगीं।", "sleepy", "oolu:center:sleep", ["zzz_sleep"]),
            S("celebrate", "night", "narrator", "तारे चमके, हवा ने धीरे से गाया।", "calm", "oolu:center:sleep", ["star_twinkle"]),
            S("moral", "night", "narrator", "सीख: रात को आराम से सोना ज़रूरी है।", "calm", "oolu:center:sleep", ["moral_card"]),
            S("goodbye", "night", "narrator", "शुभ रात्रि! तुम्हें कौन लोरी सुनाता है?", "sleepy", "oolu:center:sleep", ["hearts"]),
        ]},
    {   # 4: adventure, three characters, three places, find (frog -> magenta key)
        "title": "मीनू मछली की चमकीली खोज 🐠", "title_en": "Meenu the fish and the shiny shell", "format": "adventure",
        "age_band": "7-12", "moral": "दोस्तों की मदद से हर खोज पूरी होती है।",
        "end_question": "तुम्हारी सबसे प्यारी चीज़ क्या है?",
        "description": "मीनू मछली अपनी चमकीली सीप ढूँढ रही है। केकड़ा और मेंढक मदद करते हैं!",
        "tags": ["adventure story", "मछली की कहानी", "kids hindi", "दोस्ती", "cartoon story", "underwater"],
        "cast": [C("meenu", "मीनू मछली", "animal", "small", "child",
                   "a cute bright orange fish with big blue eyes and a small pink bow"),
                 C("kekku", "केक्कू केकड़ा", "animal", "small", "funny",
                   "a funny little red crab with big claws and a happy smile"),
                 C("tarru", "टर्रू मेंढक", "animal", "medium", "hero",
                   "a cheerful green frog with big eyes and a yellow scarf")],
        "places": [{"id": "sea", "look": "a bright colourful underwater coral reef with blue water and bubbles"},
                   {"id": "rocks", "look": "a sunny sea shore with smooth rocks and little pools"},
                   {"id": "pond", "look": "a green lily pond with pink lotus flowers"}],
        "scenes": [
            S("hook", "sea", "meenu", "मेरी चमकीली सीप कहाँ गई?", "surprised", "meenu:center:spin", ["surprise_marks", "bubbles"]),
            S("meet", "sea", "narrator", "ये है मीनू, समंदर की सबसे तेज़ मछली।", "happy", "meenu:center:run", ["speed_lines"]),
            S("problem", "sea", "meenu", "तभी लहर आई, और सीप किनारे बह गई!", "sad", "meenu:center:shake", ["tears"]),
            S("try", "rocks", "kekku", "मैं ढूँढूँगा! अरे, ये तो मेरा पैर था!", "funny", "kekku:center:run", ["laugh_lines"]),
            S("ask", "rocks", "narrator", "बच्चों, क्या तुम्हें केक्कू दिख रहा है? ढूँढो!", "curious",
              "meenu:left:idle kekku:right:hide:left", ["question_bounce"],
              {"type": "find", "prompt": "केक्कू कहाँ है?", "target": "kekku", "answer": "वो रहा!", "reveal": "वो रहा केक्कू! शाबाश!"}),
            S("twist", "pond", "tarru", "मैंने ऊपर से देखा, सीप तालाब के पास है!", "brave", "tarru:center:jump", ["idea_bulb"]),
            S("solve", "pond", "narrator", "तो टर्रू कूदा, और सीप ले आया।", "excited", "tarru:left:hop meenu:right:bounce:left", ["sparkle"]),
            S("celebrate", "sea", "meenu", "धन्यवाद दोस्तों! चलो पार्टी करें!", "happy",
              "meenu:center:dance kekku:left:dance tarru:right:dance:left", ["bubbles", "confetti"]),
            S("moral", "sea", "narrator", "सीख: दोस्तों की मदद से हर खोज पूरी होती है।", "proud",
              "meenu:center:nod kekku:left:wave tarru:right:wave:left", ["star_burst"]),
            S("goodbye", "sea", "meenu", "और तुम्हारी सबसे प्यारी चीज़ क्या है?", "happy",
              "meenu:center:wave kekku:left:bounce tarru:right:bounce:left", ["hearts"]),
        ]},
    {   # 5: why, girl and a cloud (object character), choose
        "title": "बारिश क्यों होती है? ☁️", "title_en": "Why does it rain?", "format": "why",
        "age_band": "4-8", "moral": "पानी कीमती है, उसे बचाओ।",
        "end_question": "तुम्हें बारिश में क्या करना अच्छा लगता है?",
        "description": "परी ने बादल बादू से पूछा, बारिश क्यों होती है? आसान भाषा में जानो।",
        "tags": ["बारिश क्यों होती है", "why does it rain", "science for kids", "hindi kids", "water cycle", "बादल"],
        "cast": [C("pari", "परी", "child", "small", "child",
                   "a curious little Indian girl with two ponytails, a green frock and red shoes"),
                 C("baadu", "बादू बादल", "object", "big", "elder",
                   "a fluffy friendly white cloud with a smiling face and rosy cheeks")],
        "places": [{"id": "garden", "look": "a sunny garden with flowers and a small pond under a blue sky"},
                   {"id": "rain", "look": "a garden in light rain with puddles and a rainbow far away"}],
        "scenes": [
            S("hook", "garden", "pari", "ये पानी आसमान से कैसे गिरता है?", "curious", "pari:center:think", ["question_bounce"]),
            S("meet", "garden", "baadu", "नमस्ते परी! मैं बादू बादल हूँ।", "happy", "pari:left:wave baadu:right:fly:left", ["clouds"]),
            S("problem", "garden", "pari", "बादू, तुम पानी कहाँ से लाते हो?", "curious", "pari:left:peek baadu:right:idle:left", ["think_cloud"]),
            S("try", "garden", "baadu", "सूरज तालाब को गरम करता है, पानी भाप बनता है।", "calm", "pari:left:nod baadu:right:bounce:left", ["sun"]),
            S("ask", "garden", "narrator", "बताओ, भाप ऊपर जाकर क्या बनती है?", "curious", "pari:left:think baadu:right:idle:left", [],
              {"type": "choose", "prompt": "भाप क्या बनती है?", "options": ["बादल", "पत्थर"],
               "answer": "बादल!", "reveal": "बिल्कुल सही! भाप ऊपर जाकर बादल बनती है।"}),
            S("twist", "garden", "baadu", "जब मैं भारी हो जाता हूँ, तो... टप-टप!", "funny", "baadu:center:wobble", ["rain"]),
            S("solve", "rain", "narrator", "बूँदें गिरीं, तो परी ने बाल्टी में पानी बचाया।", "happy", "pari:center:hop", ["rain", "flowers_bloom"]),
            S("celebrate", "rain", "pari", "छप-छप! बारिश में नाचना कितना मज़ेदार है!", "excited", "pari:left:dance baadu:right:bounce:left", ["rainbow"]),
            S("moral", "rain", "narrator", "सीख: पानी कीमती है, उसे बचाओ।", "proud", "pari:left:nod baadu:right:nod:left", ["check_tick"]),
            S("goodbye", "rain", "pari", "तुम्हें बारिश में क्या करना अच्छा लगता है?", "happy", "pari:left:wave baadu:right:wave:left", ["hearts"]),
        ]},
    {   # 6: classic fable, big and small animal, guess
        "title": "शेर और नन्हा चूहा 🦁", "title_en": "The lion and the little mouse", "format": "fable",
        "age_band": "4-8", "moral": "कोई भी छोटा नहीं होता, सबकी मदद काम आती है।",
        "end_question": "तुमने आज किसकी मदद की?",
        "description": "बड़े शेर शेरू और नन्हे चूहे चीकू की दोस्ती की कहानी। सीख: कोई छोटा नहीं होता।",
        "tags": ["शेर और चूहा", "lion and mouse", "panchatantra", "hindi moral story", "kids", "cartoon kahani"],
        "cast": [C("sheru", "शेरू शेर", "animal", "big", "big_animal",
                   "a big friendly golden lion with a fluffy orange mane and a gentle smile"),
                 C("cheeku", "चीकू चूहा", "animal", "small", "small_animal",
                   "a tiny grey mouse with big round pink ears and a blue cap")],
        "places": [{"id": "jungle", "look": "a bright jungle with big leafy trees, vines and sunlight"}],
        "scenes": [
            S("hook", "jungle", "narrator", "धम्म! शेर की नींद किसने तोड़ी?", "surprised", "sheru:right:sleep:left cheeku:left:run", ["zzz_sleep", "surprise_marks"]),
            S("meet", "jungle", "cheeku", "मैं चीकू! गलती से आपकी पूँछ पर कूद गया!", "funny", "cheeku:left:shake sheru:right:wobble:left", ["sweat_drop"]),
            S("problem", "jungle", "sheru", "पर छोटे चूहे, तुम मेरी क्या मदद करोगे?", "calm", "cheeku:left:idle sheru:right:nod:left", ["laugh_lines"]),
            S("try", "jungle", "cheeku", "एक दिन ज़रूर करूँगा! पक्का वादा!", "brave", "cheeku:left:nod sheru:right:idle:left", ["hearts"]),
            S("ask", "jungle", "narrator", "अरे! शेरू जाल में फँस गया! अब क्या होगा?", "curious", "sheru:center:shake", ["question_bounce"],
              {"type": "guess", "prompt": "शेरू को कौन बचाएगा?", "answer": "नन्हा चीकू!", "reveal": "हाँ! चीकू दौड़ता हुआ आया!"}),
            S("twist", "jungle", "cheeku", "डरो मत! मेरे दाँत तेज़ हैं, तो जाल काटूँगा!", "brave", "cheeku:left:run sheru:right:idle:left", ["speed_lines"]),
            S("solve", "jungle", "narrator", "कुतर-कुतर! जाल कटा, शेरू आज़ाद हुआ।", "excited", "cheeku:left:jump sheru:right:jump:left", ["sparkle"]),
            S("celebrate", "jungle", "sheru", "धन्यवाद दोस्त! तुम सच में बहादुर हो!", "happy", "cheeku:left:dance sheru:right:cheer:left", ["confetti", "hearts"]),
            S("moral", "jungle", "narrator", "सीख: कोई भी छोटा नहीं होता।", "proud", "cheeku:left:wave sheru:right:wave:left", ["star_burst"]),
            S("goodbye", "jungle", "cheeku", "और तुमने आज किसकी मदद की?", "happy", "cheeku:left:bounce sheru:right:wave:left", ["hearts"]),
        ]},
    {   # 7: clever, two adults in a palace, guess; ages 7-12
        "title": "बीरबल की अनोखी खिचड़ी 🍲", "title_en": "Birbal's strange khichdi", "format": "clever",
        "age_band": "7-12", "moral": "ठंडी दूर की आग से खिचड़ी नहीं पकती, वादे सच्चे निभाओ।",
        "end_question": "तुम कोई और चतुर हल सोच सकते हो?",
        "description": "बादशाह अकबर को बीरबल ने अपनी अनोखी खिचड़ी से क्या समझाया? चतुराई की कहानी।",
        "tags": ["अकबर बीरबल", "akbar birbal", "clever story", "hindi kahani", "kids", "चतुराई"],
        "cast": [C("akbar", "बादशाह अकबर", "adult", "big", "elder",
                   "a friendly cartoon Mughal king with a big white turban, a neat beard and a golden robe"),
                 C("birbal", "बीरबल", "adult", "medium", "hero",
                   "a smart smiling cartoon Indian minister with a red turban and a green coat")],
        "places": [{"id": "palace", "look": "a colourful cartoon Mughal palace hall with arches and carpets"},
                   {"id": "courtyard", "look": "a sunny palace garden with a tall tree and a small cooking pot"}],
        "scenes": [
            S("hook", "palace", "narrator", "पेड़ पर लटकी हांडी, नीचे छोटी-सी आग?", "surprised", "birbal:center:peek", ["question_bounce"]),
            S("meet", "palace", "akbar", "मैं अकबर! बीरबल आज दरबार नहीं आया।", "curious", "akbar:center:think", ["think_cloud"]),
            S("problem", "palace", "narrator", "पर बीरबल ने कहा, मेरी खिचड़ी पक रही है।", "funny", "akbar:left:idle birbal:right:nod:left", ["laugh_lines"]),
            S("try", "courtyard", "akbar", "अरे! इतनी ऊँची हांडी कैसे पकेगी?", "surprised", "akbar:left:shake birbal:right:idle:left", ["surprise_marks"]),
            S("ask", "courtyard", "narrator", "सोचो! क्या ये खिचड़ी कभी पकेगी?", "curious", "akbar:left:think birbal:right:idle:left", ["countdown_3_2_1"],
              {"type": "guess", "prompt": "खिचड़ी पकेगी?", "answer": "नहीं!", "reveal": "नहीं! आग बहुत दूर है।"}),
            S("twist", "courtyard", "birbal", "जहाँपनाह, वही तो! दूर की आग से गर्मी कैसे मिलेगी?", "proud", "birbal:right:nod:left akbar:left:idle", ["idea_bulb"]),
            S("solve", "courtyard", "akbar", "समझ गया! तो वादे के मुताबिक़ गरीब को इनाम मिलेगा।", "happy", "akbar:left:nod birbal:right:bounce:left", ["gift_pop"]),
            S("celebrate", "palace", "narrator", "दरबार तालियों से गूँज उठा!", "excited", "akbar:left:cheer birbal:right:cheer:left", ["clap_hands", "confetti"]),
            S("moral", "palace", "narrator", "सीख: जो वादा करो, उसे सच्चाई से निभाओ।", "proud", "akbar:left:nod birbal:right:wave:left", ["star_burst"]),
            S("goodbye", "palace", "birbal", "क्या तुम कोई और चतुर हल सोच सकते हो?", "happy", "birbal:center:wave", ["hearts"]),
        ]},
]


_SMALL = {"और", "की", "का", "के", "से", "में", "एक", "नन्हा", "नन्ही", "छोटा", "छोटी", "the", "and", "a", "of",
          "little", "story", "कहानी"}


def _words(text: str) -> set:
    return {w for w in re.findall(r"[\w\u0900-\u097F]+", text.lower()) if w not in _SMALL and len(w) > 1}


def pick(idea: dict | None) -> dict:
    """The sample that matches the idea best (shared topic words, then same format); otherwise a stable choice."""
    idea = idea or {}
    topic = str(idea.get("topic") or "")
    want = _words(topic)
    best, best_score = None, 0
    for s in SAMPLES:
        score = len(want & _words(" ".join([s["title"], s["title_en"]] + s.get("tags", []))))
        score += .5 if s["format"] == idea.get("format") else 0
        if score > best_score:
            best, best_score = s, score
    if best is not None and best_score >= 1:
        return copy.deepcopy(best)
    same = [s for s in SAMPLES if s["format"] == idea.get("format")] or SAMPLES
    k = int(hashlib.md5(topic.encode("utf-8")).hexdigest(), 16) % len(same)
    return copy.deepcopy(same[k])
