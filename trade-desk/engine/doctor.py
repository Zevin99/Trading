"""The built-in bug fixer. Runs before the app loads its saved files, on every start, and from the Fix problems button.

It repairs what it knows how to repair, on this computer, with no internet:
  * a saved file that is damaged or has the wrong shape: restored from the newest backup that has a good copy, else
    started fresh. The damaged original is always kept in desk_state/broken/, never deleted
  * settings with an impossible value: that one setting goes back to its default
  * a bot entry of a kind the app does not know, or listed twice; trades and open positions with impossible numbers
  * a damaged speed cache (.numba_cache): cleared, the app rebuilds it
  * leftovers of interrupted saves
It never changes the app's code, never places a trade and never invents one.
Each finding is dict(what, fix, ok): ok=False means it needs a person."""
import json, math, os, shutil, time, zipfile

KEEP_AUTO = 14
num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def good_trade(t):
    return isinstance(t, dict) and isinstance(t.get("date"), str) and num(t.get("usd"))


def good_pos(p):
    return (isinstance(p, dict) and p.get("side") in (1, -1) and num(p.get("entry")) and p["entry"] > 0
            and num(p.get("qty", 1)) and p.get("qty", 1) > 0 and all(p.get(k) is None or num(p[k]) for k in ("stop", "target")))


def shape_ok(name, d):
    if name in ("bots_index.json", "mascot_journal.json", "scan_obs.json"):
        return isinstance(d, list) and all(isinstance(x, dict) for x in d)
    if not isinstance(d, dict): return False
    if name.startswith("bot_"): return isinstance(d.get("params", {}), dict) and isinstance(d.get("trades", []), list)
    if name.startswith("book_"): return isinstance(d.get("trades", []), list)
    return True


def parse(name, raw):
    d = json.loads(raw)
    if not shape_ok(name, d): raise ValueError("unexpected content")
    return d


def from_backup(name, backup_dir):
    """(content, backup file) of the newest backup holding a good copy of this file."""
    if not os.path.isdir(backup_dir): return None, None
    zips = [os.path.join(backup_dir, f) for f in os.listdir(backup_dir) if f.endswith(".zip")]
    for z in sorted(zips, key=os.path.getmtime, reverse=True):
        try:
            with zipfile.ZipFile(z) as zf:
                if name in zf.namelist(): return parse(name, zf.read(name).decode("utf-8")), os.path.basename(z)
        except Exception: continue
    return None, None


def quarantine(path):
    d = os.path.join(os.path.dirname(path), "broken"); os.makedirs(d, exist_ok=True)
    base = os.path.join(d, time.strftime("%Y%m%d_%H%M%S_") + os.path.basename(path)); to, i = base, 1
    while os.path.exists(to): i += 1; to = "%s.%d" % (base, i)
    os.replace(path, to)
    return to


def fix_content(name, d, defaults, kinds):
    """Repairs values inside a readable file. Returns (content, [what was wrong])."""
    bad = []
    if name == "settings.json":
        for k, v in list(d.items()):
            if k not in defaults: continue
            dv = defaults[k]
            ok = isinstance(v, bool) if isinstance(dv, bool) else num(v) if num(dv) else isinstance(v, str)
            if not ok: d[k] = dv; bad.append("setting %s had an impossible value (%r)" % (k, v))
    elif name == "bots_index.json":
        seen, out = set(), []
        for m in d:
            if m.get("kind") in kinds and isinstance(m.get("id"), str) and m["id"] not in seen:
                seen.add(m["id"]); m.setdefault("label", m["id"]); out.append(m)
            else: bad.append("bot list entry %r is unknown or listed twice" % (m.get("id"),))
        d = out
    elif name.startswith(("bot_", "book_")):
        tr = d.get("trades", []); keep = [t for t in tr if good_trade(t)]
        if len(keep) != len(tr): bad.append("%d trade record(s) with impossible numbers" % (len(tr) - len(keep))); d["trades"] = keep
        for k in ("pos", "shadow"):
            if d.get(k) is not None and not good_pos(d[k]): bad.append("an open paper position with impossible numbers"); d[k] = None
        if name.startswith("bot_") and d.get("kind") in kinds:
            for k, dv in kinds[d["kind"]]["params"].items():
                v = d.get("params", {}).get(k, dv)
                if (num(dv) and not num(v)) or (isinstance(dv, str) and not isinstance(v, str)):
                    d["params"][k] = dv; bad.append("bot setting %s had an impossible value (%r)" % (k, v))
    return d, bad


