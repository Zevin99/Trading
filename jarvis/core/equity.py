"""Read the live equity time series the bots log, for the Jarvis /chart page.

Honest by construction: it only returns points that were actually logged. If a bot has
never run, its series is empty and the chart says so — nothing is fabricated.
"""
import json
import os


def _state_dirs(cfg):
    """(perps_state_dir, futures_state_dir) resolved from the registry, same as knowledge.py."""
    perps = None
    crypto = cfg.components.get("crypto") if getattr(cfg, "components", None) else None
    if crypto and getattr(crypto, "state_file", None):
        perps = os.path.dirname(crypto.state_file)
    elif crypto and getattr(crypto, "cwd", None):
        perps = os.path.join(crypto.cwd, "state")
    futures = os.path.join(getattr(cfg, "farm_root", "."), "farm", "state")
    return perps, futures


def _read_jsonl(path, limit=1500):
    if not path or not os.path.exists(path):
        return []
    out = []
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        return []
    return out[-limit:]


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _levels(live):
    """Pull the limit lines (floor/daily/target/start) from a live risk block, if present."""
    if not isinstance(live, dict) or not isinstance(live.get("risk"), dict):
        return None
    r = live["risk"]
    return {k: r.get(k) for k in ("start_equity", "floor_level", "daily_floor", "target_level")}


def series(cfg):
    """Return {perps:{points,levels,status}, futures:{...}} for the chart."""
    perps_dir, fut_dir = _state_dirs(cfg)
    perps_pts = _read_jsonl(os.path.join(perps_dir, "mfp_equity.jsonl")) if perps_dir else []
    fut_pts = _read_jsonl(os.path.join(fut_dir, "tradovate_equity.jsonl")) if fut_dir else []
    perps_live = _read_json(os.path.join(perps_dir, "mfp_live.json")) if perps_dir else None
    fut_live = _read_json(os.path.join(fut_dir, "tradovate_live.json")) if fut_dir else None
    return {
        "perps": {"label": "Perps (MFP)", "points": perps_pts, "levels": _levels(perps_live),
                  "status": (perps_live or {}).get("status")},
        "futures": {"label": "Futures (MFFU 25K)", "points": fut_pts, "levels": _levels(fut_live),
                    "status": (fut_live or {}).get("status")},
    }
