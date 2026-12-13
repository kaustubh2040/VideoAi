"""Pluggable text-generation providers with automatic fallback and free-quota management.

Free options: Gemini (free tier; Flash ~20 requests/day, Flash-Lite ~500/day; optional Google Search grounding),
Groq (free tier), Cloudflare Workers AI (10,000 free neurons/day), Ollama (local, no limits).
OpenAI stays available as an optional paid fallback.

Each call has a role:
  "write" - research, script, revision, fact-check: the best model first (Gemini Flash), then Flash-Lite.
  "check" - topic ideas, critique: Flash-Lite first, so the scarce Flash quota is kept for writing.
"""
import json
import re
import time

import requests

from . import quota
from .config import secret

TIMEOUT = 240


class LLMError(RuntimeError):
    pass


class QuotaExhausted(LLMError):
    pass


def _parse_json(text: str):
    text = (text or "").strip()
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if not m:
            raise LLMError("Model did not return JSON")
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            # common small-model slip: trailing commas
            return json.loads(re.sub(r",\s*([}\]])", r"\1", m.group(0)))


def fix_shape(parsed):
    """v4.4: models sometimes wrap the answer in a list. Repair it locally instead of spending another call
    (or falling to a weaker model): a list of scenes becomes {"scenes": [...]}, a one-item or mixed list keeps
    its largest object."""
    if not isinstance(parsed, list):
        return parsed
    dicts = [x for x in parsed if isinstance(x, dict)]
    if not dicts:
        return parsed
    if len(dicts) == 1:
        return dicts[0]
    if all("narration" in d for d in dicts):
        return {"scenes": dicts}
    if all("claim" in d and "status" in d for d in dicts):
        return {"verdicts": dicts}
    if all("topic" in d for d in dicts):  # v4.4.1: a bare list of topic ideas
        return {"ideas": dicts}
    return max(dicts, key=lambda d: len(json.dumps(d, ensure_ascii=False)))


def _post(url, headers, body, model_key, cfg, retries=2):
    """POST with quota pacing. Daily-limit 429s fail fast; per-minute 429s wait the suggested delay once."""
    for attempt in range(retries):
        if not quota.acquire(cfg, model_key):
            raise QuotaExhausted(f"{model_key}: today's free quota is used up (resets at midnight Pacific)")
        r = requests.post(url, headers=headers, json=body, timeout=TIMEOUT)
        if r.status_code == 429:
            kind, delay = quota.classify_429(r.text)
            if kind == "day":
                quota.mark_exhausted(model_key)
                raise QuotaExhausted(f"{model_key}: daily free limit reached")
            if attempt + 1 < retries:
                time.sleep(min(delay + 1, 65))
                continue
            raise LLMError(f"{model_key}: per-minute limit, still busy after waiting")
        if r.status_code >= 500:
            if attempt + 1 < retries:
                time.sleep(8)
                continue
        if r.status_code >= 400:
            raise LLMError(f"{model_key} -> HTTP {r.status_code}: {r.text[:300]}")
        return r.json()
    raise LLMError(f"{model_key}: failed after {retries} tries")


def _message_text(data: dict) -> str:
    """Extracts the answer from OpenAI-style, Cloudflare-wrapped or Responses-style replies."""
    if isinstance(data, dict) and "result" in data and isinstance(data["result"], dict):
        data = data["result"]
    if isinstance(data, dict):
        if isinstance(data.get("response"), str) and data["response"].strip():
            return data["response"]
        for ch in data.get("choices") or []:
            msg = ch.get("message") or {}
            content = msg.get("content")
            if isinstance(content, list):
                content = "".join(c.get("text", "") for c in content if isinstance(c, dict))
            if content and str(content).strip():
                return str(content)
            if ch.get("text"):
                return ch["text"]
        out = data.get("output")
        if isinstance(out, list):  # Responses API format (gpt-oss on some hosts)
            texts = []
            for item in out:
                for c in (item.get("content") or []) if isinstance(item, dict) else []:
                    if isinstance(c, dict) and c.get("type") in ("output_text", "text"):
                        texts.append(c.get("text", ""))
            if "".join(texts).strip():
                return "".join(texts)
        if isinstance(data.get("output_text"), str):
            return data["output_text"]
    return ""


