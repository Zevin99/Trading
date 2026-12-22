"""Optional real-Claude brain for answering questions (NOT for acting).

Uses the Anthropic Messages API over stdlib urllib so there are no pip deps. A key
is read from ANTHROPIC_API_KEY or jarvis/anthropic_key.txt and must look like a real
key (`sk-ant-...`); an `org_...` organization id is explicitly rejected (the user kept
pasting one). With no valid key, the brain degrades to deterministic rules (brain.py).

The agent only ever returns TEXT. It never starts/stops/halts anything — control.py
is the only thing that acts, and only from deterministic rule matches.
"""
import json
import os
import urllib.request

from . import config

API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"


class NoKey(Exception):
    pass


def _key_file():
    return os.path.join(config.HERE, "anthropic_key.txt")


def get_key():
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        kf = _key_file()
        if os.path.exists(kf):
            with open(kf, encoding="utf-8") as fh:
                key = fh.read().strip()
    if not key:
        return None
    if key.startswith("org_"):
        return None  # that's an organization id, not an API key
    if not key.startswith("sk-ant-"):
        return None
    return key


def key_present():
    return get_key() is not None


def model():
    return os.environ.get("JARVIS_MODEL") or config.load().model


def ask(question, context="", system=None, timeout=30):
    key = get_key()
    if not key:
        raise NoKey("no valid sk-ant- key (env ANTHROPIC_API_KEY or jarvis/anthropic_key.txt)")
    sys_prompt = system or (
        "You are Jarvis, the voice/brain of a localhost paper-trading 'prop farm'. "
        "Answer briefly and honestly. You can explain status and numbers but you never "
        "take actions — farm control is handled by deterministic rules, not by you. "
        "Report 'profit' as payout numbers per account (withdrawable), not raw P&L. "
        "Never invent account data; if a number is unknown, say so."
    )
    content = question if not context else f"Farm context:\n{context}\n\nQuestion: {question}"
    payload = {
        "model": model(),
        "max_tokens": 4000,                          # the model's thinking counts against this too
        "output_config": {"effort": "low"},
        "system": sys_prompt,
        "messages": [{"role": "user", "content": content}],
    }
    req = urllib.request.Request(
        API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "content-type": "application/json",
            "x-api-key": key,
            "anthropic-version": ANTHROPIC_VERSION,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    parts = data.get("content", [])
    text = "".join(p.get("text", "") for p in parts if p.get("type") == "text").strip()
    if not text:
        raise RuntimeError("Claude gave no answer (stop reason: %s)" % data.get("stop_reason"))
    return text


def test():
    """Return (ok, message) for `jarvis brain --test`."""
    if not key_present():
        return False, "brain=rules (no valid sk-ant- key found)"
    try:
        reply = ask("Reply with exactly: Jarvis online.", timeout=20)
        return True, f"brain=claude ({model()}) — live: {reply!r}"
    except NoKey as exc:
        return False, f"brain=rules ({exc})"
    except Exception as exc:  # network/auth error
        return False, f"brain=claude key present but call failed: {exc}"
