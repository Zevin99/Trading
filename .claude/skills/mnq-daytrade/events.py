"""Desk event log: what each agent did, written as the pipeline runs.

`mnq.py desk` appends one JSON line per step to trader/mnq_events.jsonl. Jarvis serves them at
/api/mnq/events and the Christmas Agent Town acts them out (the named agent walks to the named
building, changes state, says the message), so what the agents do on the island is what the
pipeline really did in this session. Nothing is invented: every message is built from a value
the step computed.

Event fields
  seq      line number (added when read)        run     run id (UTC timestamp)
  ts       ISO time                              stage   kickoff|data|features|signal|plan|odds|ticket|risk|dispatch|done
  agent    town agent key (jarvis sam max quinn mia iris rudy)
  state    working | collab | thinking | idle    where   town building id (hq archive foundry studio tower square ...)
  task     short label                           message what the agent says (a real result)
  to       optional agent key: draws a hand-off link from `agent` to `to`
  reply    optional line the `to` agent answers with (built from the same numbers: a real reply, not chatter)
  dur      seconds the town gives this step on screen (before the next one)
  view     partial dashboard state ({order, odds, signal, setup, halted, paper}) merged as steps arrive
  launch   true on the dispatch step of a READY ticket (the sleigh goes up)
  release  agent keys sent back to idle on the last step
"""
import datetime
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
PATH = os.path.join(REPO, "trader", "mnq_events.jsonl")

AGENT_NAMES = {"jarvis": "Jarvis", "sam": "Sam", "max": "Max", "quinn": "Quinn", "mia": "Mia", "iris": "Iris", "rudy": "Rudy"}


def new_run_id():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def emit(run, stage, agent, state="working", task="", message="", where=None, to=None, dur=11,
         view=None, launch=False, release=None, reply=None, path=None, echo=True):
    path = path or PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rec = {"run": run, "ts": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "stage": stage, "agent": agent, "state": state, "task": task, "message": message, "dur": dur}
    if where:
        rec["where"] = where
    if to:
        rec["to"] = to
    if view:
        rec["view"] = view
    if reply and to:
        rec["reply"] = reply
    if launch:
        rec["launch"] = True
    if release:
        rec["release"] = release
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")
    if echo:
        print("  [%s · %s] %s" % (AGENT_NAMES.get(agent, agent), stage, message or task))
        if rec.get("reply"):
            print("  [%s → %s] %s" % (AGENT_NAMES.get(to, to), AGENT_NAMES.get(agent, agent), reply))
    return rec


def read(path=None):
    """All events with their line numbers as `seq` (1-based)."""
    path = path or PATH
    out = []
    try:
        with open(path, encoding="utf-8") as fh:
            for i, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                rec["seq"] = i
                out.append(rec)
    except OSError:
        pass
    return out


def last_run(path=None):
    """Events of the most recent run id."""
    ev = read(path)
    if not ev:
        return []
    rid = ev[-1]["run"]
    return [e for e in ev if e["run"] == rid]
