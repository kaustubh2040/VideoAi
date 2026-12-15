"""v4.9: history scripts told as one continuous, cinematic story of 50-60 seconds."""
import copy

from studio import config as studio_config
from studio import llm, planner, viral
from studio import youtube_ready as yr
from studio.config import load_config

RED_FORT = [  # the July 1788 video's narration, scene by scene
    "जुलाई 1788 में एक बागी ने लाल किले पर क़ब्ज़ा कर लिया।",
    "रोहिल्ला बागी गुलाम क़ादिर अपनी सेना के साथ दिल्ली आ धमका।",
    "शाही महलों की सुरक्षा में तैनात सैनिक पीछे हट गए।",
    "गुलाम क़ादिर ने शाह आलम को जबरन सिंहासन से हटा दिया।",
    "पर उसने दीवान-ए-ख़ास पर अपना नियंत्रण जमा लिया।",
    "सदाशिव दिनकर के पत्र से इस घटना का पता चलता है।",
    "राजमहल के भीतर उथल-पुथल मच गई।",
    "मराठा सेना ने आकर इस संकट का सामना किया।",
    "और यह बर्बादी शुरू हुई थी... ठीक उसी जुलाई 1788 के हमले से!",
]


def _plan(lines):
    return {"hook": lines[0], "scenes": [{"narration": t, "image_prompt": f"cinematic wide shot of the Red Fort, scene {i}"}
                                         for i, t in enumerate(lines)]}


def test_length_is_50_to_60_seconds_even_for_old_settings():
    cfg = load_config()
    assert 50 <= cfg["quality"]["target_seconds"] <= 60 and cfg["quality"]["max_seconds"] >= 60
    old = {"quality": {"target_seconds": 36, "min_seconds": 20, "max_seconds": 50}, "images": {"scenes": 10},
           "script": {"target_seconds": 55, "min_seconds": 45, "max_seconds": 62, "scenes": 12}}
    new = studio_config.apply_script(old)
    assert new["quality"]["target_seconds"] == 55 and new["quality"]["max_seconds"] == 62
    assert new["images"]["scenes"] == 12
    lo, hi = map(int, planner.word_budget(cfg).split("-"))
    assert 115 <= hi <= 150


def test_writer_is_told_to_tell_one_continuous_story():
    for words in ("ONE continuous story", "time order", "Sources never stop the story", "No moral"):
        assert words in planner.PLAN_SYS
    assert "flow" in planner.CRITIC_SYS
    assert "LOOP ENDING" not in viral.HOOK_RULES and "word for word as one scene" not in yr.WRITER_RULES


def test_red_fort_script_problems_are_caught():
    probs = " | ".join(planner.flow_problems(_plan(RED_FORT)))
    assert "scene 6 stops the story to name a source" in probs
    assert "only repeats the hook" in probs


def test_a_flowing_script_passes():
    good = ["जुलाई 1788 की एक रात, लाल किले के दरवाज़े अचानक खुल गए।",
            "बाहर खड़ा था गुलाम क़ादिर, एक रोहिल्ला सरदार।",
            "सदाशिव दिनकर ने अपने पत्र में लिखा कि पहरेदार बिना लड़े हट गए।",
            "आख़िरकार मराठा सेना ने दिल्ली वापस ले ली, और शाह आलम फिर गद्दी पर बैठे।"]
    assert planner.flow_problems(_plan(good)) == []
    assert yr.loop_or_question_ending(_plan(good))


def test_takeaway_may_live_in_the_description():
    p = _plan(RED_FORT[:4])
    p.update(takeaway="कमज़ोर दरबार में सबसे ख़तरनाक दुश्मन अक्सर अंदर से आता है", title_options=["a", "b", "c"],
             retention={"open_loop_scene": 2})
    assert not any("takeaway" in x for x in yr.structure_problems(p))


def _smooth_with(answer, lines=RED_FORT):
    orig = llm.generate
    llm.generate = lambda *a, **k: (answer, [], "x")
    try:
        return planner.smooth({"channel": {"language": "Hindi"}}, copy.deepcopy(_plan(lines)), log=lambda *_: None)
    finally:
        llm.generate = orig


def test_read_aloud_pass_keeps_facts():
    fixed = list(RED_FORT)
    fixed[4] = "फिर गुलाम क़ादिर ने दीवान-ए-ख़ास पर अपना क़ब्ज़ा जमा लिया।"
    out = _smooth_with({"lines": fixed})
    assert out["scenes"][4]["narration"].startswith("फिर") and out["_smoothed"]["lines_changed"] == 1
    added_number = list(RED_FORT)
    added_number[6] = "राजमहल में 500 लोग घबरा गए।"
    assert _smooth_with({"lines": added_number})["scenes"][6]["narration"] == RED_FORT[6]
    assert _smooth_with({"lines": RED_FORT[:-1]})["scenes"][-1]["narration"] == RED_FORT[-1]
    longer = [t + " और फिर बहुत कुछ हुआ जो किसी ने नहीं सोचा था" for t in RED_FORT]
    assert "_smoothed" not in _smooth_with({"lines": longer})


def test_low_flow_score_costs_a_rewrite(monkeypatch):
    calls = {"write": 0, "critic": 0}
    base = _plan(["जुलाई 1788 की रात लाल किले के दरवाज़े खुल गए।", "गुलाम क़ादिर अंदर आया।",
                  "पहरेदार हट गए।", "मराठा सेना ने दिल्ली वापस ले ली और शाह आलम फिर बादशाह बने।"])
    base.update(title="t", title_options=["a", "b", "c"], takeaway="x y z", angle="a", hook_options=["a", "b"],
                retention={"open_loop_scene": 2})

    def fake(cfg, system, user, want_json=True, search=False, log=print, role="write"):
        if "film script editor" in system.lower():
            return {"lines": None}, [], "x"
        if "critic" in system.lower():
            calls["critic"] += 1
            flow = 5 if calls["critic"] == 1 else 9
            return {"score": 9, "flow": flow, "accuracy_risk": "low", "ad_safety": "full", "problems": [],
                    "fixes": []}, [], "x"
        calls["write"] += 1
        return copy.deepcopy(base), [], "x"
    monkeypatch.setattr(llm, "generate", fake)
    monkeypatch.setattr(planner, "load_history", lambda: [])
    cfg = load_config()
    cfg["quality"]["fact_check"] = False
    cfg["llm"]["gemini_search_grounding"] = False
    cfg["quality"]["wikipedia_fallback"] = False
    cfg["images"]["scenes"] = 4
    planner.build_plan(cfg, {"topic": "t", "format": "story"}, log=lambda *_: None)
    assert calls["write"] == 2 and calls["critic"] == 2
