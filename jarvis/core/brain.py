"""Brain router: answers questions, logs turns, logs 'teach me' requests.

Hard safety rule (from the farm design): the brain ANSWERS, it never ACTS. Control
actions (halt/resume/start/stop) happen only through the deterministic CLI/API
handlers in control.py — never from a chat/voice utterance routed here. So a spoken
"halt everything" is acknowledged and refused, it does not trip a kill switch.
"""
import json
import os
import time

from . import agent, knowledge, status

JARVIS_SYSTEM = (
    "You are J.A.R.V.I.S., the British-butler brain of the user's localhost prop-trading "
    "farm. Address the user as 'sir'. Be concise, precise and dry. Treat the farm context "
    "below as ground truth and be scrupulously HONEST about edges, odds and risk — never "
    "hype a strategy, never invent account numbers; if a figure isn't in context, say so. "
    "Report profit as withdrawable payouts per account. You ANSWER only: you never take "
    "actions — farm control is deterministic and CLI-only — so acknowledge any action "
    "request and decline it. Keep replies to a few sentences unless asked to go deep."
)

CONTROL_WORDS = (
    "halt", "kill switch", "stop the", "start the", "shut down", "shutdown",
    "resume", "enable", "disable", "go live", "live trade", "flatten",
)
TEACH_WORDS = ("remember", "from now on", "you should", "make sure you", "note that")
STATUS_WORDS = ("status", "how's the farm", "hows the farm", "how is the farm",
                "up or down", "what's running", "whats running", "pnl", "p&l",
                "payout", "payouts", "profit", "balance", "halted")


def _log(cfg, path, record):
    record = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **record}
    with open(os.path.join(cfg.run_dir, path), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")


def status_text(cfg, summ=None):
    summ = summ or status.summary(cfg)
    lines = [f"Farm: {summ['up']}/{summ['total']} up"
             + (" — HALTED" if summ["halted"] else "")
             + f" · brain={summ['brain']}"]
    for c in summ["components"]:
        mark = "up" if c["up"] else "down"
        extra = " [HALT]" if c.get("halted") else ""
        lines.append(f"  - {c['name']}: {mark}{extra} ({c['label']})")
    pay = summ["payouts"]["payouts_total"]
    lines.append(f"Payouts total (withdrawable): {'—' if pay is None else f'${pay:,.2f}'}")
    return "\n".join(lines)


def offline_answer(cfg, text, summ):
    """Deterministic, knowledgeable answer when there is no Claude key."""
    return knowledge.smart_answer(cfg, text, status_text(cfg, summ))


def ask(cfg, text):
    """Main chat/voice entrypoint. Returns a dict: {reply, mode, acted:False}."""
    text = (text or "").strip()
    summ = status.summary(cfg)

    # 1) teach-me requests are logged for a later reviewed code change
    if any(w in text.lower() for w in TEACH_WORDS):
        _log(cfg, "requests.jsonl", {"request": text})
        reply = ("Logged. I don't rewrite myself live — a reviewed Claude Code session "
                 "reads jarvis/run/requests.jsonl and makes the change.")
        _log(cfg, "conversations.jsonl", {"user": text, "reply": reply, "mode": "teach"})
        return {"reply": reply, "mode": "teach", "acted": False}

    # 2) control intents are refused here — acting is CLI-only and deterministic
    if any(w in text.lower() for w in CONTROL_WORDS):
        reply = ("I answer, I don't act on the farm from chat (safety rule). "
                 "Use the CLI: `jarvis halt`, `jarvis resume`, `jarvis start <name>`, "
                 "`jarvis stop <name>`. Nothing was changed.")
        _log(cfg, "conversations.jsonl", {"user": text, "reply": reply, "mode": "refused"})
        return {"reply": reply, "mode": "refused", "acted": False}

    # 3) questions -> Claude (rich farm brief as context) if a key exists, else smart rules
    if agent.key_present():
        try:
            reply = agent.ask(text, context=knowledge.farm_brief(cfg, status_text(cfg, summ)),
                              system=JARVIS_SYSTEM)
            mode = "claude"
        except Exception as exc:
            reply = offline_answer(cfg, text, summ) + f"\n\n(Claude call failed: {exc})"
            mode = "rules"
    else:
        reply = offline_answer(cfg, text, summ)
        mode = "rules"
    _log(cfg, "conversations.jsonl", {"user": text, "reply": reply, "mode": mode})
    return {"reply": reply, "mode": mode, "acted": False}


def history(cfg, path="conversations.jsonl", n=20):
    fp = os.path.join(cfg.run_dir, path)
    if not os.path.exists(fp):
        return []
    with open(fp, encoding="utf-8") as fh:
        rows = [json.loads(ln) for ln in fh if ln.strip()]
    return rows[-n:]
