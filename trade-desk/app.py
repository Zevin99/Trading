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
SITES = {"Vest Markets": "https://next.vestmarkets.com", "MyFundedFutures": "https://myfundedfutures.com", "Tradovate": "https://trader.tradovate.com",
         "Topstep": "https://topstepx.com"}


def close_splash():
    try:
        import pyi_splash
        pyi_splash.close()
    except Exception:
        pass


def message(text, title="Prop Pimpin'"):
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
        urllib.request.urlopen(URL + "/api/ping", timeout=2).read(); return True     # /api/ping does not count as a dashboard poll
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
align-items:center;justify-content:center;height:100vh"><div style="text-align:center"><div style="font-size:24px;font-weight:700">Prop Pimpin'</div>
<div id="m" style="color:#8b97a6;margin-top:10px">%s</div></div></body></html>"""


class Api:
    """Called from the dashboard page (window.pywebview.api) to drive the docked browser.
    Everything stored here MUST be private (leading underscore): pywebview walks every public attribute of the js_api
    object and hangs on a window object."""
    def __init__(self, webview, geom):
        self._wv, self._geom, self._win, self._quitting = webview, geom, None, False

    def _make(self, url=None, html=None):
        x, y, w, h = self._geom
        win = self._wv.create_window("Prop Pimpin' browser", url=url, html=html, x=x, y=y, width=w, height=h)

        def closing():                                   # closing the browser only hides it, so a site click can bring it back
            if self._quitting:
                return True
            threading.Thread(target=win.hide, daemon=True).start()
            return False

        def closed():                                    # if it is destroyed anyway, the next click makes a new one
            if self._win is win:
                self._win = None
        win.events.closing += closing
        win.events.closed += closed
        self._win = win
        return win

    def open_site(self, name):
        url = SITES.get(name)
        if not url:
            return False
        if self._win is None:
            self._make(url=url)
        else:
            self._win.load_url(url)
            self._win.show()
            try: self._win.restore()
            except Exception: pass
        return True

    def nav(self, cmd):
        js = {"back": "history.back()", "forward": "history.forward()", "reload": "location.reload()"}.get(cmd)
        if js and self._win: self._win.evaluate_js(js); return True
        return False


class _Attached:
    """An engine left running by an earlier window (e.g. after a crash): reuse it instead of refusing to open."""
    def poll(self): return None if engine_up() else 0
    def wait(self):
        while engine_up(): time.sleep(3)
        return 0
    def terminate(self): pass


def window_open_elsewhere():
    try:
        import json as _j
        return _j.loads(urllib.request.urlopen(URL + "/api/ping", timeout=2).read()).get("since", 99) < 6
    except Exception:
        return False


def dpi_aware():
    """Sharp text on scaled screens. System-DPI awareness is what Windows Forms (and the built-in browser inside it)
    fully supports; per-monitor mode made the browser lay itself out wrong and cover the other panels."""
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)          # PROCESS_SYSTEM_DPI_AWARE
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def gui():
    dpi_aware()
    if engine_up():
        if window_open_elsewhere():
            message("Prop Pimpin' is already open. Look for its window (or its icon on the taskbar).")
            return
        eng = _Attached()
    else:
        args = [sys.executable, "--server"] if FROZEN else [sys.executable, os.path.abspath(__file__), "--server"]
        eng = subprocess.Popen(args, cwd=HERE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    # 1) one window with the browser built in (Windows Forms + WebView2); 2) fall back to the two-window layout
    if sys.platform == "win32" and not os.environ.get("TD_TWO_WINDOWS"):
        try:
            import host
            home = "MyFundedFutures"
            try:
                import json as _j
                home = _j.load(open(os.path.join(HERE, "desk_state", "settings.json"))).get("home_site", home)
            except Exception: pass
            close_splash()
            host.run(URL, SITES, home, os.path.join(HERE, "browser_profile"), os.path.join(RES, "assets", "icon.ico"),
                     engine_up, eng, LOADING, LOG, os.path.join(HERE, "selftest.txt") if os.environ.get("TD_SELFTEST") else None)
            if eng.poll() is None: eng.terminate()
            return
        except Exception:
            save_error("built-in browser window failed, using two windows instead:\n" + traceback.format_exc())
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
    api = Api(webview, (left, 0, sw - left, sh - 60))
    main = webview.create_window("Prop Pimpin'", html=LOADING % "Starting the engine... (the first launch can take up to a minute)",
                                 x=0, y=0, width=left, height=sh - 60, min_size=(820, 600), js_api=api)
    mode = os.environ.get("TD_BROWSER", "url")             # diagnostics: url | blank | none
    if mode == "url":
        home = "MyFundedFutures"
        try:
            import json as _j
            home = _j.load(open(os.path.join(HERE, "desk_state", "settings.json"))).get("home_site", home)
        except Exception: pass
        api._make(url=SITES.get(home, SITES["MyFundedFutures"]))
    elif mode == "blank":
        api._make(html=LOADING % "Pick a site from the dashboard's top bar.")

    def quit_all():                                        # closing the dashboard closes everything
        api._quitting = True
        try:
            if eng.poll() is None: eng.terminate()
        finally:
            os._exit(0)
    main.events.closed += quit_all

    def watch():
        t0, warned = time.time(), False
        while eng.poll() is None and not engine_up():
            time.sleep(1)
            if time.time() - t0 > 300 and not warned:
                warned = True
                main.load_html(LOADING % "The engine is taking unusually long. If this stays, send Claude the file trade-desk-error.log.")
        if eng.poll() is None:
            main.load_url(URL)
            if os.environ.get("TD_SELFTEST"):
                threading.Thread(target=selftest, daemon=True).start()
        else:
            err = open(LOG).read()[-3000:] if os.path.exists(LOG) else "(no log)"
            main.load_html(LOADING % ("The engine stopped while starting. Send Claude this:<pre style='text-align:left;white-space:pre-wrap;font-size:11px;color:#e5645b;max-width:90vw'>%s</pre>" % err.replace("<", "&lt;")))
            return
        code = eng.wait()                                      # engine ended while the window is open
        if code == 3:                                          # it is installing an update: close the windows
            for w in list(webview.windows): w.destroy()
        else:
            main.load_html(LOADING % "The engine stopped (code %s). Close and reopen Prop Pimpin'; if it repeats, send Claude trade-desk-error.log." % code)

    def selftest():                                        # CI: close the browser like the X button, then click sites again
        out = []
        def step(name, fn):
            try: out.append("%s: %s" % (name, fn()))
            except Exception as ex: out.append("%s: ERROR %r" % (name, ex))
            open(os.path.join(HERE, "selftest.txt"), "w").write("\n".join(out))
        time.sleep(5)
        w0 = api._win
        step("close browser", lambda: (w0.destroy(), time.sleep(4), "window object kept=%s" % (api._win is w0))[2])
        step("click Topstep", lambda: (api.open_site("Topstep"), time.sleep(6), "have window=%s new=%s" % (api._win is not None, api._win is not w0))[2])
        step("click MFFU", lambda: (api.open_site("MyFundedFutures"), time.sleep(4), "have window=%s url=%s" % (api._win is not None, api._win.get_current_url() if api._win else None))[2])
        step("windows open", lambda: len(webview.windows))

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
        message("Prop Pimpin' could not start.\n\n%s\n\nThis was saved to trade-desk-error.log in the app folder. Send it to Claude." % err[-1500:])
        sys.exit(1)
