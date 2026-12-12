"""v4.1 Places the map effect can point to: (Hindi spellings, English name, latitude, longitude, kind).

Only places in this list are ever put on a map, so a pin is never placed from a guess.
Coordinates are of the historical town or fort (rounded to 0.01 degree), from public geography.
kind: 'city' gets a pin; 'region' gets a soft glowing area instead of a pin.
Words that are also ordinary Hindi words (गया, धार, संभल, दक्षिण ...) are deliberately left out.
"""
from __future__ import annotations

import re
import unicodedata

PLACES: list[tuple[tuple[str, ...], str, float, float, str]] = [
    # north
    (("दिल्ली", "देहली", "दिल्ली-सल्तनत"), "Delhi", 28.61, 77.21, "city"),
    (("आगरा", "आगरे"), "Agra", 27.18, 78.01, "city"),
    (("फतेहपुर सीकरी", "फ़तेहपुर सीकरी", "सीकरी"), "Fatehpur Sikri", 27.09, 77.66, "city"),
    (("मथुरा",), "Mathura", 27.49, 77.67, "city"),
    (("लखनऊ",), "Lucknow", 26.85, 80.95, "city"),
    (("वाराणसी", "काशी", "बनारस"), "Varanasi", 25.32, 83.01, "city"),
    (("प्रयागराज", "प्रयाग", "इलाहाबाद"), "Prayagraj", 25.44, 81.85, "city"),
    (("अयोध्या",), "Ayodhya", 26.80, 82.20, "city"),
    (("कन्नौज", "कान्यकुब्ज"), "Kannauj", 27.06, 79.92, "city"),
    (("कानपुर",), "Kanpur", 26.45, 80.33, "city"),
    (("झाँसी", "झांसी"), "Jhansi", 25.45, 78.57, "city"),
    (("ग्वालियर",), "Gwalior", 26.22, 78.18, "city"),
    (("मेरठ",), "Meerut", 28.98, 77.71, "city"),
    (("पानीपत",), "Panipat", 29.39, 76.97, "city"),
    (("कुरुक्षेत्र", "थानेसर"), "Kurukshetra", 29.97, 76.88, "city"),
    (("तराइन", "तराईन"), "Tarain", 29.88, 76.82, "city"),
    (("अमृतसर",), "Amritsar", 31.63, 74.87, "city"),
    (("लाहौर",), "Lahore", 31.55, 74.34, "city"),
    (("मुल्तान",), "Multan", 30.20, 71.47, "city"),
    (("पेशावर",), "Peshawar", 34.01, 71.58, "city"),
    (("तक्षशिला",), "Taxila", 33.75, 72.82, "city"),
    (("श्रीनगर",), "Srinagar", 34.08, 74.80, "city"),
    (("लेह",), "Leh", 34.15, 77.58, "city"),
    (("हरिद्वार",), "Haridwar", 29.95, 78.16, "city"),
    (("केदारनाथ",), "Kedarnath", 30.73, 79.07, "city"),
    (("बद्रीनाथ",), "Badrinath", 30.74, 79.49, "city"),
    (("शिमला",), "Shimla", 31.10, 77.17, "city"),
    # west
    (("मोहनजोदड़ो", "मोहनजोदाड़ो", "मोहनजो-दड़ो"), "Mohenjo-daro", 27.33, 68.14, "city"),
    (("हड़प्पा",), "Harappa", 30.63, 72.86, "city"),
    (("लोथल",), "Lothal", 22.52, 72.25, "city"),
    (("धोलावीरा",), "Dholavira", 23.89, 70.21, "city"),
    (("सोमनाथ",), "Somnath", 20.89, 70.40, "city"),
    (("द्वारका",), "Dwarka", 22.24, 68.97, "city"),
    (("अहमदाबाद",), "Ahmedabad", 23.02, 72.57, "city"),
    (("सूरत",), "Surat", 21.17, 72.83, "city"),
    (("भरूच", "भड़ौच"), "Bharuch", 21.70, 72.98, "city"),
    (("खंभात", "कैम्बे"), "Khambhat", 22.31, 72.62, "city"),
    (("चंपानेर",), "Champaner", 22.49, 73.54, "city"),
    (("थट्टा",), "Thatta", 24.75, 67.92, "city"),
    (("उज्जैन", "उज्जयिनी"), "Ujjain", 23.18, 75.78, "city"),
    (("इंदौर",), "Indore", 22.72, 75.86, "city"),
    (("मांडू", "माण्डू", "मांडवगढ़"), "Mandu", 22.34, 75.40, "city"),
    (("भोपाल",), "Bhopal", 23.26, 77.41, "city"),
    (("साँची", "सांची"), "Sanchi", 23.48, 77.74, "city"),
    (("खजुराहो",), "Khajuraho", 24.85, 79.93, "city"),
    (("चित्तौड़", "चित्तौड़गढ़", "चित्तौड़गढ़"), "Chittorgarh", 24.89, 74.62, "city"),
    (("उदयपुर",), "Udaipur", 24.59, 73.71, "city"),
    (("हल्दीघाटी",), "Haldighati", 24.89, 73.70, "city"),
    (("जयपुर",), "Jaipur", 26.91, 75.79, "city"),
    (("आमेर", "आम्बेर"), "Amer", 26.99, 75.85, "city"),
    (("जोधपुर",), "Jodhpur", 26.24, 73.02, "city"),
    (("जैसलमेर",), "Jaisalmer", 26.91, 70.91, "city"),
    (("बीकानेर",), "Bikaner", 28.02, 73.31, "city"),
    (("अजमेर",), "Ajmer", 26.45, 74.64, "city"),
    (("रणथंभौर", "रणथम्भौर"), "Ranthambore", 26.02, 76.50, "city"),
    (("कुंभलगढ़", "कुम्भलगढ़"), "Kumbhalgarh", 25.15, 73.58, "city"),
    (("मुंबई", "बंबई", "बम्बई"), "Mumbai", 19.08, 72.88, "city"),
    (("पुणे", "पूना"), "Pune", 18.52, 73.86, "city"),
    (("रायगढ़",), "Raigad", 18.23, 73.44, "city"),
    (("प्रतापगढ़",), "Pratapgad", 17.94, 73.58, "city"),
    (("सिंहगढ़",), "Sinhagad", 18.37, 73.76, "city"),
    (("शिवनेरी",), "Shivneri", 19.20, 73.86, "city"),
    (("पन्हाला",), "Panhala", 16.81, 74.11, "city"),
    (("कोल्हापुर",), "Kolhapur", 16.70, 74.24, "city"),
    (("सतारा",), "Satara", 17.68, 74.00, "city"),
    (("औरंगाबाद",), "Aurangabad", 19.88, 75.34, "city"),
    (("दौलताबाद", "देवगिरि", "देवगिरी"), "Daulatabad", 19.94, 75.21, "city"),
    (("एलोरा",), "Ellora", 20.03, 75.18, "city"),
    (("अजंता",), "Ajanta", 20.55, 75.70, "city"),
    (("नागपुर",), "Nagpur", 21.15, 79.09, "city"),
    (("गोवा",), "Goa", 15.50, 73.91, "city"),
    # south
    (("बीजापुर", "विजयपुरा"), "Bijapur", 16.83, 75.71, "city"),
    (("गोलकोंडा", "गोलकुंडा"), "Golconda", 17.38, 78.40, "city"),
    (("हैदराबाद",), "Hyderabad", 17.39, 78.49, "city"),
    (("बीदर",), "Bidar", 17.91, 77.52, "city"),
    (("गुलबर्गा", "कलबुर्गी"), "Gulbarga", 17.33, 76.83, "city"),
    (("रायचूर",), "Raichur", 16.20, 77.36, "city"),
    (("हम्पी", "विजयनगर"), "Hampi (Vijayanagara)", 15.34, 76.46, "city"),
    (("तालिकोटा",), "Talikota", 16.47, 76.31, "city"),
    (("बादामी", "वातापी"), "Badami", 15.92, 75.68, "city"),
    (("ऐहोल",), "Aihole", 16.02, 75.88, "city"),
    (("मैसूर", "मैसूरु"), "Mysore", 12.30, 76.64, "city"),
    (("श्रीरंगपट्टनम", "श्रीरंगपटना"), "Srirangapatna", 12.42, 76.69, "city"),
    (("बेंगलुरु", "बंगलौर", "बैंगलोर"), "Bengaluru", 12.97, 77.59, "city"),
    (("चेन्नई", "मद्रास"), "Chennai", 13.08, 80.27, "city"),
    (("कांचीपुरम", "कांची"), "Kanchipuram", 12.83, 79.70, "city"),
    (("महाबलीपुरम", "मामल्लपुरम"), "Mamallapuram", 12.62, 80.19, "city"),
    (("तंजावुर", "तंजौर"), "Thanjavur", 10.79, 79.14, "city"),
    (("मदुरै",), "Madurai", 9.93, 78.12, "city"),
    (("रामेश्वरम",), "Rameswaram", 9.29, 79.31, "city"),
    (("कन्याकुमारी",), "Kanyakumari", 8.08, 77.54, "city"),
    (("कालीकट", "कोझिकोड"), "Calicut", 11.26, 75.78, "city"),
    (("कोच्चि", "कोचीन"), "Kochi", 9.93, 76.27, "city"),
    (("तिरुवनंतपुरम", "त्रिवेंद्रम"), "Thiruvananthapuram", 8.52, 76.94, "city"),
    (("श्रीरंगम",), "Srirangam", 10.86, 78.69, "city"),
    (("वारंगल",), "Warangal", 17.97, 79.59, "city"),
    (("मछलीपट्टनम",), "Machilipatnam", 16.19, 81.14, "city"),
    (("पांडिचेरी", "पुडुचेरी"), "Puducherry", 11.94, 79.81, "city"),
    # east
    (("पटना", "पाटलिपुत्र"), "Patna", 25.59, 85.14, "city"),
    (("नालंदा",), "Nalanda", 25.14, 85.44, "city"),
    (("बोधगया", "बोध गया"), "Bodh Gaya", 24.70, 84.99, "city"),
    (("वैशाली",), "Vaishali", 25.99, 85.13, "city"),
    (("राजगीर", "राजगृह"), "Rajgir", 25.03, 85.42, "city"),
    (("कोलकाता", "कलकत्ता"), "Kolkata", 22.57, 88.36, "city"),
    (("प्लासी", "पलासी"), "Plassey", 23.80, 88.25, "city"),
    (("मुर्शिदाबाद",), "Murshidabad", 24.18, 88.27, "city"),
    (("ढाका",), "Dhaka", 23.81, 90.41, "city"),
    (("चटगाँव", "चटगांव"), "Chittagong", 22.36, 91.78, "city"),
    (("पुरी", "जगन्नाथपुरी"), "Puri", 19.81, 85.83, "city"),
    (("कोणार्क",), "Konark", 19.89, 86.09, "city"),
    (("भुवनेश्वर",), "Bhubaneswar", 20.30, 85.82, "city"),
    (("कटक",), "Cuttack", 20.46, 85.88, "city"),
    (("गुवाहाटी",), "Guwahati", 26.14, 91.74, "city"),
    (("शिवसागर",), "Sivasagar", 26.98, 94.64, "city"),
    (("इम्फाल",), "Imphal", 24.82, 93.94, "city"),
    (("काठमांडू",), "Kathmandu", 27.72, 85.32, "city"),
    (("ल्हासा",), "Lhasa", 29.65, 91.17, "city"),
    # beyond India (travel stories)
    (("काबुल",), "Kabul", 34.53, 69.17, "city"),
    (("कंधार",), "Kandahar", 31.63, 65.71, "city"),
    (("गज़नी", "गजनी"), "Ghazni", 33.55, 68.42, "city"),
    (("हेरात",), "Herat", 34.35, 62.20, "city"),
    (("समरकंद",), "Samarkand", 39.65, 66.96, "city"),
    (("बुखारा",), "Bukhara", 39.77, 64.42, "city"),
    (("काशगर",), "Kashgar", 39.47, 75.99, "city"),
    (("मक्का",), "Mecca", 21.39, 39.86, "city"),
    (("मदीना",), "Medina", 24.47, 39.61, "city"),
    (("बग़दाद", "बगदाद"), "Baghdad", 33.31, 44.36, "city"),
    (("इस्फ़हान", "इस्फहान"), "Isfahan", 32.65, 51.67, "city"),
    (("होर्मुज़", "होर्मुज"), "Hormuz", 27.10, 56.45, "city"),
    (("अदन",), "Aden", 12.79, 45.02, "city"),
    (("मस्कट",), "Muscat", 23.59, 58.38, "city"),
    (("कोलंबो",), "Colombo", 6.93, 79.86, "city"),
    (("अनुराधापुर",), "Anuradhapura", 8.31, 80.40, "city"),
    (("माले",), "Male", 4.18, 73.51, "city"),
    (("मलक्का",), "Malacca", 2.19, 102.25, "city"),
    (("पगान", "बागान"), "Bagan", 21.17, 94.86, "city"),
    (("मांडले",), "Mandalay", 21.97, 96.08, "city"),
    (("रंगून", "यांगून"), "Yangon", 16.84, 96.17, "city"),
    (("अंगकोर",), "Angkor", 13.41, 103.87, "city"),
    (("अयुत्थया",), "Ayutthaya", 14.35, 100.57, "city"),
    (("बीजिंग", "पेकिंग", "ख़ानबालिक", "खानबालिक"), "Beijing", 39.90, 116.40, "city"),
    (("क्वांगझोउ", "कैंटन"), "Guangzhou", 23.13, 113.26, "city"),
    (("ज़ैतून", "क्वानझोउ"), "Quanzhou", 24.87, 118.68, "city"),
    # regions (glow instead of a pin)
    (("चीन",), "China", 34.0, 108.0, "region"),
    (("फ़ारस", "फारस", "ईरान"), "Persia", 32.0, 53.0, "region"),
    (("अरब",), "Arabia", 24.0, 45.0, "region"),
    (("श्रीलंका", "लंका", "सीलोन"), "Sri Lanka", 7.8, 80.7, "region"),
    (("बंगाल",), "Bengal", 23.5, 88.5, "region"),
    (("दक्कन",), "Deccan", 17.5, 77.0, "region"),
    (("पंजाब",), "Punjab", 31.0, 74.5, "region"),
    (("राजपूताना", "राजस्थान"), "Rajputana", 26.5, 73.5, "region"),
    (("गुजरात",), "Gujarat", 22.5, 71.5, "region"),
    (("मालवा",), "Malwa", 23.0, 76.0, "region"),
    (("कश्मीर",), "Kashmir", 34.0, 75.0, "region"),
    (("सिंध",), "Sindh", 26.0, 68.5, "region"),
    (("अफ़ग़ानिस्तान", "अफगानिस्तान"), "Afghanistan", 34.0, 66.0, "region"),
    (("तिब्बत",), "Tibet", 31.0, 88.0, "region"),
    (("बर्मा", "म्यांमार"), "Burma", 21.0, 96.0, "region"),
    (("नेपाल",), "Nepal", 28.2, 84.0, "region"),
    (("कलिंग",), "Kalinga", 20.3, 85.5, "region"),
    (("अवध",), "Awadh", 26.8, 81.5, "region"),
    (("मगध",), "Magadha", 25.0, 85.5, "region"),
    (("कोंकण",), "Konkan", 17.0, 73.4, "region"),
    (("मालाबार",), "Malabar", 11.0, 75.9, "region"),
    (("असम",), "Assam", 26.2, 92.5, "region"),
]

