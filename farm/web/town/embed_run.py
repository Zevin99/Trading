#!/usr/bin/env python3
"""Embed real desk runs into the town build, so the hosted artifact can replay them.

  python3 embed_run.py                      # the runs in trader/mnq_events.jsonl, newest 2, oldest first
  python3 embed_run.py --runs 2 --labels "label one" "label two"

Reads trader/mnq_events.jsonl (written by `mnq.py desk`), writes src/mnq_run.json, which build.mjs
bundles into agent-town.html. The events are copied as they were logged; this script only trims the
`view` payloads that the town card does not use, and adds the label. It never edits a message or a number.
"""
import argparse
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
KEEP_ACCOUNT = ("floor_headroom",)


def trim(view):
    """Drop what the town card never shows (keeps the file small); values are untouched."""
    v = json.loads(json.dumps(view))
    if isinstance(v.get("order"), dict):
        o = v["order"]
        for k in ("notes", "route", "created_at"):
            o.pop(k, None)
        if isinstance(o.get("account"), dict):
            o["account"] = {k: o["account"][k] for k in KEEP_ACCOUNT if k in o["account"]}
    if isinstance(v.get("odds"), dict):
        v["odds"].pop("history", None)
        v["odds"].pop("verdict", None)
    for k in ("instrument", "has_order", "has_plan", "has_odds"):
        v.pop(k, None)
    return v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--events", default=os.path.join(REPO, "trader", "mnq_events.jsonl"))
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--labels", nargs="*", default=[])
    ap.add_argument("--out", default=os.path.join(HERE, "src", "mnq_run.json"))
    a = ap.parse_args()
    rows, order = {}, []
    with open(a.events, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            e = json.loads(line)
            if e["run"] not in rows:
                rows[e["run"]] = []
                order.append(e["run"])
            if "view" in e:
                e["view"] = trim(e["view"])
            rows[e["run"]].append(e)
    pick = order[-a.runs:]
    runs = []
    for i, rid in enumerate(pick):
        label = a.labels[i] if i < len(a.labels) else rid
        runs.append({"run": rid, "label": label, "events": rows[rid]})
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump({"runs": runs}, fh, indent=1)
    print("wrote %s: %d run(s), %d events, %d KB" % (os.path.relpath(a.out, REPO), len(runs), sum(len(r["events"]) for r in runs), os.path.getsize(a.out) // 1024))


if __name__ == "__main__":
    main()
