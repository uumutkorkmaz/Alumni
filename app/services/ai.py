"""Outbound service: a large language model (ddd.md 4.1.11, README "Outbound services: AI assistant").

One small client for any provider with an OpenAI-compatible chat API, chosen in .env:

    AI_PROVIDER     groq (default) or gemini, or "custom" with AI_BASE_URL
    AI_API_KEY      the provider's key (secret: only in .env)
    AI_MODEL        e.g. openai/gpt-oss-120b (Groq) or gemini-2.0-flash (Gemini)
    AI_BASE_URL     optional: the chat completions address, for another provider
    AI_FALLBACK_MODEL  a second model on the same free account, used when the first one's per-minute
                    limit is reached (Groq: openai/gpt-oss-20b; empty = none)
    AI_DAILY_LIMIT  requests per person per day (default 40); answers from the cache do not count

Rules kept here: no names, email addresses or phone numbers are sent (the callers build the prompts
from skills, experience and posting texts only); every call has a timeout; a failure becomes a short
message for the page, never a crash; the AI only suggests, a person decides.
"""
import json
import logging
import os
import sys
import time
import urllib.error
import urllib.request

logger = logging.getLogger("alumni.ai")
logger.setLevel(logging.INFO)
logger.propagate = False
if not logger.handlers:
    out = logging.StreamHandler(sys.stdout)
    out.setFormatter(logging.Formatter("%(asctime)s  AI %(message)s", "%H:%M:%S"))
    logger.addHandler(out)

FALLBACK = {"groq": "openai/gpt-oss-20b"}
PROVIDERS = {
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "openai/gpt-oss-120b"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "gemini-2.0-flash"),
}


class AIError(Exception):
    """A call that did not work; `message` is safe to show on a page."""

    def __init__(self, message: str, status: int = 503) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


def settings() -> dict:
    provider = (os.environ.get("AI_PROVIDER") or "groq").strip().lower()
    url, model = PROVIDERS.get(provider, ("", ""))
    return {
        "provider": provider,
        "url": (os.environ.get("AI_BASE_URL") or "").strip() or url,
        "model": (os.environ.get("AI_MODEL") or "").strip() or model,
        "fallback_model": (os.environ.get("AI_FALLBACK_MODEL", FALLBACK.get(provider, "")) or "").strip(),
        "key_set": bool((os.environ.get("AI_API_KEY") or "").strip()),
        "daily_limit": int(os.environ.get("AI_DAILY_LIMIT") or 40),
    }


def enabled() -> bool:
    cfg = settings()
    return cfg["key_set"] and bool(cfg["url"]) and bool(cfg["model"])


def chat(messages: list[dict], max_tokens: int = 700, temperature: float = 0.4, json_mode: bool = False) -> str:
    """One chat completion. `messages` are {"role": "system"|"user"|"assistant", "content": str}.
    When the model's free per-minute limit is reached (429), the fallback model is tried once."""
    cfg = settings()
    if not enabled():
        raise AIError("The AI assistant is not set up yet (no AI_API_KEY in .env).", 503)
    try:
        return _complete(cfg, cfg["model"], messages, max_tokens, temperature, json_mode)
    except AIError as error:
        if error.status != 429 or not cfg["fallback_model"] or cfg["fallback_model"] == cfg["model"]:
            raise
        logger.info(f"limit reached on {cfg['model']}, trying {cfg['fallback_model']}")
        return _complete(cfg, cfg["fallback_model"], messages, max_tokens, temperature, json_mode)


def _complete(cfg: dict, model: str, messages: list[dict], max_tokens: int, temperature: float, json_mode: bool) -> str:
    body = {"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    if model.startswith("openai/gpt-oss"):
        # A reasoning model: little thinking keeps answers fast and the free quota low.
        body["reasoning_effort"] = "low"
        body["max_tokens"] = max_tokens + 400
    request = urllib.request.Request(
        cfg["url"], data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"Authorization": f"Bearer {os.environ.get('AI_API_KEY', '').strip()}",
                 "Content-Type": "application/json", "User-Agent": "AlumniTrackingSystem/1.0"},
    )
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=40) as answer:
            data = json.loads(answer.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "ignore")[:200]
        logger.info(f"FAILED {cfg['provider']} {error.code}: {detail}")
        if error.code == 429:
            raise AIError("The AI service is busy (its free limit was reached). Try again in a minute.", 429)
        if error.code in (401, 403):
            raise AIError("The AI service refused the key; check AI_API_KEY in .env.", 503)
        raise AIError(f"The AI service answered with an error ({error.code}).", 502)
    except Exception as error:  # network, timeout, bad JSON
        logger.info(f"FAILED {cfg['provider']}: {type(error).__name__}: {str(error)[:150]}")
        raise AIError("The AI service could not be reached. Try again later.", 503)
    try:
        text = data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        raise AIError("The AI service gave an empty answer.", 502)
    usage = data.get("usage") or {}
    logger.info(f"ok {cfg['provider']}/{model} {time.monotonic() - started:.1f}s "
                f"tokens in {usage.get('prompt_tokens', '?')} out {usage.get('completion_tokens', '?')}")
    return tidy(text)


# Models like typographic characters; the pages want plain ones (links such as /job-postings/9 must work).
_PLAIN = str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u00a0": " ", "\u202f": " ", "\u2009": " "})


def tidy(text: str) -> str:
    return (text or "").translate(_PLAIN).strip()


def plain(text: str) -> str:
    """For a text that goes into a form field: no Markdown bold or headings."""
    lines = [line.replace("**", "").lstrip("#").strip() if line.lstrip().startswith("#") else line.replace("**", "")
             for line in tidy(text).splitlines()]
    return "\n".join(line.rstrip() for line in lines).strip()


def chat_json(messages: list[dict], max_tokens: int = 800) -> dict:
    """A completion that must be a JSON object (asked for in the prompt and with JSON mode)."""
    text = chat(messages, max_tokens=max_tokens, temperature=0.2, json_mode=True)
    start, end = text.find("{"), text.rfind("}")
    try:
        return json.loads(text[start:end + 1] if start >= 0 else text)
    except json.JSONDecodeError:
        raise AIError("The AI service did not give a readable answer. Try again.", 502)
