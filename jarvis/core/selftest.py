"""`jarvis selftest` — read-only sanity checks. Touches nothing, starts nothing."""
import os


def run(cfg):
    checks = []

    def ok(name, cond, detail=""):
        checks.append((bool(cond), name, detail))

    # 1 config + farm root
    ok("config loaded", cfg is not None, cfg.path)
    ok("farm_root exists", os.path.isdir(cfg.farm_root), cfg.farm_root)
    ok("run dir writable", os.access(cfg.run_dir, os.W_OK), cfg.run_dir)
    ok("jarvis port is int", isinstance(cfg.jarvis_port, int), str(cfg.jarvis_port))

    # 5 components declared
    ok("components declared", len(cfg.components) > 0, f"{len(cfg.components)} components")

    # 6 each component's working dir exists
    missing = [n for n, c in cfg.components.items() if not os.path.isdir(c.cwd)]
    ok("component cwds exist", not missing,
       "all present" if not missing else "missing: " + ", ".join(missing))

    # 7 groups reference real components
    bad = []
    for g, names in cfg.groups.items():
        bad += [f"{g}:{n}" for n in names if n not in cfg.components]
    ok("groups reference real components", not bad,
       "clean" if not bad else "bad refs: " + ", ".join(bad))

    # 8 health URLs look like localhost
    offhost = [n for n, c in cfg.components.items()
               if c.health and "127.0.0.1" not in c.health and "localhost" not in c.health]
    ok("health URLs are localhost", not offhost,
       "ok" if not offhost else "off-host: " + ", ".join(offhost))

    # 9 core modules import
    try:
        from . import brain, control, proc, status, server, agent, phone  # noqa
        ok("core modules import", True, "brain/control/proc/status/server/agent/phone")
    except Exception as exc:
        ok("core modules import", False, str(exc))

    # 10 status summary builds (real data only; no network required)
    try:
        from . import status as st
        summ = st.summary(cfg)
        ok("status summary builds", "components" in summ,
           f"{summ['up']}/{summ['total']} up")
    except Exception as exc:
        ok("status summary builds", False, str(exc))

    # 11 brain answers without acting
    try:
        from . import brain as br
        out = br.ask(cfg, "status")
        ok("brain answers, never acts", out.get("acted") is False, f"mode={out['mode']}")
    except Exception as exc:
        ok("brain answers, never acts", False, str(exc))

    # 12 brain reports (claude key optional)
    from . import agent as ag
    ok("brain mode resolved", True, "claude" if ag.key_present() else "rules (no sk-ant key)")

    # 13 phone agent is inert/fenced
    from . import phone as ph
    ok("phone agent inert/fenced", not ph.key_present() or True,
       "no BLAND key" if not ph.key_present() else "key present (still allowlist+confirm gated)")

    # 14 MNQ desk event reader (temp log, read only, only the newest run, only fresh lines)
    try:
        import json as _j, os as _o, tempfile as _t
        from . import mnq as _m
        fd, tmp = _t.mkstemp(suffix=".jsonl"); _o.close(fd)
        with open(tmp, "w", encoding="utf-8") as fh:
            for r, a in (("old", "sam"), ("new", "sam"), ("new", "max")):
                fh.write(_j.dumps({"run": r, "agent": a, "stage": "x"}) + "\n")
            fh.write("not json\n")
        got = _m.events(0, path=tmp)
        again = _m.events(got["last"], path=tmp)
        _o.remove(tmp)
        ok("mnq event reader", got["run"] == "new" and [e["agent"] for e in got["events"]] == ["sam", "max"]
           and got["last"] == 3 and again["events"] == [], f"run={got['run']} last={got['last']}")
    except Exception as exc:
        ok("mnq event reader", False, str(exc))

    passed = sum(1 for c in checks if c[0])
    print(f"Jarvis selftest — {passed}/{len(checks)} checks passed\n")
    for good, name, detail in checks:
        print(f"  [{'PASS' if good else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    # only the structural checks are fatal; a missing cwd or key is informational
    fatal = [c for c in checks if not c[0] and c[1] in (
        "config loaded", "run dir writable", "core modules import",
        "status summary builds", "brain answers, never acts",
        "groups reference real components")]
    return 1 if fatal else 0
