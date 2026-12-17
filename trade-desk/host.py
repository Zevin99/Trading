"""One window with the browser built in: dashboard on the left, a real browser on the right, a draggable divider.

Built directly on Windows Forms + Microsoft Edge WebView2 (the same engine pywebview uses), because pywebview can
only show web pages as separate windows. The dashboard talks to it with window.chrome.webview.postMessage:
  "site:<name>"   open a site in the browser pane       "nav:back" | "nav:forward" | "nav:reload"
  "browser:toggle"  hide / show the browser pane
Raises on any failure so the launcher can fall back to the two-window layout."""
import os, threading, time, traceback, urllib.parse


def _data_url(html):
    return "data:text/html;charset=utf-8," + urllib.parse.quote(html)


def run(url, sites, home, profile, ico, engine_up, eng, loading_html, log_path, selftest_path=None):
    import webview.platforms.winforms  # noqa: F401  (loads the WinForms and WebView2 assemblies exactly as pywebview does)
    from System import Uri
    from System.Threading import Thread, ThreadStart, ApartmentState
    from System.Drawing import Icon, Size
    import System.Windows.Forms as WF
    from Microsoft.Web.WebView2.WinForms import WebView2, CoreWebView2CreationProperties

    ready, done = threading.Event(), {}

    def watch_engine():                                        # off the UI thread: never freezes the window
        t0 = time.time()
        while eng.poll() is None and not engine_up():
            time.sleep(1)
            if time.time() - t0 > 300:
                done.setdefault("slow", True)
        if eng.poll() is None:
            ready.set()
            done["code"] = eng.wait()
        else:
            done["code"] = eng.poll(); done["early"] = True
    threading.Thread(target=watch_engine, daemon=True).start()

    out = {}

    def ui():
        try:
            WF.Application.EnableVisualStyles()
            form = WF.Form()
            form.Text = "Prop Pimpin'"
            form.Size = Size(1600, 950)
            form.WindowState = WF.FormWindowState.Maximized
            if ico and os.path.exists(ico):
                form.Icon = Icon(ico)
            split = WF.SplitContainer()
            split.Dock = WF.DockStyle.Fill
            split.Orientation = WF.Orientation.Vertical
            split.SplitterWidth = 6
            form.Controls.Add(split)

            props = CoreWebView2CreationProperties()
            props.UserDataFolder = profile                        # keeps your site logins between launches
            left, right = WebView2(), WebView2()
            for w in (left, right):
                w.CreationProperties = props
                w.Dock = WF.DockStyle.Fill
            split.Panel1.Controls.Add(left)
            split.Panel2.Controls.Add(right)
            left.Source = Uri(_data_url(loading_html % "Starting the engine... (the first launch can take up to a minute)"))
            right.Source = Uri(sites.get(home) or list(sites.values())[0])

            def shown(s, e):
                try: split.SplitterDistance = int(split.Width * 0.58)
                except Exception: pass
            form.Shown += shown

            def message(s, e):
                try:
                    m = str(e.TryGetWebMessageAsString())
                except Exception:
                    return
                try:
                    if m.startswith("site:") and m[5:] in sites:
                        split.Panel2Collapsed = False
                        right.Source = Uri(sites[m[5:]])
                    elif m == "nav:back" and right.CanGoBack: right.GoBack()
                    elif m == "nav:forward" and right.CanGoForward: right.GoForward()
                    elif m == "nav:reload": right.Reload()
                    elif m == "browser:toggle": split.Panel2Collapsed = not split.Panel2Collapsed
                except Exception:
                    open(log_path, "a").write(traceback.format_exc())
            left.WebMessageReceived += message

            st = {"loaded": False, "shown_err": False, "t": 0}
            timer = WF.Timer()
            timer.Interval = 1000

            def tick(s, e):
                st["t"] += 1
                if not st["loaded"] and ready.is_set():
                    st["loaded"] = True; left.Source = Uri(url)
                if done.get("slow") and not st["loaded"] and not st["shown_err"]:
                    st["shown_err"] = True
                    left.Source = Uri(_data_url(loading_html % "The engine is taking unusually long. If this stays, send Claude the file trade-desk-error.log."))
                if "code" in done:
                    code = done.pop("code")
                    if code == 3:                                  # installing an update: close
                        form.Close(); return
                    err = open(log_path).read()[-3000:] if os.path.exists(log_path) else "(no log)"
                    msg = ("The engine stopped while starting. Send Claude this:<pre style='text-align:left;white-space:pre-wrap;font-size:11px;color:#e5645b;max-width:90vw'>%s</pre>" % err.replace("<", "&lt;")
                           if done.get("early") else "The engine stopped (code %s). Close and reopen Prop Pimpin'; if it repeats, send Claude trade-desk-error.log." % code)
                    left.Source = Uri(_data_url(loading_html % msg))
                if selftest_path and st["loaded"]:                 # CI: drive the built-in browser like the buttons do
                    k = st["t"]
                    try:
                        if k == st.setdefault("t_load", k) + 8:
                            message(None, type("E", (), {"TryGetWebMessageAsString": lambda self: "site:Topstep"})())
                        elif k == st["t_load"] + 16:
                            a = str(right.Source.AbsoluteUri)
                            message(None, type("E", (), {"TryGetWebMessageAsString": lambda self: "browser:toggle"})())
                            b = split.Panel2Collapsed
                            message(None, type("E", (), {"TryGetWebMessageAsString": lambda self: "browser:toggle"})())
                            open(selftest_path, "w").write("built-in browser: site click -> %s\nhide -> collapsed=%s, show -> collapsed=%s\ndashboard -> %s\n"
                                                           % (a, b, split.Panel2Collapsed, str(left.Source.AbsoluteUri)[:40]))
                    except Exception:
                        open(selftest_path, "w").write("built-in browser selftest ERROR " + traceback.format_exc())
            timer.Tick += tick
            timer.Start()
            WF.Application.Run(form)
            out["closed"] = True
        except Exception:
            out["err"] = traceback.format_exc()

    t = Thread(ThreadStart(ui))
    t.SetApartmentState(ApartmentState.STA)
    t.Start()
    t.Join()
    if "err" in out:
        raise RuntimeError(out["err"])