# ---------------------------------------------------------------- providers
def _gemini_models(cfg, role):
    flash = cfg["llm"].get("gemini_model", "gemini-flash-latest")
    lite = cfg["llm"].get("gemini_lite_model", "gemini-flash-lite-latest")
    return [flash, lite] if role == "write" else [lite, flash]


def _gemini(cfg, system, user, want_json, search, role="write", log=print):
    key = secret("GEMINI_API_KEY")
    if not key:
        return None
    last = None
    for model in _gemini_models(cfg, role):
        if not quota.available(cfg, model):
            continue
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": 0.2 if (search or role == "check") else 0.9, "maxOutputTokens": 8192},
        }
        if search:
            body["tools"] = [{"google_search": {}}]
        elif want_json:
            body["generationConfig"]["responseMimeType"] = "application/json"
        try:
            data = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                         {"x-goog-api-key": key, "Content-Type": "application/json"}, body, model, cfg)
        except QuotaExhausted as e:
            log(f"  · {e}; trying the next model")
            last = e
            continue
        cand = (data.get("candidates") or [{}])[0]
        text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []) if isinstance(p, dict))
        if not text:
            last = LLMError(f"{model} returned no text ({cand.get('finishReason', 'unknown reason')})")
            continue
        sources = []
        for ch in cand.get("groundingMetadata", {}).get("groundingChunks", []) or []:
            web = ch.get("web") or {}
            if web.get("uri"):
                sources.append({"title": web.get("title", ""), "url": web["uri"]})
        return text, sources, f"gemini:{model}"
    if last:
        raise last
    raise QuotaExhausted("all Gemini models are out of free quota for today")


def _openai_compatible(url, key, model, system, user, want_json, name, cfg, extra=None, quota_key=None):
    body = {
        "model": model,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user + ("\n\nReply with ONE valid JSON object only, no other text."
                                                          if want_json else "")}],
        "temperature": 0.8,
    }
    if extra:
        body.update(extra)
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    try:
        data = _post(url, headers, body, quota_key or name, cfg)
    except LLMError as e:
        optional = [k for k in (extra or {}) if k in ("reasoning_effort", "include_reasoning")]
        if "HTTP 400" in str(e) and optional:
            for k in optional:  # an older model/host that doesn't accept these options: retry without them
                body.pop(k, None)
            data = _post(url, headers, body, quota_key or name, cfg)
        else:
            raise
    text = _message_text(data)
    if not text.strip():
        raise LLMError(f"{name} returned no text (raw: {json.dumps(data)[:200]})")
    return text, [], f"{name}:{model}"


def _groq(cfg, system, user, want_json, search, role="write", log=print):
    key = secret("GROQ_API_KEY")
    if not key:
        return None
    model = cfg["llm"].get("groq_model", "openai/gpt-oss-120b")
    # No response_format: Groq's strict JSON mode rejects gpt-oss output that is long or contains Hindi
    # ("json_validate_failed"). We ask for JSON in the prompt and parse it ourselves.
    extra = {"max_completion_tokens": 8192}
    if "gpt-oss" in model:
        extra.update({"reasoning_effort": "low", "include_reasoning": False})
    return _openai_compatible("https://api.groq.com/openai/v1/chat/completions", key, model,
                              system, user, want_json, "groq", cfg, extra)


