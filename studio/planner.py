"""Topic selection, fact research, script/shot planning and self-critique."""
import datetime as dt
import difflib
import json
import random
import re

from . import llm, simple_story, viral, youtube_ready
from .config import DATA, ROOT

HISTORY = DATA / "history.json"


# ---------------------------------------------------------------- history
def load_history() -> list[dict]:
    if HISTORY.exists():
        return json.loads(HISTORY.read_text(encoding="utf-8"))
    return []


def save_history(items: list[dict]) -> None:
    HISTORY.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def record(entry: dict) -> None:
    items = [i for i in load_history() if i.get("id") != entry.get("id")]
    items.append(entry)
    save_history(items)


def _norm(s: str) -> str:
    # v4.4.1: keep Devanagari vowel signs (\W treats them as separators and chops Hindi words apart)
    return re.sub(r"[^\w\u0900-\u097F]+", " ", str(s).lower()).strip()


def _similar(a: str, b: str) -> bool:
    return difflib.SequenceMatcher(None, _norm(a), _norm(b)).ratio() > 0.72


class NoTopic(RuntimeError):
    """No new topic could be found. Nothing was prepared, so there is nothing to resume."""


def _ideas(data) -> list[dict]:
    """v4.4.1: read topic ideas from any answer shape: {"ideas": [...]}, {"topics": [...]}, a bare list,
    one idea object, or plain strings."""
    if isinstance(data, dict):
        lists = [v for v in data.values() if isinstance(v, list)]
        if isinstance(data.get("ideas"), list):
            items = data["ideas"]
        elif isinstance(data.get("topic"), str) and data["topic"].strip():
            items = [data]
        elif lists:
            items = max(lists, key=len)
        else:
            items = []
    elif isinstance(data, list):
        items = data
    else:
        items = []
    out = []
    for it in items:
        if isinstance(it, str) and it.strip():
            out.append({"topic": it.strip()})
        elif isinstance(it, dict):
            t = it.get("topic") or it.get("title") or it.get("idea") or ""
            if isinstance(t, str) and t.strip():
                out.append({**it, "topic": t.strip()})
    return out


def _file_topics(path) -> list[str]:
    if not path.exists():
        return []
    return [t.strip() for t in path.read_text(encoding="utf-8").splitlines() if t.strip() and not t.strip().startswith("#")]


def topic_stock(cfg) -> dict:
    """How many unused topics are left in topics.txt and in the built-in reserve (shown in the app)."""
    from . import topic_bank
    hist = load_history()
    used = [u for h in hist for u in (h.get("topic", ""), h.get("title", "")) if u]
    fresh = lambda ts: [t for t in ts if not any(_similar(t, u) for u in used)]
    listed = _file_topics(ROOT / "topics.txt")
    return {"file_total": len(listed), "file_left": len(fresh(listed)),
            "reserve_left": len(fresh(topic_bank.for_niche(cfg)))}


# ---------------------------------------------------------------- topics
def pick_topic(cfg, log=print) -> dict:
    hist = load_history()
    used = [h.get("topic", "") for h in hist] + [h.get("title", "") for h in hist]
    formats = cfg["channel"].get("formats") or ["untold story"]
    recent_formats = [h.get("format") for h in hist[-len(formats) + 1:]] if len(formats) > 1 else []
    # v4.4: two config names can share one story structure; never repeat the STRUCTURE of the last 2 videos
    recent_shapes = {viral.canonical(f) for f in [h.get("format") for h in hist[-2:]] if f}
    if simple_story.enabled(cfg):  # v5.2: History tells one story in time order, never a myth-vs-fact debate
        formats = simple_story.story_formats(formats, viral.canonical)
        recent_shapes = set()
    fresh = [f for f in formats if f not in recent_formats and viral.canonical(f) not in recent_shapes]
    fmt = random.choice(fresh or [f for f in formats if f not in recent_formats] or formats)

    tc = cfg.get("trends", {})
    hist_today = [h for h in hist if str(h.get("date", "")).startswith(dt.date.today().strftime("%Y%m%d"))]
    # v2.6: one video a day (the first) may come from today's trends; topics.txt is used for the rest
    try_trend = tc.get("enabled", True) and len(hist_today) < int(tc.get("trend_videos_per_day", 1))

    is_new = lambda t: t and not any(_similar(t, u) for u in used if u)
    listed = _file_topics(ROOT / "topics.txt")
    if not try_trend:
        for t in listed:
            if is_new(t):
                return {"topic": t, "format": fmt, "source": "topics.txt"}
        if listed:
            log(f"• topics.txt: all {len(listed)} topics are already used; asking the AI for new ideas")

    ch = cfg["channel"]
    trend_block = ""
    if try_trend:
        try:
            from . import trends
            trend_block = trends.prompt_block(cfg, log)
        except Exception as exc:  # trends are a bonus; never let them stop the run
            log(f"• Trends unavailable ({str(exc)[:120]}); using the niche only")
    system = ("You are a YouTube Shorts topic strategist. You pick specific, surprising, factual topics "
              "that a viewer can learn something real from in under a minute.")
    rejected: list[str] = []
    why = []
    # v4.4.1: two tries on different model chains (cheap checker first, then the writer), then the list, then
    # the built-in reserve. Each try sees what was rejected, so it does not suggest the same ideas again.
    for attempt, role in enumerate(("check", "write"), 1):
        avoid = used[-80:] + rejected[-24:]
        user = f"""Channel niche: {ch['niche']}
Audience: {ch.get('audience', '')}
Story format to use: {fmt}
{trend_block}
Already covered (do NOT repeat or closely paraphrase): {json.dumps(avoid, ensure_ascii=False)}
Give {8 if attempt == 1 else 12} fresh, specific topic ideas (a person, event, place, object or decision, never generic),
each verifiable from reputable sources. {"Each idea is a real event with a clear story (a person, what they wanted, what went wrong, how it ended), never a debate about whether something happened. " if simple_story.enabled(cfg) else ""}For "a day in the life" pick only people whose day is described by a
first-hand account (a traveller, courtier or chronicle). {"Pick less famous people, places and events than before. " if attempt > 1 else ""}Put the strongest idea first (most curiosity for an Indian viewer).
Return JSON: {{"ideas": [{{"topic": "...", "angle": "...", "trend": "trending search it ties to, or empty"}}]}}"""
        try:
            data, _, label = llm.generate(cfg, system, user, log=log, role=role)
        except Exception as exc:
            why.append(f"the AI was not available ({str(exc)[:160]})")
            log(f"• Topic ideas, try {attempt}: AI not available: {str(exc)[:160]}")
            continue
        ideas = _ideas(data)
        if not ideas:
            why.append("the AI answer had no ideas")
            log(f"• Topic ideas, try {attempt}: the answer had no ideas")
            continue
        for idea in ideas:
            t = idea["topic"]
            if is_new(t):
                return {"topic": t, "angle": idea.get("angle", "") if isinstance(idea.get("angle"), str) else "",
                        "format": fmt, "source": label,
                        "trend": idea.get("trend", "") if isinstance(idea.get("trend"), str) else ""}
        rejected += [i["topic"] for i in ideas]
        why.append(f"all {len(ideas)} AI ideas repeated earlier videos")
        log(f"• Topic ideas, try {attempt}: all {len(ideas)} ideas repeated earlier videos")

    if try_trend:  # nothing new from ideas: fall back to the list
        for t in listed:
            if is_new(t):
                return {"topic": t, "format": fmt, "source": "topics.txt"}
    from . import topic_bank
    reserve = [t for t in topic_bank.for_niche(cfg) if is_new(t)]
    if reserve:
        t = random.choice(reserve[:8])
        log(f"• Using a reserve topic ({len(reserve)} left): {t}")
        return {"topic": t, "format": fmt, "source": "reserve"}
    listed_note = (f"all {len(listed)} topics in topics.txt are used" if listed else "topics.txt has no topics")
    raise NoTopic(f"No new topic found: {listed_note}, and {'; '.join(why) or 'the AI gave no ideas'}. "
                  "Add a few topics to topics.txt (one per line) and press AUTO again. Nothing was prepared")


