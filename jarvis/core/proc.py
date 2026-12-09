"""Detached process start/stop for farm components, cross-platform.

Each component gets a pidfile in run/<name>.pid and a logfile run/<name>.log.
Windows: launched with CREATE_NO_WINDOW | DETACHED_PROCESS (no console window),
matching the original's CREATE_NO_WINDOW behaviour.
POSIX: launched with start_new_session=True so it survives Jarvis exiting.
"""
import os
import signal
import subprocess
import sys
import time


def _pidfile(cfg, name):
    return os.path.join(cfg.run_dir, f"{name}.pid")


def _logfile(cfg, name):
    return os.path.join(cfg.run_dir, f"{name}.log")


def _norm_cmd(cmd):
    """Replace a leading 'python'/'python3' with the interpreter actually running
    Jarvis, so components launch under the same Python without hard-coding a path."""
    if cmd and cmd[0] in ("python", "python3"):
        return [sys.executable] + list(cmd[1:])
    return list(cmd)


def read_pid(cfg, name):
    pf = _pidfile(cfg, name)
    if not os.path.exists(pf):
        return None
    try:
        with open(pf) as fh:
            return int(fh.read().strip())
    except (ValueError, OSError):
        return None


def pid_alive(pid):
    if not pid:
        return False
    try:
        if os.name == "nt":
            out = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}"],
                capture_output=True, text=True,
            )
            return str(pid) in out.stdout
        os.kill(pid, 0)
        return True
    except (OSError, ProcessLookupError):
        return False


def is_running(cfg, name):
    return pid_alive(read_pid(cfg, name))


def start(cfg, name):
    """Start a component if not already running. Returns (ok, message)."""
    comp = cfg.component(name)
    if not comp.cmd:
        return False, f"{name}: no start command configured"
    if is_running(cfg, name):
        return True, f"{name}: already running (pid {read_pid(cfg, name)})"
    if not os.path.isdir(comp.cwd):
        return False, f"{name}: working dir missing: {comp.cwd}"
    cmd = _norm_cmd(comp.cmd)
    log = open(_logfile(cfg, name), "ab", buffering=0)
    kwargs = dict(cwd=comp.cwd, stdout=log, stderr=log, stdin=subprocess.DEVNULL)
    if os.name == "nt":
        CREATE_NO_WINDOW = 0x08000000
        DETACHED_PROCESS = 0x00000008
        kwargs["creationflags"] = CREATE_NO_WINDOW | DETACHED_PROCESS
    else:
        kwargs["start_new_session"] = True
    try:
        proc = subprocess.Popen(cmd, **kwargs)
    except OSError as exc:
        return False, f"{name}: failed to launch: {exc}"
    with open(_pidfile(cfg, name), "w") as fh:
        fh.write(str(proc.pid))
    return True, f"{name}: started (pid {proc.pid})"


def stop(cfg, name, timeout=6.0):
    """Stop a component if running. Returns (ok, message)."""
    pid = read_pid(cfg, name)
    if not pid_alive(pid):
        _clear_pidfile(cfg, name)
        return True, f"{name}: not running"
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                           capture_output=True)
        else:
            os.kill(pid, signal.SIGTERM)
    except OSError as exc:
        return False, f"{name}: stop failed: {exc}"
    deadline = time.time() + timeout
    while time.time() < deadline and pid_alive(pid):
        time.sleep(0.2)
    if pid_alive(pid) and os.name != "nt":
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
    _clear_pidfile(cfg, name)
    return True, f"{name}: stopped"


def _clear_pidfile(cfg, name):
    pf = _pidfile(cfg, name)
    try:
        os.remove(pf)
    except OSError:
        pass