def _cloudflare(cfg, system, user, want_json, search, role="write", log=print):
    acct, token = secret("CLOUDFLARE_ACCOUNT_ID"), secret("CLOUDFLARE_API_TOKEN")
    if not (acct and token):
        return None
    model = cfg["llm"].get("cloudflare_model", "@cf/openai/gpt-oss-120b")
    # Cloudflare's default max_tokens is small; gpt-oss spends it on reasoning and returned an empty answer.
    extra = {"max_tokens": 8192}
    if "gpt-oss" in model:
        extra["reasoning_effort"] = "low"
    return _openai_compatible(f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/v1/chat/completions",
                              token, model, system, user, want_json, "cloudflare", cfg, extra)


def _ollama(cfg, system, user, want_json, search, role="write", log=print):
    url = cfg["llm"].get("ollama_url", "http://localhost:11434").rstrip("/")
    try:
        requests.get(url + "/api/tags", timeout=3).raise_for_status()
    except Exception:
        return None
    model = cfg["llm"].get("ollama_model", "qwen3:8b")
    body = {"model": model, "stream": False, "options": {"temperature": 0.8, "num_ctx": 8192},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if want_json:
        body["format"] = "json"
    r = requests.post(url + "/api/chat", json=body, timeout=900)
    if r.status_code >= 400:
        raise LLMError(f"Ollama HTTP {r.status_code}: {r.text[:300]}")
    return r.json()["message"]["content"], [], f"ollama:{model}"


def _openai(cfg, system, user, want_json, search, role="write", log=print):
    key = secret("OPENAI_API_KEY")
    if not key:
        return None
    return _openai_compatible("https://api.openai.com/v1/chat/completions", key,
                              cfg["llm"].get("openai_model", "gpt-6.2-astra"),
                              system, user, want_json, "openai", cfg)


PROVIDERS = {"gemini": _gemini, "groq": _groq, "cloudflare": _cloudflare,
             "ollama": _ollama, "openai": _openai}

KEYS = {"gemini": "GEMINI_API_KEY", "groq": "GROQ_API_KEY",
        "cloudflare": "CLOUDFLARE_API_TOKEN", "openai": "OPENAI_API_KEY"}


def available(cfg) -> list[str]:
    """Providers that look usable right now (key present or server running)."""
    out = []
    for name in cfg["llm"].get("order", list(PROVIDERS)):
        if name == "mock" or (name in KEYS and secret(KEYS[name])):
            out.append(name)
        elif name == "ollama":
            try:
                requests.get(cfg["llm"].get("ollama_url", "http://localhost:11434") + "/api/tags", timeout=2)
                out.append(name)
            except Exception:
                pass
    return out


def generate(cfg, system: str, user: str, want_json=True, search=False, log=print, role="write"):
    """Returns (parsed_json_dict_or_text, sources, provider_label). Tries providers in order."""
    errors = []
    order = cfg["llm"].get("order", list(PROVIDERS))
    if search and "mock" not in order:
        order = ["gemini"] + [o for o in order if o != "gemini"]
    for name in order:
        if name == "mock":
            from . import mock
            return mock.llm(system, user, want_json), [], "mock"
        fn = PROVIDERS.get(name)
        if not fn:
            continue
        failed = False
        for attempt in range(2 if want_json else 1):
            try:
                res = fn(cfg, system, user, want_json, search and name == "gemini", role=role, log=log)
                if res is None:
                    break
                text, sources, label = res
                if not want_json:
                    return text, sources, label
                parsed = _parse_json(text)
                parsed = fix_shape(parsed)
                if not isinstance(parsed, dict):
                    raise LLMError(f"expected a JSON object, got {type(parsed).__name__}")
                return parsed, sources, label
            except QuotaExhausted as e:
                errors.append(f"{name}: {e}")
                failed = True
                break
            except Exception as e:
                errors.append(f"{name}: {str(e)[:300]}")
                failed = True
                if attempt == 0 and want_json and "HTTP 4" not in str(e) and "per-minute" not in str(e):
                    continue  # one retry for a malformed or empty answer
                break
        if failed:
            log(f"  ! {name} failed, trying next provider ({errors[-1][len(name) + 2:][:160]})")
    raise LLMError("No text provider worked.\n" + "\n".join(errors))