# ---------------------------------------------------------------- research + plan
RESEARCH_SYS = """You are a meticulous history and science fact-checker. Use search. Collect only facts that
reputable sources agree on (official institutions, academic work, established publications).
Mark anything disputed or legendary as such. Never invent quotes, numbers or dates."""

PLAN_SYS = """You are an award-winning YouTube Shorts writer and visual director.
You write ORIGINAL narration that teaches something real, with a scroll-stopping hook in the first sentence
(under 12 words) that states a SPECIFIC surprising claim with a name, number or stakes (e.g. 'एक मराठा
एडमिरल से अंग्रेज़, पुर्तगाली और डच तीनों डरते थे'). BANNED openings: 'क्या आप जानते हैं', 'आज हम',
'इस वीडियो में', 'दोस्तों', 'In this video', 'Did you know'. A fast story arc with one clear payoff, and a
last line that is ONE complete, grammatical sentence that loops back to the hook (v4.4: the comment question
goes in pinned_comment, e.g. 'आपके हिसाब से असली हीरो कौन था?'). Never end on a half sentence.
Short spoken sentences. No filler, no clickbait that the video does not deliver, no invented facts.
Disputed or legendary details (famous dialogues, folk stories, exact numbers from ballads) must be framed as such
in the narration itself ('कहा जाता है...', 'legend says...'), never stated as hard fact.
Each scene is one or two short spoken sentences (6-16 words, about 3-6 seconds) with one distinct, specific
visual; the studio adds camera cuts inside longer scenes, so the picture still changes often. Scene 1 must have the most striking image of the whole video: a bright,
high-contrast close-up of a face or a dramatic action moment, never a dark empty landscape.
Light every image so faces and the subject read clearly on a phone (dramatic but not murky); mix close-ups,
medium shots and wide shots, and never repeat the same framing twice in a row. Image prompts are in ENGLISH and
describe subject, action, period-accurate clothing/objects, setting, camera angle and lens, lighting and mood;
vertical 9:16 composition with the subject in the centre-upper area; never text, letters, logos or watermarks.
Scene 1 prompt: keep empty sky or background in the top 15% of the frame (the hook title sits there) and the face
in the middle third. Never show the hero as a statue, idol or garlanded murti, and never more than one scene of
a book, scroll, letter or map. Match geography exactly (a river is a river, not an ocean with surf) and dress
every person in clothing, uniforms, ships and weapons of the exact decade and region; no wigs or uniforms from
another century, no steamships or motor boats before the 1800s. Every scene image must SHOW what its sentence
says (a number of ships captured = a ship being boarded, not an open book).
Sound like a documentary: give each scene a delivery that fits the story arc (curious or tense build-up,
dramatic or reveal at the payoff, somber for deaths), a quiet ambience bed and at most one sound effect
where it adds drama; ambience should usually stay the same across scenes in the same place.
Write for the EAR, like a person telling a friend a gripping story: real questions end with "?" and start
with क्या/क्यों/कैसे/कौन; use "..." before a reveal, "—" for a dramatic beat, a short exclamation where it
earns it, and commas and full stops where the narrator should breathe. Vary sentence length.
Shot variety: never two consecutive scenes with the same shot type; the main character appears in at most
4 scenes and never in the same pose twice; at least half the scenes show the place, the action, crowds,
objects, maps-like aerial views or details instead of a character portrait.
The video must feel like live footage, not a slideshow: design image prompts with natural moving elements
(torch or fire light, smoke, mist, dust in light beams, rain, flowing water, embers) where the story allows,
and list exactly those in "fx" (fire only if flames are in the picture; flicker for candle/torch-lit faces).
Add an info_card for 3-5 scenes that introduce a date, place or person, so viewers learn and remember facts.
Every name, title, date and number in narration AND info cards must come from the research notes; if the
notes do not give it, leave it out (say 'उस समय' instead of a date you are unsure of).
For epics, temples and faith topics: clearly separate belief from evidence ('मान्यता है...', 'पुरातत्व
बताता है...'), stay respectful, and show temples, places, carvings, paintings and devotees instead of photoreal
faces of deities. Never mock any faith or community.
Hindi must be natural and grammatical (e.g. 'लाचित का जल-जाल', not 'लाचित की जल जाल').
Use visual='stock' only for scenes a real modern stock clip shows honestly (landscapes, nature, a fort as it
stands today, sky, water, a city); otherwise visual='ai'. Return valid JSON only."""
PLAN_SYS += youtube_ready.WRITER_RULES
# v4.3: back to the storytelling style. The v4.0 rules made the writer stack checked figures one after another
# (video 3: 1618, 5 o'clock, 20 lakh, 12 gaz, 12 elephants, 10 kilo, 5 tonnes) and it was hard to follow.
PLAN_SYS += """
STORY FIRST (this matters more than any single fact):
- Tell ONE story, not a list of facts. Pick one person (or one group) who wants something or faces a problem,
  and let each scene follow from the one before it (then... but... so... and then...). A viewer who hears it once
  must be able to retell it.
- Simple spoken Hindi, the way people talk at home (हिंदुस्तानी), not textbook or court language. If an old word
  is needed (दीवान-ए-ख़ास, फ़रमान, जागीर), explain it in the same sentence in plain words, or use the plain word.
- At most 3 numbers in the whole video, only the ones that change how the story feels. Say other amounts in
  words a child understands ('इतना सोना कि...', 'हाथियों की लंबी कतार').
- At most one new name per scene; call people by one name and keep it the same.
- Every image matches its sentence, and the story's people stay the same people from scene to scene.
"""

# v4.9: the July 1788 Red Fort video was well made but hard to follow by ear: a "but" with nothing before it to
# contrast, a source sentence in the middle of the action ("सदाशिव दिनकर के पत्र से इस घटना का पता चलता है"), the
# rescue told before the chaos it ended, a moral nobody had set up, and an ending that only repeated the hook.
SCRIPT_FLOW = """
CINEMATIC FLOW (v4.9, this overrides any rule above that conflicts with it):
- Write the whole narration first as ONE continuous story, the way a film narrator tells it, then cut it into
  scenes. Read it aloud in your head: every sentence must follow from the one before it, so a viewer who hears it
  once can retell it in order.
- Strict time order: setting -> who wants what -> what goes wrong -> the turn -> the climax -> what it changed.
  Never jump back, never tell the rescue before the danger, never repeat a step.
- Link the sentences with plain joining words where they fit (फिर, तभी, उसी रात, लेकिन, इसलिए, आख़िरकार, कुछ
  ही दिनों में). Use लेकिन/पर/मगर only for a real contrast with the line just before. Every वह/उसने/उन्होंने
  must point to the person named in the line just before; otherwise say the name.
- Simple everyday Hindi, short clear sentences, one idea per sentence. No court or textbook words unless
  explained in the same sentence.
- Introduce each person once with who they are ('शाह आलम, दिल्ली का बूढ़ा मुग़ल बादशाह'), then keep the same name.
- Cinematic: open inside a vivid moment (sound, light, a face), keep the tension rising, slow down for the
  climax, and let the last two lines land the consequence.
- Sources never stop the story. Do NOT write a separate sentence like 'X के पत्र से इस घटना का पता चलता है'.
  If a witness matters, weave them into a story sentence ('दरबार के अख़बार-नवीस ने लिखा कि उस रात...') or
  put the source in an info_card and the description only.
- No moral or lesson line that the story did not build up to. The takeaway is optional in the narration: speak it
  only if it is the natural last beat of this story; otherwise put it in the description.
- The last line closes THIS story (what happened in the end, or what it changed) as one complete sentence. It may
  echo a word from the hook when that sounds natural, but never just repeat the hook, its date or 'यहीं से
  शुरू हुआ'.
- (v5.0) Use a Hindi idiom only in its full, standard form ('वहाँ परिंदा भी पर नहीं मार सकता था'), never half of
  it or mixed with another sentence.
- (v5.0) Small vivid details (a hidden tool, a signal, a disguise, an exact day) must be in the research notes as
  documented fact. A detail that only popular tales tell is said as a tale ('कहा जाता है कि ...'), at most twice
  per video; if unsure, leave it out.
- Cover the complete story or topic: a viewer must not be left asking 'फिर क्या हुआ?'.
"""
PLAN_SYS += SCRIPT_FLOW


