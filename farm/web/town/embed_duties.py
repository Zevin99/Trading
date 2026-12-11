#!/usr/bin/env python3
"""Embed the agents' latest REAL duty results into the town build, so the hosted artifact (no Jarvis behind it)
can replay what each job actually returned.

  python3 embed_duties.py        # reads trader/duty_events.jsonl (written by `jarvis.py duties`) -> src/duty_run.json

For every agent and job it keeps the newest finished run, copied as logged (task, building, message, ok, ms, ts).
It never edits a message or a number; it only drops the `data` payloads the town does not show.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SRC = os.path.join(REPO, "trader", "duty_events.jsonl")
OUT = os.path.join(HERE, "src", "duty_run.json")
KEYS = ("agent", "job", "task", "where", "kind", "ok", "ms", "message", "ts")


def main():
    if not os.path.exists(SRC):
        sys.exit("no %s - run `python jarvis/jarvis.py duties --rounds 1` first" % SRC)
    latest = {}
    for line in open(SRC, encoding="utf-8"):
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("phase") == "done":
            latest[(r["agent"], r["job"])] = {k: r.get(k) for k in KEYS}
    events = sorted(latest.values(), key=lambda r: r["ts"])
    json.dump({"source": "trader/duty_events.jsonl", "events": events}, open(OUT, "w", encoding="utf-8"), indent=1)
    print("wrote %s: %d jobs, %d agents, %d failed" % (OUT, len(events), len({e["agent"] for e in events}), sum(1 for e in events if not e["ok"])))


if __name__ == "__main__":
    main()
