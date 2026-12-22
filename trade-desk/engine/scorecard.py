"""The tested strategies shown on the dashboard. strategies.json is a copy of strategies/registry.json, written by strategies/harness.py
after every test, so the list follows the latest results. Nothing here trades."""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__)); FILE = os.path.join(HERE, "strategies.json")
INFO = {   # name in the registry: label, bot kind in the app (None = no bot), the rule in one line
    "gap_up_range_45": ("Gap-Up Range 45", "gap45", "Opens 0.15%+ higher: buy a 5-minute close above the 9:30-10:15 high. Out at 15:55."),
    "volume_spike_breakout": ("Volume Spike", "volspike", "Follow a 5-minute breakout on 3x normal volume. Target 3R."),
    "fvg_zone_killer": ("FVG Zone Killer", "zonekiller", "5-minute gap zones, entered on a 1-minute rejection."),
    "nq_opening_range_30": ("Opening Range 30", "orb30", "First break of the 9:30-10:00 range, either way. Out at 15:55."),
    "vwap_ote_reversal": ("VWAP & OTE Reversal", None, "62-79% pullback that turns back at VWAP, until 11:30. Our version: the original rules were not available."),
    "ote_ifvg": ("OTE + iFVG", None, "Retracement entry confirmed by an inverted fair value gap."),
}
ORDER = {"PASSED": 0, "WATCH": 1, "FAILED": 2}
_C = dict(t=None, rows=[])


def rows():
    try:
        t = os.path.getmtime(FILE)
        if t != _C["t"]:
            out = []
            for k, r in json.load(open(FILE, encoding="utf-8")).items():
                label, kind, rule = INFO.get(k, (k.replace("_", " ").capitalize(), None, "")); a, f = r.get("all") or {}, r.get("fresh") or {}
                out.append(dict(key=k, label=label, kind=kind, rule=rule, verdict=r.get("verdict", "CAN'T TEST"), why=r.get("why", ""), usd=r.get("usd"), n=a.get("n"), win=r.get("win"),
                                dd=r.get("dd"), years=r.get("years"), old_pts=f.get("avg"), old_years=f.get("years"), tested=r.get("tested")))
            out.sort(key=lambda x: (ORDER.get(x["verdict"], 3), -(x["usd"] or 0))); _C.update(t=t, rows=out)
    except (OSError, ValueError, AttributeError): pass          # a damaged file never stops the app
    return _C["rows"]