def _plan_sys(cfg) -> str:
    """v5.2: the writer's rules, plus the simple-story rules unless [script] simple_story = false."""
    return PLAN_SYS + (simple_story.RULES if simple_story.enabled(cfg) else "")

PLAN_SCHEMA = """{
 "title": "curiosity title under 60 characters, no ALL CAPS, no false promises",
 "title_options": ["3 different honest titles under 60 characters; the first is the same as title"],
 "title_en": "honest English version of the title, under 60 characters",
 "description_en": "one English sentence describing the video",
 "takeaway": "the channel's own one-line insight (why it matters / what people get wrong); spoken in the last scene only if it is the story's natural ending, otherwise used in the description",
 "retention": {"open_loop_scene": "scene number (1-3) where the viewer's question is opened",
               "rehook_scene": "scene number of the mid-video twist", "loop_ending": "true if the last line flows back into the first"},
 "hook": "first sentence, under 10 words, the strongest of hook_options",
 "hook_options": ["3 different hooks of different types; the first is the same as hook"],
 "angle": "one sentence: what this video shows that others on the topic do not",
 "hook_overlay": "3-6 word on-screen text for the first 3 seconds, in the script language, a bold specific claim, grammatical",
 "description": "2-3 sentence YouTube description in the script language",
 "tags": ["8-12 search tags"],
 "hashtags": ["#shorts", "3-4 more"],
 "period": "era and place for every image, e.g. 'September 1897, Samana Ridge, North-West Frontier, British India'",
 "character_sheet": "if a main person appears: fixed English description of face, age, build, hair, clothing, used in every prompt with them; else empty",
 "people": [{"name": "the person's name exactly as written in the narration", "name_en": "English name", "look": "fixed English look: age, face, beard, turban or headgear, clothing of their era and rank, one detail"}],
 "scenes": [
   {"narration": "1-2 spoken sentences in the script language",
    "visual": "ai, stock or archival (archival: at most one scene, a real place/artefact/painting that still exists)",
    "archival_query": "only for visual=archival: 3-6 English words naming the real place/object exactly",
    "evidence": "the research-note sentence this line is based on, copied word for word; '' for pure scene-setting",
    "image_prompt": "detailed English prompt; name the real building or place where it happened (e.g. 'inside the Lal Mahal palace in Pune', not a tent camp) and dress people for their era and rank",
    "stock_query": "2-4 English words for stock search, only when visual is stock",
    "shot": "extreme close-up | close-up | medium | wide | aerial | detail of an object",
    "motion": "zoom_in | zoom_out | pan_left | pan_right | pan_up",
    "has_main_character": true,
    "delivery": "calm | curious | tense | dramatic | reveal | energetic | somber",
    "ambience": "2-4 English words for a background sound bed, e.g. 'mountain wind night', or empty",
    "sfx": "2-3 English words for one sound effect that fits this beat, e.g. 'sword unsheathe', or empty",
    "fx": ["living-motion effects actually visible in this image, from: fire, embers, smoke, fog, rain, dust, flicker, water, sparks; [] if none"],
    "info_card": "short on-screen fact label when the scene introduces a date, place, person or number, e.g. '1193 ई. • नालंदा, बिहार'; else empty",
    "explain": {"type": "date|stat|place|callout|quote|source|legend|keyword|question|versus|intro|chapter or empty",
                "text": "2-6 words copied EXACTLY from this scene's narration to animate on screen (versus: 'left | right')",
                "sub": "optional label copied from the narration, or ''",
                "anchor": "the narration word when the graphic appears",
                "target": "subject|face|none"}}
 ],
 "music_mood": "epic | mystery | emotional | tense | inspiring | calm",
 "pinned_comment": "a genuine question for viewers in the script language, to pin under the video",
 "claims_to_verify": ["each factual claim in the script"]
}"""

CRITIC_SYS = """You are a strict YouTube Shorts editor and critic. Score the plan honestly out of 10
for: hook strength (would a viewer stop scrolling in 1.5 s?), clarity, pacing, originality and real
value to the viewer, visual variety, and factual risk. Low scores are expected for generic or bland work.
Treat as problems: legends or famous dialogues stated as plain fact (accuracy_risk at least medium),
a scene-1 image prompt that is dark, empty or slow, two consecutive scenes with the same framing,
any scene narration over 18 words, an ending that does not close the story,
a generic opening ('क्या आप जानते हैं', 'आज हम'), grammar mistakes in Hindi (check hook, hook_overlay and the last
line word by word), any name, title, date or number that is NOT in the research notes (accuracy_risk high), and
image prompts with anachronisms, wrong geography, statues/idols of the hero, or a visual that does not show
what the sentence says.
v4.3 clarity: score "clarity" low (under 7) when the script is a list of facts instead of one story, has more
than 3 numbers, uses court/textbook words a 12-year-old would not understand without explanation, or announces a
twist ('असली कहानी यहाँ से शुरू होती है') that never comes.
v4.9 flow: read the narration aloud line by line and score "flow" out of 10. Score it under 7 when a line does not
follow from the one before, the events are out of time order, लेकिन/पर/मगर starts a line with nothing to contrast,
a वह/उसने has no clear person, a sentence about a source interrupts the story, a moral appears that the story did
not build up, the ending only repeats the hook, or the story stops before it is complete. Name each such line in
"problems" and give the rewritten line in "fixes"."""
CRITIC_SYS += youtube_ready.CRITIC_RULES


def research(cfg, topic: dict, log=print) -> dict:
    if not cfg["llm"].get("gemini_search_grounding", True):
        return {"notes": "", "sources": [], "grounded": False}
    cache = DATA / "cache" / ("research_" + re.sub(r"\W+", "_", topic["topic"])[:60] + ".json")
    if cache.exists():
        log("  research loaded from cache")
        return json.loads(cache.read_text(encoding="utf-8"))
    user = f"""Topic: {topic['topic']}
Angle/format: {topic.get('angle', '')} {topic['format']}
List 10-15 key verified facts (with dates, names, numbers) useful for a 50-second story, then a list of
disputed/legendary points. Name any eyewitness account, inscription or chronicle behind the key facts (author,
year), and quote what it actually says for daily habits, amounts and times. Then, in 3-4 lines, the human story:
who wanted what, what stood in the way, what happened and what changed. Plain text."""
    try:
        text, sources, label = llm.generate(cfg, RESEARCH_SYS, user, want_json=False, search=True, log=log)
        if not isinstance(text, str):
            text = json.dumps(text, ensure_ascii=False)
        res = {"notes": text, "sources": sources, "grounded": bool(sources), "provider": label}
    except Exception as e:
        log(f"  ! web research unavailable: {str(e)[:160]}")
        res = {"notes": "", "sources": [], "grounded": False}
    if not res["grounded"] and cfg.get("quality", {}).get("wikipedia_fallback", True):
        # v4.4: Gemini search busy or out of quota -> Wikipedia articles become the research notes
        from . import evidence
        ev = evidence.gather([topic["topic"]] + ([topic["angle"]] if topic.get("angle") else []),
                             langs=("en", evidence.LANG_CODES.get(cfg["channel"].get("language", "").lower(), "en")))
        if ev.get("sources"):
            log(f"  research from {len(ev['sources'])} Wikipedia article(s) (web search unavailable)")
            res = {"notes": (res.get("notes") or "") + "\n\n" + ev["text"][:9000], "sources": ev["sources"],
                   "grounded": True, "provider": "wikipedia"}
    if res["grounded"]:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return res