def check_files(state_dir, backup_dir, defaults, kinds):
    from .safeio import dump
    out = []
    for name in sorted(os.listdir(state_dir)):
        p = os.path.join(state_dir, name)
        if not os.path.isfile(p): continue
        if name.endswith(".tmp"):
            if time.time() - os.path.getmtime(p) > 60:
                try: os.remove(p); out.append(dict(what="leftover of an interrupted save (%s)" % name, fix="removed", ok=True))
                except OSError: pass
            continue
        if not name.endswith(".json"): continue
        try:
            with open(p, encoding="utf-8") as f: d = parse(name, f.read())
        except OSError as ex:
            out.append(dict(what="can't read %s (%s)" % (name, ex), fix="close any program using it, then try again", ok=False)); continue
        except ValueError:
            old, z = from_backup(name, backup_dir)
            try:
                kept = quarantine(p)
                if old is not None: dump(fix_content(name, old, defaults, kinds)[0], p)
            except OSError as ex:
                out.append(dict(what="%s is damaged" % name, fix="could not replace it: %s" % ex, ok=False)); continue
            fix = "restored from %s (anything newer than that backup is not in it)" % z if old is not None else "started fresh: no backup had a good copy"
            out.append(dict(what="%s was damaged" % name, fix=fix + "; the damaged file is kept in desk_state/broken/" + os.path.basename(kept), ok=True)); continue
        new, bad = fix_content(name, d, defaults, kinds)
        if bad:
            try:
                q = os.path.join(state_dir, "broken"); os.makedirs(q, exist_ok=True)
                shutil.copy2(p, os.path.join(q, time.strftime("%Y%m%d_%H%M%S_") + name)); dump(new, p)
                out += [dict(what="%s: %s" % (name, b), fix="repaired (a copy of the original is in desk_state/broken)", ok=True) for b in bad]
            except OSError as ex: out.append(dict(what="%s: %s" % (name, "; ".join(bad)), fix="could not save the repair: %s" % ex, ok=False))
    return out


def check_cache(here, errlog, mark):
    """Clears the speed cache when the error log grew since the last check with an error from it."""
    cache = os.path.join(here, ".numba_cache")
    if not (os.path.isdir(cache) and os.path.exists(errlog)): return []
    size = os.path.getsize(errlog)
    if size <= mark: return []
    with open(errlog, "rb") as f: f.seek(max(mark, size - 200000)); new = f.read().decode("utf-8", "replace")
    if "Traceback" not in new or not any(w in new for w in ("numba/core/caching", "numba\\core\\caching", ".nbi", ".nbc")): return []
    shutil.rmtree(cache, ignore_errors=True)
    gone = not os.path.isdir(cache)
    return [dict(what="the speed cache was damaged", fix="cleared; the next start takes a little longer" if gone else "could not clear .numba_cache: close the app and delete it", ok=gone)]


def check_folder(here):
    out = []
    try:
        p = os.path.join(here, "desk_state", "write_test.tmp")
        with open(p, "w") as f: f.write("ok")
        os.remove(p)
    except OSError as ex: out.append(dict(what="the app can't save in its folder (%s)" % ex, fix="free up disk space, or allow the app in Windows Security > Controlled folder access", ok=False))
    try:
        if shutil.disk_usage(here).free < 200e6: out.append(dict(what="the disk is almost full (under 200 MB free)", fix="free up disk space so trades can be saved", ok=False))
    except OSError: pass
    return out


def daily_backup(state_dir, backup_dir):
    """One automatic backup a day, so a damaged file has a recent good copy. Only its own old ones are pruned."""
    os.makedirs(backup_dir, exist_ok=True)
    p = os.path.join(backup_dir, time.strftime("auto_%Y-%m-%d.zip"))
    if os.path.exists(p): return None
    files = [f for f in os.listdir(state_dir) if f.endswith((".json", ".jsonl")) and os.path.isfile(os.path.join(state_dir, f))]
    if not files: return None
    with zipfile.ZipFile(p + ".tmp", "w", zipfile.ZIP_DEFLATED) as z:
        for f in files: z.write(os.path.join(state_dir, f), f)
    os.replace(p + ".tmp", p)
    for f in sorted(f for f in os.listdir(backup_dir) if f.startswith("auto_") and f.endswith(".zip"))[:-KEEP_AUTO]:
        try: os.remove(os.path.join(backup_dir, f))
        except OSError: pass
    return os.path.basename(p)


def run(here, defaults, kinds):
    """The start-up check. Never raises: a bug in the fixer must not stop the app."""
    state, backups, errlog = (os.path.join(here, x) for x in ("desk_state", "backups", "trade-desk-error.log"))
    markp = os.path.join(state, "doctor.mark"); out = []
    try: mark = int(open(markp).read())
    except Exception: mark = 0
    for name, f in (("folder", lambda: check_folder(here)), ("files", lambda: check_files(state, backups, defaults, kinds)),
                    ("cache", lambda: check_cache(here, errlog, mark))):
        try: out += f()
        except Exception as ex: out.append(dict(what="the %s check itself failed (%s)" % (name, ex), fix="copy a bug report for Claude", ok=False))
    try:
        with open(markp, "w") as f: f.write(str(os.path.getsize(errlog) if os.path.exists(errlog) else 0))
        daily_backup(state, backups)
    except Exception: pass
    return out
