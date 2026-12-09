"""Deterministic farm control: start / stop / restart / halt / resume.

These are the ONLY things that act on the farm, and they are plain rules — never
driven by the LLM. `halt` trips kill switches and stops trading bots but leaves the
read-only feeds up; `resume` clears the kill switches but does NOT start any bot.
"""
import os
import time

from . import proc


def start(cfg, target):
    return [proc.start(cfg, n) for n in cfg.resolve(target)]


def stop(cfg, target):
    return [proc.stop(cfg, n) for n in cfg.resolve(target)]


def restart(cfg, target):
    out = []
    for n in cfg.resolve(target):
        proc.stop(cfg, n)
        time.sleep(0.4)
        out.append(proc.start(cfg, n))
    return out


def up(cfg):
    """Start the read-only feeds only — never the trading bots."""
    feeds = cfg.groups.get("feeds", [n for n, c in cfg.components.items() if c.kind == "feed"])
    return [proc.start(cfg, n) for n in feeds]


def _halt_files(cfg):
    return [c for c in cfg.components.values() if c.halt_file]


def halt(cfg):
    """Trip every kill switch and stop every trading bot. Feeds stay up."""
    out = []
    for comp in _halt_files(cfg):
        os.makedirs(os.path.dirname(comp.halt_file), exist_ok=True)
        with open(comp.halt_file, "w", encoding="utf-8") as fh:
            fh.write(f"HALTED by jarvis at {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        out.append((True, f"{comp.name}: kill switch SET ({os.path.basename(comp.halt_file)})"))
    for name, comp in cfg.components.items():
        if comp.kind == "bot" and proc.is_running(cfg, name):
            out.append(proc.stop(cfg, name))
    if not out:
        out.append((True, "nothing to halt (no kill switches or bots configured)"))
    return out


def resume(cfg):
    """Clear kill switches. Does NOT start any bot (that stays a deliberate action)."""
    out = []
    for comp in _halt_files(cfg):
        if os.path.exists(comp.halt_file):
            os.remove(comp.halt_file)
            out.append((True, f"{comp.name}: kill switch CLEARED"))
        else:
            out.append((True, f"{comp.name}: already clear"))
    out.append((True, "resume done — bots NOT auto-started (start them deliberately)"))
    return out