def plan(cfg, topic: dict, notes: dict, log=print, avoid: str = "") -> dict:
    ch = cfg["channel"]
    n = int(cfg["images"].get("scenes", 8))
    words = word_budget(cfg)
    user = f"""Write a YouTube Short.
Topic: {topic['topic']}
Story format: {topic['format']} {('- ' + topic['angle']) if topic.get('angle') else ''}
{viral.prompt_block(topic['format']) if cfg.get('viral', {}).get('enabled', True) else ''}
Script language: {ch['language']} (natural spoken {ch['language']}, as a popular creator would say it)
Audience: {ch.get('audience', '')}
Length: {words} words total across exactly {n} scenes (about {cfg['quality'].get('target_seconds', 40)} seconds spoken). Tell the complete story in that time, with no filler.
Visual style for every image prompt: {ch.get('visual_style', '')}
Research notes (use only these facts if present; otherwise only well-established facts):
{notes.get('notes', '')[:6000] or '(none - stick to widely documented facts and flag uncertainty)'}
{avoid}

Return JSON exactly in this shape:
{PLAN_SCHEMA}"""
    data, _, label = llm.generate(cfg, _plan_sys(cfg), user, log=log)
    data = normalize_plan(data, int(cfg["images"].get("scenes", 8)))
    data["_provider"] = label
    return data


def critique(cfg, data: dict, log=print, notes: str = "", recent_titles=()) -> dict:
    recent = " / ".join(list(recent_titles)[-10:]) or "(none yet)"
    user = f"""Research notes (the ONLY trusted facts):
{notes[:4000] or '(none)'}

Recent titles on this channel: {recent}
{"Clarity (v5.2): a script that argues whether the story is true, names historians, books or records in the voice, or uses court words is hard to follow by ear: rate clarity 6 or lower and say which lines." if simple_story.enabled(cfg) else ""}
Plan to review:
{json.dumps({k: v for k, v in data.items() if not k.startswith('_')}, ensure_ascii=False)[:9000]}

Return JSON: {{"score": 0-10 overall, "hook": 0-10, "clarity": 0-10, "originality": 0-10,
"visual_variety": 0-10, "retention": 0-10, "value": 0-10, "flow": 0-10, "accuracy_risk": "low|medium|high",
"ad_safety": "full|limited|none", "best_hook": "copy the strongest of hook_options exactly",
"problems": ["..."],
"fixes": ["concrete rewrite instructions"]}}"""
    res, _, _ = llm.generate(cfg, CRITIC_SYS, user, log=log, role="check")
    for k in ("problems", "fixes"):
        v = res.get(k, [])
        res[k] = [v] if isinstance(v, str) else [str(x) for x in v] if isinstance(v, list) else []
    try:
        res["score"] = float(res.get("score", 0) or 0)
    except (TypeError, ValueError):
        res["score"] = 0.0
    rating = str(res.get("ad_safety") or "full").strip().lower()
    res["ad_safety"] = rating if rating in ("full", "limited", "none") else "full"
    return res


def revise(cfg, data: dict, review: dict, log=print) -> dict:
    user = f"""Improve this Shorts plan using the editor's notes. Keep the same JSON shape, language and
scene count. Make the hook sharper and fix every problem.
Editor notes: {json.dumps(review, ensure_ascii=False)}
Plan: {json.dumps({k: v for k, v in data.items() if not k.startswith('_')}, ensure_ascii=False)}"""
    new, _, label = llm.generate(cfg, _plan_sys(cfg), user, log=log)
    new = normalize_plan(new, int(cfg["images"].get("scenes", 8)))
    if len(new.get("scenes", [])) < 3:  # a broken revision must never replace a working plan
        return data
    for k, v in data.items():
        if k.startswith("_"):
            new.setdefault(k, v)
    new["_provider"] = label
    return new


def word_budget(cfg) -> str:
    """Hindi edge-tts speaks about 2.4-2.6 words a second, so 40 s = ~95-105 words."""
    secs = float(cfg["quality"].get("target_seconds", 40))
    rate = {"Hindi": 2.5, "Marathi": 2.2, "English": 2.6}.get(cfg["channel"]["language"], 2.5)
    hi = int(secs * rate)
    return f"{hi - 15}-{hi}"


BANNED_OPENINGS = ["क्या आप जानते", "आज हम", "इस वीडियो", "दोस्तों", "in this video", "did you know"]


MOTIONS = ["zoom_in", "pan_up", "zoom_out", "pan_left", "pan_right"]
SHOTS = ["close-up", "wide", "medium", "detail of an object", "aerial"]


def _as_list(v):
    if v is None:
        return []
    if isinstance(v, str):
        return [x.strip() for x in re.split(r"[,;]", v) if x.strip()]
    return [str(x) for x in v] if isinstance(v, list) else []


