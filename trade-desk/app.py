"""Trade Desk launcher. Shows a clear message instead of failing silently: already running, or a startup error."""
import os, sys, traceback, urllib.request

HERE = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", 8766))


def close_splash():
    try:
        import pyi_splash
        pyi_splash.close()
    except Exception:
        pass


def message(text, title="Trade Desk"):
    close_splash()
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, title, 0x40)
    except Exception:
        print(text)


def already_running():
    try:
        urllib.request.urlopen("http://127.0.0.1:%d/api/state" % PORT, timeout=2).read(); return True
    except Exception:
        return False


if __name__ == "__main__":
    if already_running():
        message("Trade Desk is already open. Look for its window (or its icon on the taskbar).")
        sys.exit(0)
    try:
        import desk_app
        desk_app.main(on_ready=close_splash)
    except SystemExit:
        raise
    except BaseException:
        err = traceback.format_exc()
        try:
            open(os.path.join(HERE, "trade-desk-error.log"), "a").write(err)
        except Exception:
            pass
        message("Trade Desk could not start.\n\n%s\n\nThis was saved to trade-desk-error.log in the app folder. Send it to Claude." % err[-1500:])
        sys.exit(1)
