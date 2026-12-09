"""Two-way AI phone agent — BUILT, FENCED, and INERT by default.

Fences (all must pass before a real call is placed):
  1. BLAND_API_KEY must be set (no key -> inert).
  2. The target number must be on JARVIS_PHONE_ALLOWLIST (comma-separated E.164).
  3. --confirm must be passed; without it this is a dry run that places no call.
  4. The agent's task always opens by disclosing it is an automated assistant.
  5. CLI only — never reachable from the voice/web brain.

History (from memory): the Bland key authenticated but the POST was blocked by
Bland's Cloudflare from urllib, and routing it through curl was declined by the
auto-mode safety classifier. So real dialing is effectively paused; this module
builds and validates the request and stays safe-by-default.
"""
import json
import os
import re
import urllib.request

BLAND_URL = "https://api.bland.ai/v1/calls"
E164 = re.compile(r"^\+[1-9]\d{6,14}$")


def allowlist():
    raw = os.environ.get("JARVIS_PHONE_ALLOWLIST", "")
    return [x.strip() for x in raw.split(",") if x.strip()]


def key_present():
    return bool(os.environ.get("BLAND_API_KEY", "").strip())


def _task(purpose):
    disclosure = ("You are an automated assistant calling on behalf of the farm operator. "
                  "State clearly at the start of the call that you are an automated assistant.")
    return f"{disclosure} Purpose of this call: {purpose or 'a brief check-in'}."


def call(number, purpose="", confirm=False):
    """Return (ok, message). Places a real call only if every fence passes."""
    number = (number or "").strip()
    if not E164.match(number):
        return False, f"refused: {number!r} is not a valid E.164 number (e.g. +14155550123)"
    allow = allowlist()
    if not allow:
        return False, "refused: JARVIS_PHONE_ALLOWLIST is empty (no number is permitted)"
    if number not in allow:
        return False, f"refused: {number} is not on JARVIS_PHONE_ALLOWLIST"
    payload = {"phone_number": number, "task": _task(purpose), "voice": "mason",
               "reduce_latency": True}
    if not confirm:
        return True, ("DRY RUN (no call placed). Would POST to Bland:\n"
                      + json.dumps(payload, indent=2)
                      + "\nPass --confirm to attempt the real call.")
    if not key_present():
        return False, "refused: --confirm given but BLAND_API_KEY is not set (inert)"
    try:
        req = urllib.request.Request(
            BLAND_URL, data=json.dumps(payload).encode("utf-8"),
            headers={"content-type": "application/json",
                     "authorization": os.environ["BLAND_API_KEY"]},
            method="POST")
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode("utf-8")
        return True, f"call requested: {body}"
    except Exception as exc:
        return False, (f"call attempt failed ({exc}). Known issue: Bland's Cloudflare "
                       "blocks urllib; this path is paused. Nothing was charged.")
