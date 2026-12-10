"""Two-way AI phone agent (Bland.ai) — BUILT, FENCED, safe-by-default.

Jarvis can place a real call to YOUR phone, with hard fences (all must pass):
  1. BLAND_API_KEY must be set (no key -> inert).
  2. The target number must be on JARVIS_PHONE_ALLOWLIST (comma-separated E.164).
  3. --confirm must be passed; without it this is a DRY RUN that places no call.
  4. Every call opens by disclosing it is an automated assistant (robocall compliance).
  5. CLI only — NEVER reachable from the voice/web brain (a spoken "call me" can't dial).

Your phone number and the Bland key live ONLY in local env/gitignored config — never
in chat or git. Set, e.g. (keep these out of version control):
  export BLAND_API_KEY="..."                 # your Bland.ai key
  export JARVIS_PHONE_ALLOWLIST="+14155550123"
  export JARVIS_PHONE_ME="+14155550123"      # optional: default target for `call-me`
  export JARVIS_PHONE_VOICE="mason"          # optional Bland voice
  export JARVIS_PHONE_FROM="+1..."           # optional caller-ID you own on Bland

Transport: tries urllib with a browser User-Agent; if that is blocked (Cloudflare 403,
the issue seen before), it falls back to `curl` (real TLS stack) with the key passed via
a stdin curl-config so it never lands in argv or shell history.
"""
import json
import os
import re
import subprocess
import tempfile
import urllib.request

BLAND_URL = "https://api.bland.ai/v1/calls"
E164 = re.compile(r"^\+[1-9]\d{6,14}$")
USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/125.0 Safari/537.36")


def allowlist():
    raw = os.environ.get("JARVIS_PHONE_ALLOWLIST", "")
    return [x.strip() for x in raw.split(",") if x.strip()]


def key_present():
    return bool(os.environ.get("BLAND_API_KEY", "").strip())


def my_number():
    """The user's own number: JARVIS_PHONE_ME, else the first allowlisted number."""
    me = os.environ.get("JARVIS_PHONE_ME", "").strip()
    if me:
        return me
    allow = allowlist()
    return allow[0] if allow else ""


def _task(purpose):
    return ("You are J.A.R.V.I.S., an automated assistant calling on behalf of the farm "
            "operator. Clearly state at the very start that you are an automated assistant. "
            f"Purpose of this call: {purpose or 'a brief farm check-in'}. Keep it short, "
            "answer questions about farm status if asked, and never take financial actions.")


def _payload(number, purpose):
    p = {
        "phone_number": number,
        "task": _task(purpose),
        "first_sentence": "Hello, this is J.A.R.V.I.S., an automated assistant calling on "
                          "behalf of the farm operator.",
        "voice": os.environ.get("JARVIS_PHONE_VOICE", "mason"),
        "wait_for_greeting": True,
        "record": False,
        "max_duration": 5,
        "reduce_latency": True,
    }
    frm = os.environ.get("JARVIS_PHONE_FROM", "").strip()
    if frm:
        p["from"] = frm
    return p


def _post_urllib(payload):
    req = urllib.request.Request(
        BLAND_URL, data=json.dumps(payload).encode("utf-8"),
        headers={"content-type": "application/json",
                 "accept": "application/json",
                 "user-agent": USER_AGENT,
                 "authorization": os.environ["BLAND_API_KEY"]},
        method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8")


def _post_curl(payload):
    """Fallback for Cloudflare blocks: key via stdin curl-config (never in argv)."""
    tf = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    try:
        json.dump(payload, tf)
        tf.close()
        cfg = "\n".join([
            f'url = "{BLAND_URL}"',
            'request = "POST"',
            f'header = "authorization: {os.environ.get("BLAND_API_KEY", "")}"',
            'header = "content-type: application/json"',
            'header = "accept: application/json"',
            f'header = "user-agent: {USER_AGENT}"',
            f'data = "@{tf.name}"',
            "silent",
            "show-error",
        ]) + "\n"
        proc = subprocess.run(["curl", "-K", "-"], input=cfg, capture_output=True,
                              text=True, timeout=30)
        if proc.returncode != 0:
            return False, f"curl rc={proc.returncode}: {proc.stderr.strip()[:200]}"
        return True, (proc.stdout.strip()[:500] or "(empty response)")
    finally:
        try:
            os.unlink(tf.name)
        except OSError:
            pass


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
    payload = _payload(number, purpose)
    if not confirm:
        safe = dict(payload, phone_number="+1••••••" + number[-4:])
        return True, ("DRY RUN (no call placed). Would POST to Bland:\n"
                      + json.dumps(safe, indent=2)
                      + "\nPass --confirm to place the real call.")
    if not key_present():
        return False, "refused: --confirm given but BLAND_API_KEY is not set (inert)"
    try:
        return True, f"call requested (urllib): {_post_urllib(payload)[:500]}"
    except Exception as exc:
        ok, body = _post_curl(payload)
        if ok:
            return True, f"call requested (curl fallback): {body}"
        return False, (f"call failed. urllib: {exc}. curl fallback: {body}. "
                       "Check BLAND_API_KEY and that the number is Bland-verified; "
                       "nothing was charged if no call id came back.")


def call_me(purpose="", confirm=False):
    """Call the user's own phone (JARVIS_PHONE_ME or first allowlisted number)."""
    me = my_number()
    if not me:
        return False, ("refused: no personal number set (JARVIS_PHONE_ME or "
                       "JARVIS_PHONE_ALLOWLIST).")
    return call(me, purpose, confirm=confirm)