def normalize_plan(data, n: int) -> dict:
    """Coerces whatever a model returned into the shape the pipeline needs, and fixes the scene count."""
    if not isinstance(data, dict):
        data = {}
    for k in ("plan", "video", "short", "result"):  # some models wrap the answer
        if isinstance(data.get(k), dict) and "scenes" in data[k] and "scenes" not in data:
            data = {**data[k]}
    scenes = []
    for s in data.get("scenes") or []:
        if isinstance(s, str):
            s = {"narration": s}
        if not isinstance(s, dict):
            continue
        narr = s.get("narration") or s.get("text") or s.get("line") or ""
        if not isinstance(narr, str) or not narr.strip():
            continue
        s["narration"] = narr.strip()
        s.setdefault("visual", "ai")
        if not isinstance(s.get("image_prompt"), str) or len(s.get("image_prompt", "")) < 10:
            s["image_prompt"] = s.get("visual_description") or s.get("prompt") or s["narration"]
        s["fx"] = [f.lower() for f in _as_list(s.get("fx"))]
        for k in ("ambience", "sfx", "info_card", "stock_query", "delivery", "shot", "motion", "evidence",
                  "archival_query"):
            if not isinstance(s.get(k), str):
                s[k] = "" if k != "motion" else "zoom_in"
        s["has_main_character"] = bool(s.get("has_main_character"))
        if s.get("visual") not in ("ai", "stock", "archival"):
            s["visual"] = "ai"
        if s["visual"] == "archival" and not s["archival_query"].strip():
            s["visual"] = "ai"
        scenes.append(s)
    seen_archival = False  # v4.0: one real photo per video at most
    for s in scenes:
        if s.get("visual") == "archival":
            if seen_archival:
                s["visual"] = "ai"
            seen_archival = True
    # too few scenes (weaker models ignore the count): split multi-sentence scenes into separate beats
    i = 0
    while len(scenes) < n and i < len(scenes):
        parts = [p.strip() for p in re.findall(r"[^.!?।]+[.!?।]*", scenes[i]["narration"]) if p.strip()]
        if len(parts) >= 2:
            half = len(parts) // 2
            a, b = dict(scenes[i]), dict(scenes[i])
            a["narration"], b["narration"] = " ".join(parts[:half]), " ".join(parts[half:])
            b["shot"] = SHOTS[(SHOTS.index(a["shot"]) + 1) % len(SHOTS)] if a.get("shot") in SHOTS else "close-up"
            b["motion"] = MOTIONS[(MOTIONS.index(a["motion"]) + 2) % len(MOTIONS)] if a.get("motion") in MOTIONS \
                else "zoom_out"
            b["info_card"] = ""
            b["image_prompt"] = f"{b['shot']} view, a different angle of: {a['image_prompt']}"
            scenes[i:i + 1] = [a, b]
        else:
            i += 1
    data["scenes"] = scenes
    for k in ("tags", "hashtags", "claims_to_verify"):
        data[k] = _as_list(data.get(k))
    # v3.9: titles can contain commas, so they are never split
    opts = data.get("title_options")
    opts = [opts] if isinstance(opts, str) else opts if isinstance(opts, list) else []
    data["title_options"] = [str(o).strip() for o in opts if str(o).strip()][:3]
    if not isinstance(data.get("retention"), dict):
        data["retention"] = {}
    data["takeaway"] = data["takeaway"].strip() if isinstance(data.get("takeaway"), str) else ""
    for k in ("title", "hook", "description", "hook_overlay", "character_sheet", "period", "music_mood",
              "pinned_comment", "title_en", "description_en"):
        if not isinstance(data.get(k), str):
            data[k] = "" if not data.get(k) else str(data[k])
    data["people"] = [{"name": str(p.get("name") or "").strip()[:40], "name_en": str(p.get("name_en") or "").strip()[:40],
                       "look": str(p.get("look") or "").strip()[:300]}
                      for p in (data.get("people") or []) if isinstance(p, dict) and p.get("name") and p.get("look")][:4]
    return data


FACT_SYS = """You are a fact-checker for a history/education channel. Use search. For each claim decide:
supported (reputable sources agree), disputed (sources disagree or it is a legend/folk account),
or unsupported (no reliable source or wrong). Be strict about numbers, dates, quotations and WHO did what:
who appointed whom, which king ruled when, who commanded which army, which countries fought which battle.
A claim with one wrong name or date is unsupported. Check on-screen labels (dates/places) too.
A daily habit, clock time, amount or currency that no source states is unsupported, and so is a currency or
title from another period or region. A folk-tale figure stated as plain history is disputed."""


def fact_check(cfg, data: dict, log=print, topic_text: str = "") -> dict:
    # v2.6: check every spoken line and on-screen text, not only the claims the writer chose to list
    claims = [s.get("narration", "") for s in data.get("scenes", [])]
    claims += [s["info_card"] for s in data.get("scenes", []) if s.get("info_card")]
    claims += [data.get("hook_overlay", "")] + list(data.get("claims_to_verify") or [])
    claims = [c for c in dict.fromkeys(claims) if c and c.strip()]
    user = f"""Script language: {cfg['channel']['language']}
Narration: {json.dumps([s.get('narration') for s in data.get('scenes', [])], ensure_ascii=False)}
Claims: {json.dumps(claims, ensure_ascii=False)}
Return JSON only: {{"verdicts": [{{"claim": "...", "status": "supported|disputed|unsupported",
"framed_as_legend_in_narration": true, "fix": "how to correct or frame it"}}]}}"""
    try:
        # v4.4: Flash-Lite first (500 searches a day); Flash is kept for writing
        res, sources, label = llm.generate(cfg, FACT_SYS, user, want_json=True,
                                           search=cfg["llm"].get("gemini_search_grounding", True), log=log,
                                           role="check")
        res["sources"] = sources
        res["provider"] = label
        if sources and str(label).startswith("gemini"):
            return res
        failure = None
    except Exception as e:
        res, failure = {"verdicts": [], "sources": []}, e
    # v4.4: Gemini search busy or out of quota -> a real check against Wikipedia (free, no daily limit)
    if cfg.get("quality", {}).get("wikipedia_fallback", True):
        from . import evidence
        topic_text = topic_text or (data.get("_topic") or {}).get("topic", "") or data.get("title_en", "")
        wiki = evidence.wiki_fact_check(cfg, data, claims, topic_text, log)
        if wiki:
            return wiki
    if failure is not None:
        log(f"  ! fact-check skipped: {str(failure)[:160]}")
        return {"verdicts": [], "sources": [], "skipped": True}
    # a model without web search just "agrees" with itself; that is not a fact check. Its flags still
    # count (removing a doubtful detail is always safe), but the script is marked NOT verified.
    log("  ! fact-check had no web search (Gemini quota?): marked as NOT verified")
    res["skipped"] = True
    res["ungrounded"] = True
    return res


def fact_problems(fc: dict) -> list[str]:
    out = []
    for v in fc.get("verdicts", []) if isinstance(fc.get("verdicts"), list) else []:
        if not isinstance(v, dict):
            continue
        st = (v.get("status") or "").lower()
        if st == "unsupported" or (st == "disputed" and not v.get("framed_as_legend_in_narration")):
            out.append(f"FACT: '{v.get('claim')}' is {st}. {v.get('fix', '')}")
    return out


def validate(data: dict, n_expected: int, patterns: dict | None = None, notes: str = "") -> list[str]:
    issues = []
    scenes = data.get("scenes") or []
    if not data.get("title"):
        issues.append("missing title")
    if len(data.get("title", "")) > 100:
        issues.append("title over 100 characters")
    if not (max(4, n_expected - 3) <= len(scenes) <= n_expected + 3):
        issues.append(f"scene count {len(scenes)}")
    total = sum(len(s.get("narration", "").split()) for s in scenes)
    budget = data.get("_word_cap")
    if budget and total > budget:
        issues.append(f"script is {total} words; cut it to under {budget} words (shorter video, better retention)")
    first = (data.get("hook") or (scenes[0].get("narration", "") if scenes else "")).lower()
    for b in BANNED_OPENINGS:
        if b in first or b in (scenes[0].get("narration", "").lower() if scenes else ""):
            issues.append(f"generic opening '{b}': start with a specific claim with a name, number or stakes")
            break
    books = sum(1 for s in scenes if re.search(r"\b(book|manuscript|scroll|letter|map|parchment)\b",
                                                 s.get("image_prompt", ""), re.I))
    if books > 1:
        issues.append(f"{books} scenes show a book/scroll/letter/map; keep one at most and show the action instead")
    for i, s in enumerate(scenes, 1):
        if s.get("has_main_character") and re.search(r"\b(statue|idol|murti)\b", s.get("image_prompt", ""), re.I):
            issues.append(f"scene {i} shows a statue/idol; show the real person or place instead")
    for i, s in enumerate(scenes, 1):
        if not s.get("narration", "").strip():
            issues.append(f"scene {i} has no narration")
        if s.get("visual") != "stock" and len(s.get("image_prompt", "")) < 25:
            issues.append(f"scene {i} image prompt too thin")
    # v3.9: YouTube-ready: ads, retention beats, the channel's own takeaway, variety across the channel
    issues += youtube_ready.ad_safety_problems(data)
    issues += youtube_ready.structure_problems(data)
    if patterns:
        issues += youtube_ready.variety_problems(data, patterns)
    # v4.0: no invented specifics, folk tales framed, at most one real photo
    issues += youtube_ready.evidence_problems(data, notes)
    issues += youtube_ready.folklore_problems(data)
    issues += youtube_ready.clarity_problems(data)  # v4.3: a story, not a fact sheet
    issues += flow_problems(data)  # v4.9: one story heard in order
    issues += viral.problems(data)  # v4.4: hook, open loops, loop ending, angle
    if patterns:
        rep = viral.angle_repeats(data.get("angle", ""), patterns.get("angles", []))
        if rep:
            issues.append(f"ORIGINALITY: the angle repeats a recent video ('{rep[:80]}'); find a different angle")
    return issues


