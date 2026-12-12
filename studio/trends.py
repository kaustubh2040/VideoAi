"""Free daily trend signals (no key, no quota): Google Trends' public "trending now" RSS for India.

Used only to *suggest* topic angles: the topic writer is told to tie a trend to the channel's niche
only when the link is real (an anniversary, a film about a real person, a place in the news).
Fails silently: no internet or a changed feed just means no trend hints today."""
import datetime as dt
import json
import re
import xml.etree.ElementTree as ET

import requests

from .config import DATA

FEED = "https://trends.google.com/trending/rss?geo={geo}"
NS = {"ht": "https://trends.google.com/trending/rss"}


def _strip(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s or "")).strip()


def today(cfg, log=print) -> list[dict]:
    tc = cfg.get("trends", {})
    if not tc.get("enabled", True):
        return []
    geo = tc.get("geo", "IN")
    cache = DATA / "cache" / f"trends_{geo}_{dt.date.today():%Y%m%d}.json"
    if cache.exists():
        try:
            return json.loads(cache.read_text(encoding="utf-8"))
        except Exception:
            pass
    try:
        r = requests.get(FEED.format(geo=geo), timeout=20, headers={"User-Agent": "Mozilla/5.0 LocalShortsStudio"})
        r.raise_for_status()
        root = ET.fromstring(r.content)
        items = []
        for it in root.iter("item"):
            title = _strip(it.findtext("title"))
            traffic = _strip(it.findtext("ht:approx_traffic", default="", namespaces=NS))
            news = [_strip(n.findtext("ht:news_item_title", default="", namespaces=NS))
                    for n in it.findall("ht:news_item", NS)][:2]
            if title:
                items.append({"query": title, "traffic": traffic, "news": [n for n in news if n]})
        items = items[: int(tc.get("max_items", 20))]
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        log(f"  {len(items)} trending searches loaded for {geo}")
        return items
    except Exception as e:
        log(f"  · trends unavailable today ({str(e)[:80]})")
        return []


def prompt_block(cfg, log=print) -> str:
    items = today(cfg, log)
    d = dt.date.today()
    lines = [f"Today's date: {d:%d %B %Y}. Anniversaries of events in the coming 7 days make strong hooks "
             "('आज ही के दिन...'), but only if the date is certain."]
    if items:
        lines.append("Trending searches in India today (with a news headline when available):")
        for it in items:
            extra = f" — {it['news'][0]}" if it.get("news") else ""
            lines.append(f"- {it['query']} ({it.get('traffic', '')}){extra}")
        lines.append("If, and only if, one of these has a REAL connection to the channel niche (a film or series "
                     "about a real historical person, a place or monument in the news, an anniversary, a mythology "
                     "story people are searching because of a release), make 2-3 of your ideas 'the true story "
                     "behind' that trend and set \"trend\" to the trending search. Never invent a link, never cover "
                     "breaking news, politics, crime or tragedy itself.")
    return "\n".join(lines)
