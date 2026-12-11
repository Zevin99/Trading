#!/usr/bin/env python3
"""The duty runner: every job runs for real and reports what it computed; the log the town reads is well formed.

    python jarvis/test_duties.py
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import duties  # noqa: E402

ok = 0


def check(name, cond, extra=""):
    global ok
    assert cond, "%s %s" % (name, extra)
    ok += 1
    print("  ok  %s %s" % (name, extra))


def main():
    tmp = os.path.join(tempfile.mkdtemp(), "duty_events.jsonl")
    c = duties.Ctx()
    jobs = [(a, j) for a in duties.ORDER for j in duties.JOBS[a]]
    check("every agent has at least 3 real jobs", all(len(duties.JOBS[a]) >= 3 for a in duties.ORDER))
    for a, j in jobs:
        rec = duties.run_job(c, a, j, path=tmp)
        net = j[0] == "live_quote"
        if net and not rec["ok"]:
            print("  --  %s/%s needs the network: %s" % (a, j[0], rec["message"]))
            continue
        check("%s/%s ran" % (a, j[0]), rec["ok"] and len(rec["message"]) > 20, "-> " + rec["message"][:90])
    rows = [json.loads(l) for l in open(tmp, encoding="utf-8")]
    check("two events per job (start, done)", len(rows) == 2 * len(jobs) and [r["phase"] for r in rows[:2]] == ["start", "done"])
    # a failing job is logged as a failure with the real error, not hidden
    rec = duties.run_job(c, "sam", ("boom", "a job that breaks", "archive", "work", lambda c: 1 / 0), path=tmp)
    check("a failing job logs ok=false and says why", not rec["ok"] and "division by zero" in rec["message"], rec["message"])
    e = duties.events(0, path=tmp)
    check("events(): sequence numbers, newest last, runner alive", e["last"] == len(rows) + 2 and e["events"][-1]["seq"] == e["last"] and e["alive"])
    e2 = duties.events(e["last"] - 2, path=tmp)
    check("events(after): only the fresh ones", len(e2["events"]) == 2)
    e3 = duties.events(10 ** 6, path=tmp)
    check("events(after beyond the end, e.g. after a trim): starts over", len(e3["events"]) == len(e["events"]))
    print("\nALL %d CHECKS PASSED" % ok)


if __name__ == "__main__":
    main()