def word_count(data: dict) -> int:
    return sum(len(s.get("narration", "").split()) for s in data.get("scenes", []))


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d[\d,.]*", text))


def tighten(cfg, data: dict, max_words: int, log=print) -> dict:
    """v3.8: cut the script to the word budget without adding facts.

    v3.7 let a 133-word script through (budget 100) and the video ran 54 s. The writer keeps the
    same scenes and meaning; any new number, or a scene that disappears, rejects the rewrite.
    """
    before = word_count(data)
    if before <= max_words:
        return data
    lines = [s.get("narration", "") for s in data.get("scenes", [])]
    user = f"""This {cfg['channel'].get('language', 'Hindi')} Shorts script has {before} words. Cut it to at most
{max_words} words in total. Keep exactly {len(lines)} lines in the same order, keep line 1's hook and the
final line's payoff, keep every name, date and number that remains exactly as written, add NO new
facts, names, dates or numbers. Remove filler, repetition and weak adjectives; keep it natural spoken
{cfg['channel'].get('language', 'Hindi')}, grammatical, with the same punctuation style.
Lines: {json.dumps(lines, ensure_ascii=False)}
Return JSON: {{"lines": ["..."]}}"""
    try:
        res, _, label = llm.generate(cfg, "You are a precise script editor for YouTube Shorts.", user, log=log)
        new = res.get("lines") if isinstance(res, dict) else None
    except Exception as exc:
        log(f"  ! could not tighten script ({str(exc)[:120]})")
        return data
    if not isinstance(new, list) or len(new) != len(lines) or not all(isinstance(x, str) and x.strip() for x in new):
        log("  ! tightened script had a different shape; keeping the original")
        return data
    for old, cut in zip(lines, new):
        if not _numbers(cut) <= _numbers(old):
            log("  ! tightened script added a number; keeping the original")
            return data
    out = json.loads(json.dumps(data, ensure_ascii=False))
    spoken_at = next((k for k, s in enumerate(data.get("scenes", []))
                      if youtube_ready.takeaway_spoken({"takeaway": data.get("takeaway"), "scenes": [s]})), None)
    for s, cut in zip(out["scenes"], new):
        s["narration"] = cut.strip()
    if spoken_at is not None:  # v3.9: the takeaway stays the line that is actually spoken
        out["takeaway"] = out["scenes"][spoken_at]["narration"]
    after = word_count(out)
    if after >= before:
        return data
    out["_tightened"] = {"from_words": before, "to_words": after, "provider": label}
    log(f"  script tightened {before} -> {after} words")
    return out


SOURCE_LINE = re.compile(r"(?:से|के\s+(?:मुताबिक|मुताबिक़|अनुसार))\s+(?:\S+\s+){0,4}?(?:का|की|के)?\s*"
                         r"(?:पता\s+चलता|पता\s+लगता|मालूम\s+होता|जानकारी\s+मिलती)")
CONTRAST = ("लेकिन", "पर ", "पर,", "मगर", "किंतु", "परंतु")


def flow_problems(data: dict) -> list[str]:
    """v4.9: lines that break the story when heard once (rules only, no AI call)."""
    out = []
    scenes = [s for s in data.get("scenes") or [] if isinstance(s, dict)]
    for i, s in enumerate(scenes, 1):
        narr = str(s.get("narration") or "").strip()
        if SOURCE_LINE.search(narr):
            out.append(f"STORY: scene {i} stops the story to name a source ('{narr[:60]}'); weave the witness into a "
                       "story sentence ('... ने लिखा कि ...') or move the source to the info card and description")
        if i == 1 and narr.startswith(CONTRAST):
            out.append("STORY: the first line starts with 'but'; start with the moment itself")
    if len(scenes) > 2:
        hook = str(data.get("hook") or scenes[0].get("narration", ""))
        last = str(scenes[-1].get("narration") or "")
        back = (_numbers(hook) & _numbers(last)) and re.search(r"उसी|यहीं|शुरू\s+हु", last)
        if hook and (back or difflib.SequenceMatcher(None, _norm(hook), _norm(last)).ratio() > .6):
            out.append("STORY: the last line only repeats the hook; end on what finally happened or what it changed")
    return out


def smooth(cfg, data: dict, log=print) -> dict:
    """v4.9: one last read-aloud pass so the final script flows as one story. Same lines, same order, same
    facts: only joining words, names for unclear pronouns and word order change. Any new number, a missing
    line or a much longer script rejects the rewrite."""
    scenes = data.get("scenes") or []
    lines = [s.get("narration", "") for s in scenes]
    if len(lines) < 3:
        return data
    lang = cfg["channel"].get("language", "Hindi")
    shots = [str(s.get("image_prompt", ""))[:90] for s in scenes]
    user = f"""This is the final narration of a {lang} YouTube Short, one line per scene, in order. Each line is spoken
over its picture (short picture descriptions are given). Read it aloud as one story and fix only what breaks the
flow:
- a line that does not follow from the one before: add or change a joining word (फिर, तभी, उसी रात, इसलिए,
  आख़िरकार) or reorder words inside the line;
- लेकिन/पर/मगर with nothing to contrast: replace it;
- वह/उसने/उन्होंने with no clear person: use the name;
- a broken or half-said idiom: say the full standard idiom or plain words instead;
- a separate sentence about a source ('... के पत्र से पता चलता है'): turn it into part of the story
  ('... ने लिखा कि ...') or drop that sentence if the line has another sentence;
- hard words: use simple everyday {lang}.
{simple_story.SMOOTH_RULES if simple_story.enabled(cfg) else ''}Keep exactly {len(lines)} lines in the same order, each still about its picture. Keep every name, date and number
exactly as written. Add NO new facts, names, dates or numbers. Keep about the same length. Keep line 1's hook.
Lines: {json.dumps(lines, ensure_ascii=False)}
Pictures: {json.dumps(shots, ensure_ascii=False)}
Return JSON: {{"lines": ["..."], "changed": ["short note per changed line"]}}"""
    try:
        res, _, label = llm.generate(cfg, "You are a film script editor who makes narration flow as one story.",
                                     user, log=log)
        new = res.get("lines") if isinstance(res, dict) else None
    except Exception as exc:
        log(f"  ! could not smooth the script ({str(exc)[:120]})")
        return data
    if not isinstance(new, list) or len(new) != len(lines) or not all(isinstance(x, str) and x.strip() for x in new):
        log("  ! smoothed script had a different shape; keeping the original")
        return data
    for old, line in zip(lines, new):
        if not _numbers(line) <= _numbers(old):
            log("  ! smoothed script added a number; keeping the original")
            return data
    before = word_count(data)
    out = json.loads(json.dumps(data, ensure_ascii=False))
    for s, line in zip(out["scenes"], new):
        s["narration"] = line.strip()
    after = word_count(out)
    if after > before * 1.12 + 4:
        log(f"  ! smoothed script grew {before} -> {after} words; keeping the original")
        return data
    changed = sum(a.strip() != b.strip() for a, b in zip(lines, new))
    if not changed:
        return data
    if lines[0].strip() != new[0].strip() and data.get("hook") and data["hook"] not in new[0]:
        out["hook"] = viral._first_sentence(new[0])
    out["_smoothed"] = {"lines_changed": changed, "provider": label,
                        "notes": res.get("changed", [])[:12] if isinstance(res.get("changed"), list) else []}
    log(f"  script smoothed: {changed} line(s) now follow on better")
    return out


