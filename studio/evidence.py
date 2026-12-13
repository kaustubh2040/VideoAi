"""v4.4: free fact evidence from Wikipedia, used when Gemini's web search is busy or out of quota.

Wikipedia's API needs no key and has no daily limit for polite use (one request at a time, a clear
User-Agent). We fetch the plain text of the 2-3 most relevant articles (English and the script language)
and ask a normal model to judge every claim ONLY against that text. That is a real, grounded check,
unlike a model "agreeing" with itself, so fact cards and the fact-check QA can pass on it.
"""
import json
import re
import time
from pathlib import Path

import requests

from .config import DATA

HEADERS = {"User-Agent": "LocalShortsStudio/4.4 (personal video tool)"}
CACHE = DATA / "cache" / "wiki"
LANG_CODES = {"hindi": "hi", "marathi": "mr", "english": "en", "bengali": "bn", "tamil": "ta", "telugu": "te"}
_last = [0.0]


def _get(lang: str, params: dict, timeout=20) -> dict:
    wait = 0.4 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()
    r = requests.get(f"https://{lang}.wikipedia.org/w/api.php", params={**params, "format": "json"},
                     headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    return r.json()


def search(query: str, lang: str = "en", limit: int = 3) -> list[str]:
    data = _get(lang, {"action": "query", "list": "search", "srsearch": query, "srlimit": limit})
    return [h["title"] for h in data.get("query", {}).get("search", []) if h.get("title")]


def extract(title: str, lang: str = "en", max_chars: int = 7000) -> str:
    data = _get(lang, {"action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1, "titles": title})
    pages = data.get("query", {}).get("pages", {})
    for p in pages.values():
        text = p.get("extract") or ""
        return re.sub(r"\n{3,}", "\n\n", text)[:max_chars]
    return ""


def gather(queries: list[str], langs=("en",), per_query: int = 2, max_pages: int = 4) -> dict:
    """Returns {"text": evidence, "sources": [{"title", "url"}]}; cached per query set, never raises."""
    queries = [q.strip() for q in dict.fromkeys(queries) if q and q.strip()]
    key = re.sub(r"\W+", "_", "|".join(queries) + "|" + ",".join(langs))[:120]
    cache = CACHE / f"{key}.json"
    if cache.exists():
        try:
            return json.loads(cache.read_text(encoding="utf-8"))
        except Exception:
            pass
    seen, parts, sources = set(), [], []
    try:
        for lang in langs:
            for q in queries:
                for title in search(q, lang, per_query):
                    if (lang, title) in seen or len(sources) >= max_pages:
                        continue
                    seen.add((lang, title))
                    text = extract(title, lang)
                    if len(text) < 200:
                        continue
                    parts.append(f"### {title} ({lang}.wikipedia.org)\n{text}")
                    sources.append({"title": f"{title} - Wikipedia",
                                    "url": f"https://{lang}.wikipedia.org/wiki/{title.replace(' ', '_')}"})
    except Exception as exc:
        return {"text": "\n\n".join(parts), "sources": sources, "error": str(exc)[:200]}
    out = {"text": "\n\n".join(parts), "sources": sources}
    if sources:
        CACHE.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def queries_for(data: dict, topic_text: str = "") -> list[str]:
    """Search phrases: the topic, the English title and up to 3 English names from claims/info cards."""
    q = [topic_text, data.get("title_en", "")]
    latin = re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*", " ".join(
        [str(c) for c in (data.get("claims_to_verify") or [])] + [topic_text]))
    q += [n for n in dict.fromkeys(latin) if len(n) > 3][:3]
    return [x for x in q if x][:5]


WIKI_FACT_SYS = """You are a careful fact-checker. You get EVIDENCE (Wikipedia article text) and CLAIMS from a
history video script. Wikipedia is short, so most true details are simply not in it. Judge each claim against
the evidence:
supported = the evidence states it, or the evidence is silent and the claim is general storytelling that nothing
in the evidence argues against;
disputed = the evidence says it is a legend or contested, or gives different versions;
unsupported = the evidence CONTRADICTS it (a different date, number, name, place or outcome).
Never mark a claim unsupported only because the evidence does not mention it. Questions and rhetorical lines
are supported. Return a short, concrete fix only for unsupported or disputed claims."""


def wiki_fact_check(cfg, data: dict, claims: list[str], topic_text: str = "", log=print) -> dict | None:
    """Grounded fact check against Wikipedia. None when no evidence could be fetched."""
    from . import llm
    claims = [c for c in claims if c and not str(c).strip().endswith("?")]  # questions are not claims
    lang = LANG_CODES.get(str(cfg.get("channel", {}).get("language", "Hindi")).strip().lower(), "en")
    ev = gather(queries_for(data, topic_text), langs=("en", lang) if lang != "en" else ("en",))
    if not ev.get("sources"):
        if ev.get("error"):
            log(f"  ! Wikipedia evidence unavailable: {ev['error'][:120]}")
        return None
    user = f"""EVIDENCE:
{ev['text'][:10000]}

CLAIMS (script language: {cfg['channel']['language']}):
{json.dumps(claims, ensure_ascii=False)}

Return JSON only: {{"verdicts": [{{"claim": "...", "status": "supported|disputed|unsupported",
"framed_as_legend_in_narration": true, "fix": "how to correct or soften it using the evidence"}}]}}"""
    try:
        res, _, label = llm.generate(cfg, WIKI_FACT_SYS, user, want_json=True, log=log, role="check")
    except Exception as exc:
        log(f"  ! Wikipedia fact check failed: {str(exc)[:160]}")
        return None
    if not isinstance(res.get("verdicts"), list) or not res["verdicts"]:
        return None
    res["sources"] = ev["sources"]
    res["provider"] = f"wikipedia+{label}"
    res["grounding"] = "wikipedia"
    log(f"  fact check grounded on {len(ev['sources'])} Wikipedia article(s)")
    return res