_NUKTA = str.maketrans({"़": None})
_SUFFIX = ("ों", "ो", "े", "ें")


def norm(word: str) -> str:
    w = unicodedata.normalize("NFC", str(word)).translate(_NUKTA)
    return re.sub(r"[\"“”'‘’,।.!?;:()\[\]…—–\-]+", "", w).strip().lower()


_INDEX: dict[str, int] = {}
for _i, (_names, *_rest) in enumerate(PLACES):
    for _n in _names:
        _INDEX[norm(_n)] = _i


def find(text: str) -> list[dict]:
    """Places named in a sentence, in the order they are spoken. Each: name (as spoken), english, lat, lon, kind."""
    words = [w for w in re.split(r"\s+", str(text)) if w]
    found, seen = [], set()
    k = 0
    while k < len(words):
        hit = None
        for span in (3, 2, 1):
            if k + span > len(words):
                continue
            raw = " ".join(words[k:k + span])
            key = norm(raw)
            idx = _INDEX.get(key)
            if idx is None and span == 1:
                # hyphenated forms such as "दिल्ली-सल्तनत" or "किला-मऊ"
                for part in re.split(r"[-–]", raw):
                    idx = _INDEX.get(norm(part))
                    if idx is not None:
                        raw = part
                        break
            if idx is not None:
                hit = (idx, raw, span)
                break
        if hit:
            idx, raw, span = hit
            if idx not in seen:
                names, en, lat, lon, kind = PLACES[idx]
                found.append({"name": norm(raw) and re.sub(r"[\"“”'‘’,।.!?;:()]+", "", raw),
                              "english": en, "lat": lat, "lon": lon, "kind": kind, "word_index": k})
                seen.add(idx)
            k += span
        else:
            k += 1
    return found