HI_MONTHS = {"जनवरी": "january", "फ़रवरी": "february", "फरवरी": "february", "मार्च": "march",
             "अप्रैल": "april", "मई": "may", "जून": "june", "जुलाई": "july", "अगस्त": "august",
             "सितंबर": "september", "सितम्बर": "september", "अक्टूबर": "october", "अक्तूबर": "october",
             "नवंबर": "november", "नवम्बर": "november", "दिसंबर": "december", "दिसम्बर": "december"}
HI_DAYS = {w: i for i, w in enumerate(
    "एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस इक्कीस बाईस तेईस "
    "चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस".split(), 1)}
HI_DAYS.update({"पांच": 5, "छः": 6, "छे": 6, "पन्द्रह": 15})
DEVA_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
DAY_MONTH_RE = re.compile(r"(\S+)\s+(" + "|".join(HI_MONTHS) + r")(?:\s+(?:को|की|के))?")


def spoken_dates(text: str) -> list[tuple[int, str]]:
    """v5.0: day + month said in a line ('पाँच मार्च को', '5 अप्रैल') as (day, english month)."""
    out = []
    for m in DAY_MONTH_RE.finditer(text.translate(DEVA_DIGITS)):
        word, month = m.group(1).strip(",।"), HI_MONTHS[m.group(2)]
        day = int(word) if word.isdigit() and 1 <= int(word) <= 31 else HI_DAYS.get(word)
        if day:
            out.append((day, month))
    return out


def date_problems(data: dict, notes: str) -> list[str]:
    """v5.0: an exact day and month in the narration must appear in the research notes (in Hindi or English).
    Exact dates are the detail viewers check first, and a wrong one costs the channel's trust."""
    if not notes or not notes.strip():
        return []
    low = notes.translate(DEVA_DIGITS).lower()
    out = []
    for i, s in enumerate(data.get("scenes") or [], 1):
        # v5.1: an on-screen card ("1663 • 5 मार्च") is read as fact too, so its date is checked like a line
        shown = f"{s.get('narration', '')} {s.get('info_card', '') if isinstance(s.get('info_card'), str) else ''}"
        for day, month in spoken_dates(shown):
            hi = [h for h, e in HI_MONTHS.items() if e == month]
            pats = [rf"\b{day}(?:st|nd|rd|th)?\s+{month}", rf"{month}\s+{day}\b"] + \
                   [rf"(?<!\d){day}\s+{h}" for h in hi] + \
                   [rf"{w}\s+{h}" for w, n in HI_DAYS.items() if n == day for h in hi]
            if not any(re.search(p, low) for p in pats):
                out.append(f"FACT: scene {i} says or shows the date '{day} {month}', which is not in the research "
                           "notes; remove the exact day (from the line and its card) or use the documented one")
    return out


DETAIL_SYS = ("You are a strict history fact editor for a Hindi documentary channel. A detail counts as "
              "'documented' only when encyclopedias, academic histories or primary sources record it. Details "
              "that appear only in popular retellings, blogs, films, school stories or folk tales are 'story'. "
              "When you cannot confirm a detail, it is 'unknown'.")


def detail_lock(cfg, data: dict, notes: dict | None = None, log=print) -> dict:
    """v5.0: the fact check judges whole sentences, so a popular-but-undocumented detail (a tool hidden in a
    mango seed, a white cloth signal, an exact day) could pass because blogs repeat it. This pass lists every
    small, specific detail, checks it on its own, and rewrites the lines so that story details are said as
    tales ('कहा जाता है') and unknown ones are dropped. Same lines, order and length; no new numbers."""
    scenes = data.get("scenes") or []
    lines = [s.get("narration", "") for s in scenes]
    if len(lines) < 3:
        return data
    lang = cfg["channel"].get("language", "Hindi")
    note_text = (notes or {}).get("notes", "") if isinstance(notes, dict) else ""
    cards = [s.get("info_card", "") if isinstance(s.get("info_card"), str) else "" for s in scenes]
    user = f"""Research notes (trusted, but may mix fact and legend):
{note_text[:5000] or '(none)'}

{lang} narration of a history Short, one line per scene:
{json.dumps(lines, ensure_ascii=False)}

On-screen cards, one per scene ("" = no card):
{json.dumps(cards, ensure_ascii=False)}

1. List EVERY specific detail in these lines: exact dates and days, numbers and amounts, named objects, hidden
   tools, hiding places, signals, disguises, quotes, and minor named people. For each, decide 'documented',
   'story' or 'unknown' (search the web if you can).
2. Rewrite the lines so that:
   - documented details stay exactly as written;
   - {simple_story.DETAIL_RULE if simple_story.enabled(cfg) else "story details are kept only if the line itself says they are a tale, in simple words ('कहा जाता है कि', 'किस्सों के मुताबिक'), at most twice in the whole video; otherwise remove them"};
   - unknown details are removed and replaced with a general phrase ('उस रात', 'कुछ औज़ार', 'एक इशारा').
   Keep exactly {len(lines)} lines in the same order, keep the story flowing, keep about the same length, keep
   every name, and add NO new fact, name, date or number.
3. Cards: return each card exactly as given if every detail in it (dates above all) is documented, otherwise "".
4. Settings: for each line, where that moment really happened, in a few plain English words for a picture
   ("Lal Mahal, a brick mansion in Pune", "Mughal army camp outside a fort"), only when documented; else "".
   This is the place's real kind (palace, fort, camp, river bank), so pictures do not show tents for a palace.
Return JSON: {{"details": [{{"line": 1, "detail": "...", "status": "documented|story|unknown", "why": "..."}}],
"lines": ["..."], "cards": ["..."], "settings": ["..."]}}"""
    try:
        res, sources, label = llm.generate(cfg, DETAIL_SYS, user, want_json=True,
                                           search=cfg["llm"].get("gemini_search_grounding", True), log=log,
                                           role="check")
    except Exception as exc:
        log(f"  ! detail check unavailable ({str(exc)[:120]})")
        return data
    if not isinstance(res, dict):
        return data
    details = [d for d in res.get("details") or [] if isinstance(d, dict)][:40]
    weak = [d for d in details if str(d.get("status", "")).lower() in ("story", "unknown")]
    new = res.get("lines")
    out = json.loads(json.dumps(data, ensure_ascii=False))
    out["_detail_lock"] = {"provider": label, "checked": len(details), "weak": len(weak),
                           "details": details, "sources": sources or [], "applied": False}
    _lock_cards_and_settings(out, res, cards, log)
    if not weak:
        log(f"  detail check: {len(details)} detail(s), all documented")
        return out
    if not isinstance(new, list) or len(new) != len(lines) or not all(isinstance(x, str) and x.strip() for x in new):
        log("  ! detail check returned a different shape; keeping the script and flagging the details")
        return out
    for old, line in zip(lines, new):
        if not _numbers(line) <= _numbers(old):
            log("  ! detail check added a number; keeping the script and flagging the details")
            return out
    candidate = json.loads(json.dumps(out, ensure_ascii=False))
    for s, line in zip(candidate["scenes"], new):
        s["narration"] = line.strip()
    if word_count(candidate) > word_count(data) * 1.15 + 6:
        log("  ! detail check made the script much longer; keeping the script and flagging the details")
        return out
    if lines[0].strip() != new[0].strip() and data.get("hook") and data["hook"] not in new[0]:
        candidate["hook"] = viral._first_sentence(new[0])
    candidate["_detail_lock"]["applied"] = True
    log(f"  detail check: {len(weak)} of {len(details)} detail(s) were tales or unconfirmed and are now "
        "said as tales or removed")
    return candidate


