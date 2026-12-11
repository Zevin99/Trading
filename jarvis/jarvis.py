#!/usr/bin/env python3
"""Jarvis — farm-wide control plane + voice brain.

Pure Python standard library; nothing to install. Controls the paper-trading farm
through the registry in jarvis.config.json (settings.farm_root points at the repo).

Usage:
  jarvis.py status                      whole farm: up/down + payouts
  jarvis.py up                          start the read-only feeds (NOT the bots)
  jarvis.py serve [--open] [--no-duties]   website on :8788; also runs the agents' real standing jobs
  jarvis.py start|stop|restart <name>   name = a component, a group, or 'all'
  jarvis.py halt                        trip kill switches + stop bots (feeds stay up)
  jarvis.py resume                      clear kill switches (does NOT start bots)
  jarvis.py ask "how's the farm?"       answer only — never acts on the farm
  jarvis.py history | requests          recent conversation / teach-me log
  jarvis.py brain [--test]              is the Claude brain on?
  jarvis.py watch [--once]              periodic status poll
  jarvis.py selftest                    sanity checks; touches nothing
  jarvis.py duties [--rounds N] [--gap S] [--only a,b]   the town's agents run their REAL standing jobs
                                        (read-only checks, backtests, quotes, tests) -> trader/duty_events.jsonl
  jarvis.py call <e164> [purpose] [--confirm]   fenced phone agent (inert by default)
  jarvis.py call-me ["purpose"] [--confirm]     call your own phone (JARVIS_PHONE_ME)

Safety: start commands are paper/dry-run; a bot's own live flags are never passed
from here. The LLM answers; deterministic rules act.
"""
import os
import sys
import time

# pythonw-safe: with no console, send output to run/serve.log
if sys.stdout is None or sys.stderr is None:
    _log = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run", "serve.log")
    os.makedirs(os.path.dirname(_log), exist_ok=True)
    _fh = open(_log, "a", buffering=1, encoding="utf-8")
    sys.stdout = sys.stderr = _fh

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import agent, brain, config, control, phone, status  # noqa: E402


def _print_results(results):
    for ok, msg in results:
        print(("  ok  " if ok else " FAIL ") + msg)


def cmd_status(cfg, args):
    print(brain.status_text(cfg))


def cmd_up(cfg, args):
    print("Starting read-only feeds (not the trading bots):")
    _print_results(control.up(cfg))


def cmd_serve(cfg, args):
    from core import server
    server.serve(cfg, open_browser="--open" in args, run_duties="--no-duties" not in args)


def cmd_start(cfg, args):
    if not args:
        print("usage: jarvis.py start <component|group|all>"); return
    _print_results(control.start(cfg, args[0]))


def cmd_stop(cfg, args):
    if not args:
        print("usage: jarvis.py stop <component|group|all>"); return
    _print_results(control.stop(cfg, args[0]))


def cmd_restart(cfg, args):
    if not args:
        print("usage: jarvis.py restart <component|group|all>"); return
    _print_results(control.restart(cfg, args[0]))


def cmd_halt(cfg, args):
    print("HALT — tripping kill switches and stopping trading bots:")
    _print_results(control.halt(cfg))


def cmd_resume(cfg, args):
    print("RESUME — clearing kill switches (bots stay stopped):")
    _print_results(control.resume(cfg))


def cmd_ask(cfg, args):
    text = " ".join(args).strip()
    if not text:
        print('usage: jarvis.py ask "your question"'); return
    out = brain.ask(cfg, text)
    print(f"[{out['mode']}] {out['reply']}")


def cmd_history(cfg, args):
    for row in brain.history(cfg, "conversations.jsonl", 20):
        print(f"{row.get('ts','')}  {row.get('user','')!r} -> {row.get('reply','')!r}")


def cmd_requests(cfg, args):
    for row in brain.history(cfg, "requests.jsonl", 50):
        print(f"{row.get('ts','')}  {row.get('request','')}")


def cmd_brain(cfg, args):
    ok, msg = agent.test() if "--test" in args else (agent.key_present(),
              f"brain={'claude' if agent.key_present() else 'rules'} (model {agent.model()})")
    print(("  ok  " if ok else "  --  ") + msg)


def cmd_watch(cfg, args):
    once = "--once" in args
    while True:
        os.system("")  # noop keep
        print("\n" + time.strftime("%H:%M:%S"))
        print(brain.status_text(cfg))
        if once:
            break
        time.sleep(15)


def cmd_call(cfg, args):
    pos = [a for a in args if not a.startswith("--")]
    if not pos:
        print('usage: jarvis.py call <e164> ["purpose"] [--confirm]'); return
    number = pos[0]
    purpose = " ".join(pos[1:])
    ok, msg = phone.call(number, purpose, confirm="--confirm" in args)
    print(("  ok  " if ok else " FAIL ") + msg)


def cmd_call_me(cfg, args):
    pos = [a for a in args if not a.startswith("--")]
    purpose = " ".join(pos)
    ok, msg = phone.call_me(purpose, confirm="--confirm" in args)
    print(("  ok  " if ok else " FAIL ") + msg)


def cmd_selftest(cfg, args):
    from core import selftest
    rc = selftest.run(cfg)
    sys.exit(rc)


def cmd_duties(cfg, args):
    from core import duties
    def opt(name, cast, default):
        return cast(args[args.index(name) + 1]) if name in args and args.index(name) + 1 < len(args) else default
    only = opt("--only", lambda v: v.split(","), None)
    print("Duty runner: every agent's standing job runs for real (read-only). Ctrl-C to stop.")
    try:
        duties.run(cfg, rounds=opt("--rounds", int, 0), gap=opt("--gap", float, 6.0), only=only)
    except KeyboardInterrupt:
        print("\nduty runner stopped.")


COMMANDS = {
    "status": cmd_status, "up": cmd_up, "serve": cmd_serve,
    "start": cmd_start, "stop": cmd_stop, "restart": cmd_restart,
    "halt": cmd_halt, "resume": cmd_resume, "ask": cmd_ask,
    "history": cmd_history, "requests": cmd_requests, "brain": cmd_brain,
    "watch": cmd_watch, "selftest": cmd_selftest, "call": cmd_call,
    "call-me": cmd_call_me, "duties": cmd_duties,
}


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return
    cmd, rest = argv[0], argv[1:]
    fn = COMMANDS.get(cmd)
    if not fn:
        print(f"unknown command: {cmd}\n")
        print(__doc__)
        return
    cfg = config.load()
    fn(cfg, rest)


if __name__ == "__main__":
    main(sys.argv[1:])
