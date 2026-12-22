"""Safe saves: the new file is written next to the old one and swapped in whole, so a crash, a shutdown or the updater
closing the app in the middle of a save can never leave a cut-off file behind."""
import json, os, threading, time


def dump(obj, path):
    text = json.dumps(obj)                                   # fails before the old file is touched
    tmp = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text); f.flush(); os.fsync(f.fileno())
        for i in range(6):
            try: os.replace(tmp, path); return
            except PermissionError:                          # Windows: an antivirus or backup tool has it open
                if i == 5: raise
                time.sleep(0.05 * (i + 1))
    finally:
        if os.path.exists(tmp):
            try: os.remove(tmp)
            except OSError: pass