def _lock_cards_and_settings(out: dict, res: dict, cards: list[str], log=print) -> None:
    """v5.1: a card with an unconfirmed detail is removed (never rewritten: no new facts), and each scene
    gets the checked real place, which the picture prompt then follows (a palace is not drawn as tents)."""
    scenes = out.get("scenes") or []
    new_cards = res.get("cards")
    dropped = 0
    if isinstance(new_cards, list) and len(new_cards) == len(scenes):
        for s, old, new in zip(scenes, cards, new_cards):
            if old and isinstance(new, str) and not new.strip():
                s["info_card"] = ""
                dropped += 1
    settings = res.get("settings")
    placed = 0
    if isinstance(settings, list) and len(settings) == len(scenes):
        for s, st in zip(scenes, settings):
            st = re.sub(r"\s+", " ", st).strip(" .") if isinstance(st, str) else ""
            if 3 <= len(st) <= 90 and not re.search(r"[<>{}\\]|https?:", st):
                s["setting"] = st
                placed += 1
    out.setdefault("_detail_lock", {}).update({"cards_dropped": dropped, "settings": placed})
    if dropped or placed:
        log(f"  detail check: {dropped} card(s) with unconfirmed details removed; {placed} scene(s) get the checked place")


def plan_rank(score: float, hard: list, review: dict) -> float:
    """One number to compare script versions: the critic's score, minus hard structure problems and risks."""
    r = float(score or 0) - 1.5 * len(hard or [])
    if str(review.get("accuracy_risk", "")).lower() == "high":
        r -= 3
    elif str(review.get("accuracy_risk", "")).lower() == "medium":
        r -= 1
    if review.get("ad_safety", "full") != "full":
        r -= 3
    return r


def build_plan(cfg, topic: dict, log=print) -> dict:
    qc = cfg["quality"]
    log(f"• Researching: {topic['topic']} ({topic['format']})")
    notes = research(cfg, topic, log)
    log("• Writing script and shot plan")
    patterns = youtube_ready.channel_patterns(load_history())
    data = plan(cfg, topic, notes, log, avoid=youtube_ready.avoid_block(patterns))
    n = int(cfg["images"].get("scenes", 8))
    cap = int(word_budget(cfg).split("-")[1]) + 8
    review = {}
    best = None  # v4.4: a revision can make a script worse; keep the best version, not the last one
    for i in range(int(qc.get("max_revisions", 2)) + 1):
        data["_word_cap"] = cap
        # v4.4.2: English Wikipedia text cannot back Hindi lines word by word; like v4.3, only web-search notes
        # drive the strict EVIDENCE check (the fact check still checks every claim)
        problems = validate(data, n, patterns, notes.get("notes", "") if notes.get("grounded")
                            and notes.get("provider") != "wikipedia" else "")
        review = critique(cfg, data, log, notes.get("notes", ""), recent_titles=patterns.get("titles", []))
        score = float(review.get("score", 0) or 0)
        ads = review.get("ad_safety", "full")
        log(f"  plan score {score}/10, accuracy risk {review.get('accuracy_risk')}, ads {ads}, "
            f"structure issues {problems or 'none'}")
        if simple_story.enabled(cfg):  # v5.2: debate framing, historians in the voice, hard words, long lines
            problems += simple_story.problems(data)
        hard = [p for p in problems if not youtube_ready.is_soft(p)]
        try:
            clarity = float(review.get("clarity", 10) or 10)
        except (TypeError, ValueError):
            clarity = 10.0
        if clarity < 7:  # v4.3: hard to follow by ear is worth one rewrite
            problems.append(f"STORY: the editor rates clarity {clarity:g}/10; tell it as one simple story")
            hard = [p for p in problems if not youtube_ready.is_soft(p)]
        try:
            flow = float(review.get("flow", 10) or 10)
        except (TypeError, ValueError):
            flow = 10.0
        if flow < 7:  # v4.9: lines that do not follow each other are worth one rewrite
            problems.append(f"STORY: the editor rates the flow {flow:g}/10; tell it in time order, each line "
                            "following from the one before, as one continuous cinematic story")
            hard = [p for p in problems if not youtube_ready.is_soft(p)]
        if viral.apply_best_hook(data, review):
            log(f"  hook: using the critic's pick '{data['hook'][:60]}'")
        rank = plan_rank(score, hard, review)
        if best is None or rank > best[0]:
            best = (rank, data, review, i)
        if not hard and score >= float(qc.get("min_plan_score", 7.5)) and review.get("accuracy_risk") != "high" \
                and ads == "full":
            break
        if i < int(qc.get("max_revisions", 2)):
            log("• Revising plan")
            review["problems"] = list(review.get("problems", [])) + problems
            data = revise(cfg, data, review, log)
    if best is not None and best[1] is not data:  # every version was rated in the loop above
        log(f"  keeping version {best[3] + 1} of the script (rated higher than the last revision)")
        data, review = best[1], best[2]
    data.setdefault("_repairs", [])
    if word_count(data) > cap:
        data = tighten(cfg, data, cap - 6, log)
    if cfg["quality"].get("fact_check", True):
        log("• Fact-checking claims")
        rounds = int(cfg["quality"].get("fact_check_rounds", 3))
        for attempt in range(rounds):
            fc = fact_check(cfg, data, log, topic_text=topic["topic"])
            probs = fact_problems(fc)
            log(f"  {len(fc.get('verdicts', []))} claims checked, {len(probs)} need fixing")
            # v4.4.2: back to v4.3: an ungrounded check costs no rewrite; a Wikipedia check gets one fix round
            last = attempt == rounds - 1 or (fc.get("grounding") == "wikipedia" and attempt >= 1)
            if not probs or fc.get("skipped") or last:
                break  # the stored result is always a check of the FINAL script
            data = revise(cfg, data, {"problems": probs, "fixes": ["Correct or remove each FACT problem, or frame it "
                                                                   "as legend in the narration itself. If unsure, "
                                                                   "remove the detail rather than guess."]}, log)
        data["_fact_check"] = fc
        known = {x["url"] for x in notes.get("sources", [])}
        notes.setdefault("sources", []).extend(x for x in fc.get("sources", []) if x["url"] not in known)
        notes["grounded"] = bool(notes.get("sources"))
    if cfg.get("script", {}).get("detail_lock", True) and cfg["quality"].get("fact_check", True):
        log("• Checking small details (dates, objects, signals) one by one")
        data = detail_lock(cfg, data, notes, log)  # v5.0
        dates = date_problems(data, notes.get("notes", "") if notes.get("grounded") else "")
        if dates:
            log(f"  {len(dates)} exact date(s) not in the research; asking for a fix")
            data = revise(cfg, data, {"problems": dates, "fixes": ["Remove the exact day or use the documented "
                                                                   "date from the research notes. Change nothing "
                                                                   "else."]}, log)
            data.setdefault("_detail_lock", {})["dates_left"] = date_problems(data, notes.get("notes", ""))
    if cfg.get("script", {}).get("smooth", True):
        data = smooth(cfg, data, log)  # v4.9: fact fixes and cuts can leave a line that no longer follows
    from . import famous_faces
    if famous_faces.enabled(cfg):
        data = famous_faces.apply(data, log)  # v5.2: famous people look like their known portraits
    data["_review"] = review
    data["_variety"] = youtube_ready.variety_problems(data, patterns)
    data["_research"] = notes
    data["_topic"] = topic
    data["_created"] = dt.datetime.now().isoformat(timespec="seconds")
    return data
