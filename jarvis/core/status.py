"""Farm status: poll each component's health URL, fall back to pidfile + state file.

Never fabricates numbers. If a feed is unreachable and its state file is missing,
the P&L fields are left as None (the UI renders them as a dash).
"""
import json
import os
import urllib.request

from . import proc


def _http_json(url, timeout=1.2):
    try:
        req = urllib.request.Request(url, headers={"Host": "127.0.0.1"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def _read_state(path):
    if not path or not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def component_status(cfg, name):
    comp = cfg.component(name)
    entry = comp.as_dict()
    data = _http_json(comp.health) if comp.health else None
    pid_up = proc.is_running(cfg, name)
    if data is not None:
        entry.update(up=True, source="http", data=data)
    elif pid_up:
        entry.update(up=True, source="pid", data=_read_state(comp.state_file))
    else:
        state = _read_state(comp.state_file)
        entry.update(up=False, source="state" if state else "down", data=state)
    entry["halted"] = bool(comp.halt_file and os.path.exists(comp.halt_file))
    return entry


def _payout_summary(cfg, comps):
    """Pull payout/profit numbers from whatever feeds are reachable.

    Standing rule: report PAYOUTS per account (withdrawable), not raw P&L.
    """
    out = {"payouts_total": None, "accounts": []}
    total = 0.0
    seen = False
    for c in comps:
        data = c.get("data") or {}
        # topstep paper book
        book = data.get("book") or data
        if isinstance(book, dict) and ("payouts" in book or "balance" in book):
            payouts = book.get("payouts")
            out["accounts"].append({
                "source": c["name"],
                "label": book.get("account") or c["label"],
                "balance": book.get("balance"),
                "day_pnl": book.get("day_pnl"),
                "payouts": payouts,
            })
            if isinstance(payouts, (int, float)):
                total += payouts
                seen = True
        # crypto dock accounts
        for acct in (data.get("accounts") or []):
            p = acct.get("payouts")
            out["accounts"].append({
                "source": c["name"],
                "label": acct.get("name") or acct.get("id"),
                "status": acct.get("status"),
                "payouts": p,
            })
            if isinstance(p, (int, float)):
                total += p
                seen = True
    out["payouts_total"] = round(total, 2) if seen else None
    return out


def summary(cfg):
    comps = [component_status(cfg, n) for n in cfg.components]
    up = sum(1 for c in comps if c["up"])
    halted = any(c["halted"] for c in comps)
    from . import agent
    brain = "claude" if agent.key_present() else "rules"
    return {
        "host": cfg.host,
        "up": up,
        "total": len(comps),
        "halted": halted,
        "brain": brain,
        "components": comps,
        "payouts": _payout_summary(cfg, comps),
    }
