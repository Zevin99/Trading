"""Trade Desk launcher.

Two processes, so the windows can never freeze:
  * this one: only the windows (dashboard + docked browser). It imports nothing heavy.
  * the engine (same program started with --server): paper trading, learning, the HTTP API on 127.0.0.1.
The dashboard shows a 'starting' page until the engine answers. Startup errors are shown in the window and saved to
trade-desk-error.log."""
import os, subprocess, sys, threading, time, traceback, urllib.request

FROZEN = getattr(sys, "frozen", False)
HERE = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.abspath(__file__))
RES = getattr(sys, "_MEIPASS", HERE)
PORT = int(os.environ.get("PORT", 8766))
URL = "http://127.0.0.1:%d" % PORT
LOG = os.path.join(HERE, "trade-desk-error.log")
SITES = {"Vest Markets": "https://next.vestmarkets.com", "MyFundedFutures": "https://myfundedfutures.com",
         "Topstep": "https://topstepx.com"}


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


def save_error(err):
    try:
        with open(LOG, "a") as f: f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + err + "\n")
    except Exception:
        pass


def engine_up():
    try:
        urllib.request.urlopen(URL + "/api/state", timeout=2).read(); return True
    except Exception:
        return False


def run_engine():
    """--server mode: the heavy part."""
    close_splash()
    try:
        import desk_app
        desk_app.serve(PORT)
    except BaseException:
        save_error(traceback.format_exc()); raise


LOADING = """<html><body style="margin:0;background:#0d1116;color:#e7ecf2;font:15px system-ui,Segoe UI,sans-serif;display:flex;
align-items:center;justify-content:center;height:100vh"><div style="text-align:center"><div style="font-size:24px;font-weight:700">Trade Desk</div>
<div id="m" style="color:#8b97a6;margin-top:10px">%s</div></div></body></html>"""


class Api:
    """Called from the dashboard page (window.pywebview.api) to drive the docked browser."""
    def __init__(self): self._win = None          # MUST stay private: pywebview walks every public attribute of js_api and hangs on a window object

    def open_site(self, name):
        url = SITES.get(name)
        if url and self._win: self._win.load_url(url); self._win.show(); return True
        return False

    def nav(self, cmd):
        js = {"back": "history.back()", "forward": "history.forward()", "reload": "location.reload()"}.get(cmd)
        if js and self._win: self._win.evaluate_js(js); return True
        return False


def gui():
    if engine_up():
        message("Trade Desk is already open. Look for its window (or its icon on the taskbar).")
        return
    args = [sys.executable, "--server"] if FROZEN else [sys.executable, os.path.abspath(__file__), "--server"]
    eng = subprocess.Popen(args, cwd=HERE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        import webview
    except Exception:
        save_error(traceback.format_exc()); close_splash()
        import webbrowser
        while not engine_up() and eng.poll() is None: time.sleep(1)
        webbrowser.open(URL); eng.wait(); return
    sw, sh = 1920, 1080
    try:
        sc = webview.screens[0]; sw, sh = int(sc.width), int(sc.height)
    except Exception:
        pass
    left = int(sw * 0.58)
    api = Api()
    main = webview.create_window("Trade Desk", html=LOADING % "Starting the engine... (the first launch can take up to a minute)",
                                 x=0, y=0, width=left, height=sh - 60, min_size=(820, 600), js_api=api)
    mode = os.environ.get("TD_BROWSER", "url")             # diagnostics: url | blank | none
    if mode == "url":
        api._win = webview.create_window("Trade Desk browser", SITES["MyFundedFutures"], x=left, y=0, width=sw - left, height=sh - 60)
    elif mode == "blank":
        api._win = webview.create_window("Trade Desk browser", html=LOADING % "Pick a site from the dashboard's top bar.", x=left, y=0, width=sw - left, height=sh - 60)

    def watch():
        t0 = time.time()
        while eng.poll() is None and not engine_up():
            time.sleep(1)
            if time.time() - t0 > 300:
                main.load_html(LOADING % "The engine is taking unusually long. If this stays, send Claude the file trade-desk-error.log.")
        if eng.poll() is None:
            main.load_url(URL)
        else:
            err = open(LOG).read()[-3000:] if os.path.exists(LOG) else "(no log)"
            main.load_html(LOADING % ("The engine stopped while starting. Send Claude this:<pre style='text-align:left;white-space:pre-wrap;font-size:11px;color:#e5645b;max-width:90vw'>%s</pre>" % err.replace("<", "&lt;")))
            return
        code = eng.wait()                                      # engine ended while the window is open
        if code == 3:                                          # it is installing an update: close the windows
            for w in list(webview.windows): w.destroy()
        else:
            main.load_html(LOADING % "The engine stopped (code %s). Close and reopen Trade Desk; if it repeats, send Claude trade-desk-error.log." % code)

    close_splash()
    ico = os.path.join(RES, "assets", "icon.ico")
    try:
        webview.start(watch, private_mode=False, storage_path=os.path.join(HERE, "browser_profile"),
                      icon=ico if os.path.exists(ico) else None)
    finally:
        if eng.poll() is None:
            eng.terminate()


if __name__ == "__main__":
    if "--server" in sys.argv:
        run_engine()
        sys.exit(0)
    try:
        gui()
    except BaseException:
        err = traceback.format_exc(); save_error(err)
        message("Trade Desk could not start.\n\n%s\n\nThis was saved to trade-desk-error.log in the app folder. Send it to Claude." % err[-1500:])
        sys.exit(1)
