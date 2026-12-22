"""The Prop Pimpin' window: top bar, left sidebar (bots, copy trading, accounts), a built-in browser (with its own
back/forward/reload strip) that can switch to the full dashboard, and a small floating bot window.

Built directly on Windows Forms + Microsoft Edge WebView2 (the engine pywebview uses), because pywebview can only show
web pages as separate windows. Every panel is a page of the local engine (?view=header|sidebar|nav|mini|full) and talks
to this window with window.chrome.webview.postMessage:
  site:<name>  nav:back|forward|reload  view:browser|dashboard  modal:<name>  mini:<bot id>|mini:hide  focus:<bot id>
Raises on any failure so the launcher can fall back to the two-window layout."""
import os, threading, time, traceback, urllib.parse


def _data_url(html):
    return "data:text/html;charset=utf-8," + urllib.parse.quote(html)


def chrome_path():
    """Google Chrome on this PC, or None."""
    try:
        import winreg
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try: p = winreg.QueryValue(root, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe")
            except OSError: continue
            if p and os.path.isfile(p.strip('"')): return p.strip('"')
    except ImportError: pass
    for v in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData"):
        p = os.path.join(os.environ.get(v, ""), "Google", "Chrome", "Application", "chrome.exe")
        if os.environ.get(v) and os.path.isfile(p): return p
    return None


def open_in_chrome(link):
    """Opens a website in the user's own Chrome (their logins and extensions); their default browser if it isn't installed."""
    if urllib.parse.urlsplit(link).scheme not in ("http", "https"): return "none"
    exe = chrome_path()
    if exe:
        import subprocess
        subprocess.Popen([exe, link]); return "chrome"
    import webbrowser
    webbrowser.open(link); return "default"


def run(url, sites, home, profile, ico, engine_up, eng, loading_html, log_path, selftest_path=None):
    import webview.platforms.winforms  # noqa: F401  (loads the WinForms and WebView2 assemblies exactly as pywebview does)
    from System import Uri
    from System.Threading import Thread, ThreadStart, ApartmentState
    from System.Drawing import Icon, Size, Point, Color
    import System.Windows.Forms as WF
    from System.Windows.Forms import MethodInvoker
    from Microsoft.Web.WebView2.WinForms import WebView2, CoreWebView2CreationProperties

    ready, done = threading.Event(), {}
    mjs_path = os.path.join(os.path.dirname(os.path.dirname(ico)), "ui", "mascot.js")
    mascot_js = open(mjs_path, encoding="utf-8").read() if os.path.exists(mjs_path) else ""
    pc_path = os.path.join(os.path.dirname(mjs_path), "paperchart.js")
    if os.path.exists(pc_path): mascot_js += "\n" + open(pc_path, encoding="utf-8").read()

    tv_path = os.path.join(os.path.dirname(mjs_path), "tvread.js")      # reads the numbers shown on the Tradovate page, nothing else
    tv_js = open(tv_path, encoding="utf-8").read() if os.path.exists(tv_path) else ""

    def engine_post(path, body):                               # off the UI thread
        def go():
            import urllib.request, json as _j
            try: urllib.request.urlopen(urllib.request.Request(url + path, data=_j.dumps(body).encode()), timeout=15).read()
            except Exception: pass
        threading.Thread(target=go, daemon=True).start()
    mascot = {"json": None, "url": ""}

    def poll_mascot():                                         # the assistant's lines, fetched off the UI thread
        import urllib.request
        while True:
            if ready.is_set():
                u_ = mascot["url"].upper(); m_ = "BTC" if "BTC" in u_ else "GOLD" if ("GOLD" in u_ or "XAU" in u_) else "NAS100"
                try: mascot["json"] = urllib.request.urlopen(url + "/api/mascot?m=" + m_, timeout=20).read().decode("utf-8")
                except Exception: pass
            time.sleep(4)
    threading.Thread(target=poll_mascot, daemon=True).start()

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
            try:                                                   # every window on this thread: system-DPI aware, whatever
                import ctypes                                      # the splash screen or .NET set for the process. Per-monitor
                u32 = ctypes.windll.user32                         # mode makes the browser cover the other panels.
                u32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
                u32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-2))
            except Exception:
                pass
            WF.Application.EnableVisualStyles()
            dark = Color.FromArgb(11, 14, 19)
            form = WF.Form()
            form.Text = "Prop Pimpin'"
            form.BackColor = dark
            form.AutoScaleMode = getattr(WF.AutoScaleMode, "None")    # sizes below are already scaled for the screen
            form.Size = Size(1600, 950)
            form.WindowState = WF.FormWindowState.Maximized
            if ico and os.path.exists(ico):
                form.Icon = Icon(ico)

            try: k = max(1.0, float(form.DeviceDpi) / 96.0)        # high-DPI screens: scale fixed sizes
            except Exception:
                g = form.CreateGraphics(); k = max(1.0, g.DpiX / 96.0); g.Dispose()
            S = lambda v: int(v * k)
            try:
                import json as _j
                _st = _j.load(open(os.path.join(os.path.dirname(profile), "desk_state", "settings.json")))
                zoom = float(_st.get("zoom", 1.0)); bzoom = float(_st.get("browser_zoom", 0) or 0)
            except Exception:
                zoom, bzoom = 1.0, 0.0
            if bzoom <= 0:                                          # auto: websites at their normal desktop size, so a site
                bzoom = max(0.67, min(1.0, 1.0 / k))                # fits next to the sidebar instead of looking blown up
            bz = {"z": bzoom}

            props = CoreWebView2CreationProperties()
            props.UserDataFolder = profile                        # one profile: your site logins persist

            def wv(dock, h=None, w=None):
                c = WebView2(); c.CreationProperties = props; c.Dock = dock; c.DefaultBackgroundColor = dark
                if h: c.Height = h
                if w: c.Width = w
                return c

            # content area: nav strip + browser, or the full dashboard
            content = WF.Panel(); content.Dock = WF.DockStyle.Fill; content.BackColor = dark
            browser = wv(WF.DockStyle.Fill)
            navstrip = wv(WF.DockStyle.Top, h=S(40))
            dash = wv(WF.DockStyle.Fill); dash.Visible = False
            content.Controls.Add(browser); content.Controls.Add(dash); content.Controls.Add(navstrip)
            sidebar = wv(WF.DockStyle.Left, w=S(280))
            header = wv(WF.DockStyle.Top, h=S(52))
            form.Controls.Add(content); form.Controls.Add(sidebar); form.Controls.Add(header)   # last added docks first

            # the small floating bot window
            mini = WF.Form()
            mini.Text = "Bot"
            mini.FormBorderStyle = WF.FormBorderStyle.SizableToolWindow
            mini.ShowInTaskbar = False
            mini.StartPosition = WF.FormStartPosition.Manual
            mini.ClientSize = Size(S(380), S(560)); mini.MinimumSize = Size(S(320), S(300))
            mini.BackColor = dark
            mini.AutoScaleMode = getattr(WF.AutoScaleMode, "None")
            miniview = wv(WF.DockStyle.Fill)
            mini.Controls.Add(miniview)

            def mini_closing(s, e):                              # closing only hides it
                e.Cancel = True; mini.Hide()
            mini.FormClosing += mini_closing

            # dialogs (Settings, Backups, Guide, Connections, Themes, ...) open in their own window
            dlg = WF.Form()
            dlg.Text = "Prop Pimpin'"
            dlg.FormBorderStyle = WF.FormBorderStyle.SizableToolWindow
            dlg.ShowInTaskbar = False
            dlg.StartPosition = WF.FormStartPosition.Manual
            dlg.ClientSize = Size(S(780), S(680))
            dlg.BackColor = dark
            dlg.AutoScaleMode = getattr(WF.AutoScaleMode, "None")
            dlgview = wv(WF.DockStyle.Fill)
            dlg.Controls.Add(dlgview)
            dlgview.Source = Uri(_data_url("<body style='background:#0b0e13'></body>"))

            def dlg_closing(s, e):
                e.Cancel = True; dlg.Hide()
            dlg.FormClosing += dlg_closing

            loading = Uri(_data_url(loading_html % "Starting the engine... (the first launch can take up to a minute)"))
            dash.Source = loading; dash.Visible = True; browser.Visible = False; navstrip.Visible = False
            for c in (header, sidebar, navstrip, miniview):
                c.Source = Uri(_data_url("<body style='background:#0b0e13'></body>"))
            browser.Source = Uri(sites.get(home) or list(sites.values())[0])

            def post(c, msg):
                try:
                    if c.CoreWebView2 is not None: c.CoreWebView2.PostWebMessageAsString(msg)
                except Exception:
                    pass

            def show(view):
                on_browser = view == "browser"
                browser.Visible = on_browser; navstrip.Visible = on_browser; dash.Visible = not on_browser
                post(header, "view:" + view)

            def show_mini(bid):
                if not mini.Visible:
                    p = form.PointToScreen(Point(sidebar.Width + S(18), header.Height + S(52)))
                    mini.Location = p
                    mini.Show(form)
                post(miniview, "bot:" + bid)

            from System.Drawing import Font, FontStyle, ContentAlignment
            toasts = []

            def show_toast(js):                                   # a small popup under the top bar, like "You're up to date"
                import json as _j
                try: d = _j.loads(js)
                except Exception: return
                for t_ in toasts: t_.Close()
                del toasts[:]
                col = {"ok": Color.FromArgb(34, 197, 94), "warn": Color.FromArgb(245, 158, 11), "bad": Color.FromArgb(239, 68, 68)}.get(d.get("k"), Color.FromArgb(34, 197, 94))
                tf = WF.Form(); tf.FormBorderStyle = getattr(WF.FormBorderStyle, "None"); tf.ShowInTaskbar = False
                tf.StartPosition = WF.FormStartPosition.Manual; tf.BackColor = col; tf.ClientSize = Size(S(400), S(70))
                inner = WF.Panel(); inner.BackColor = Color.FromArgb(15, 22, 20); inner.Location = Point(1, 1); inner.Size = Size(S(400) - 2, S(70) - 2); tf.Controls.Add(inner)
                mark = WF.Label(); mark.Text = {"ok": "\u2713", "warn": "!", "bad": "\u00d7"}.get(d.get("k"), "\u2713"); mark.BackColor = col
                mark.ForeColor = Color.FromArgb(4, 20, 10); mark.Font = Font("Segoe UI", 10.0, FontStyle.Bold); mark.TextAlign = ContentAlignment.MiddleCenter
                mark.Location = Point(S(14), S(22)); mark.Size = Size(S(24), S(24)); inner.Controls.Add(mark)
                t1 = WF.Label(); t1.Text = d.get("t", ""); t1.ForeColor = Color.White; t1.Font = Font("Segoe UI", 10.0, FontStyle.Bold)
                t1.Location = Point(S(50), S(12)); t1.AutoSize = True; inner.Controls.Add(t1)
                t2 = WF.Label(); t2.Text = d.get("s", ""); t2.ForeColor = Color.FromArgb(160, 170, 184); t2.Font = Font("Segoe UI", 8.5)
                t2.Location = Point(S(50), S(36)); t2.Size = Size(S(340), S(28)); inner.Controls.Add(t2)
                p = form.PointToScreen(Point(form.ClientSize.Width - S(420), header.Height + S(8)))
                tf.Location = p
                tf.Show(form)
                toasts.append(tf)
                tm = WF.Timer(); tm.Interval = 4200

                def gone(s, e):
                    tm.Stop()
                    try: tf.Close()
                    except Exception: pass
                tm.Tick += gone; tm.Start()

            def url_changed(s, e):
                try: mascot["url"] = str(browser.Source.AbsoluteUri)
                except Exception: pass
                try: post(navstrip, "url:" + str(browser.Source.AbsoluteUri))
                except Exception: pass
            browser.SourceChanged += url_changed

            def handle(m):
                if m.startswith("site:") and m[5:] in sites:
                    show("browser"); browser.Source = Uri(sites[m[5:]])
                elif m == "nav:back" and browser.CanGoBack: browser.GoBack()
                elif m == "nav:forward" and browser.CanGoForward: browser.GoForward()
                elif m == "nav:reload": browser.Reload()
                elif m == "nav:chrome":                             # this page in the real Google Chrome
                    if open_in_chrome(str(browser.Source.AbsoluteUri) if browser.Source else "") == "default":
                        show_toast('{"t":"Google Chrome not found","s":"Opened in your default browser instead","k":"warn"}')
                elif m in ("view:browser", "view:dashboard"): show(m[5:])
                elif m == "browser:toggle": show("dashboard" if browser.Visible else "browser")
                elif m == "modal:close": dlg.Hide()
                elif m.startswith("modal:"):
                    titles = {"settings": "Settings", "backups": "Backups", "guide": "Guide", "conn": "Connections", "themes": "Themes", "meter": "Today's trades", "journal": "Trade journal"}
                    k_ = m[6:]
                    dlg.Text = "Prop Pimpin' - " + titles.get(k_, k_)
                    dlgview.Source = Uri(url + "/?view=modal&m=" + k_)
                    if not dlg.Visible:
                        b_ = form.Bounds
                        dlg.Location = Point(b_.X + (b_.Width - dlg.Width) // 2, b_.Y + S(90))
                        dlg.Show(form)
                    dlg.Activate()
                elif m.startswith("focus:"): show("dashboard"); post(dash, m)
                elif m.startswith("toast:"): show_toast(m[6:])
                elif m.startswith("vestpx:"):                       # live Vest price from the paper chart
                    _, mk_, px_ = m.split(":", 2); engine_post("/api/vest/price", {"market": mk_, "price": px_})
                elif m.startswith("paper:"):                        # paper Buy / Sell / Flat on the Vest $500 account
                    _, act_, mk_, px_ = m.split(":", 3)
                    if act_ in ("buy", "sell", "flatten"): engine_post("/api/bots/manual", {"id": "vest500", "action": act_, "price": px_, "market": mk_})
                elif m.startswith("zoom:"):
                    z = min(2.0, max(0.6, float(m[5:])))
                    for c in (header, sidebar, navstrip, dash, miniview, dlgview): c.ZoomFactor = z
                elif m.startswith("bzoom:"):                       # website zoom (nav bar - / + / fit)
                    a = m[6:]
                    z = (max(0.67, min(1.0, 1.0 / k)) if a == "fit" else bz["z"] - 0.1 if a == "out" else bz["z"] + 0.1 if a == "in" else float(a))
                    bz["z"] = round(min(2.0, max(0.5, z)), 2)
                    browser.ZoomFactor = bz["z"]
                    post(navstrip, "bzoom:%d" % round(bz["z"] * 100))
                    engine_post("/api/settings", {"browser_zoom": 0 if a == "fit" else bz["z"]})
                elif m == "mini:hide": mini.Hide()
                elif m.startswith("mini:"): show_mini(m[5:])

            def message(s, e):
                try:
                    m = str(e.TryGetWebMessageAsString())
                except Exception:
                    return
                try:
                    handle(m)
                except Exception:
                    open(log_path, "a").write(traceback.format_exc())
            for c in (header, sidebar, navstrip, dash, miniview, dlgview):
                c.WebMessageReceived += message

            # Yes/no questions ("Remove this copy?"): a page's own box is cut off inside a narrow panel, so ask in a real window
            asking = {"f": None, "yes": None}

            def ask(text, only_ok):
                q = WF.Form(); q.Text = "Prop Pimpin'"; q.BackColor = dark; q.AutoScaleMode = getattr(WF.AutoScaleMode, "None")
                q.FormBorderStyle = WF.FormBorderStyle.FixedDialog; q.MaximizeBox = False; q.MinimizeBox = False; q.ShowInTaskbar = False
                if ico and os.path.exists(ico): q.Icon = Icon(ico)
                lab = WF.Label(); lab.Text = text; lab.ForeColor = Color.White; lab.Font = Font("Segoe UI", 11.0); lab.AutoSize = True
                lab.MaximumSize = Size(S(400), 0); lab.Location = Point(S(24), S(22)); q.Controls.Add(lab)
                y = S(22) + lab.PreferredHeight + S(22)

                def button(t, x, col, res):
                    b = WF.Button(); b.Text = t; b.Font = Font("Segoe UI", 10.0, FontStyle.Bold); b.ForeColor = Color.White; b.BackColor = col
                    b.FlatStyle = WF.FlatStyle.Flat; b.Size = Size(S(120), S(36)); b.Location = Point(x, y); b.DialogResult = res; q.Controls.Add(b)
                    return b
                yes = button("OK" if only_ok else "Yes", S(304), Color.FromArgb(185, 28, 28) if not only_ok else Color.FromArgb(21, 128, 61), WF.DialogResult.OK)
                if only_ok: q.AcceptButton = yes
                else:
                    no = button("Cancel", S(172), Color.FromArgb(38, 46, 58), WF.DialogResult.Cancel); q.CancelButton = no; q.ActiveControl = no
                q.ClientSize = Size(S(448), y + S(36) + S(20))
                b_ = form.Bounds; q.StartPosition = WF.FormStartPosition.Manual
                q.Location = Point(b_.X + (b_.Width - q.Width) // 2, b_.Y + (b_.Height - q.Height) // 2)
                asking["f"], asking["yes"] = q, yes
                try: return q.ShowDialog(form) == WF.DialogResult.OK
                finally: asking["f"] = asking["yes"] = None; q.Dispose()

            def question(s, e):
                kind, text, hold = str(e.Kind), str(e.Message), e.GetDeferral()

                def later():                                       # after this event returns: a window may not open inside it
                    try:
                        if kind == "Beforeunload" or ask(text, kind == "Alert"): e.Accept()
                    except Exception: open(log_path, "a").write(traceback.format_exc())      # not accepted = Cancel
                    finally: hold.Complete()
                form.BeginInvoke(MethodInvoker(later))

            def own_questions(s, e):
                if not e.IsSuccess: return
                s.CoreWebView2.Settings.AreDefaultScriptDialogsEnabled = False
                s.CoreWebView2.ScriptDialogOpening += question
            for c in (header, sidebar, navstrip, dash, miniview, dlgview):   # the app's own panels only, never the websites
                c.CoreWebView2InitializationCompleted += own_questions

            def from_browser(s, e):                               # web pages may only send Vest prices and PAPER orders
                try: m = str(e.TryGetWebMessageAsString())
                except Exception: return
                try:
                    src = str(browser.Source.Host).lower()
                except Exception:
                    src = ""
                if "vestmarkets" in src and (m.startswith("vestpx:") or m.startswith("paper:")):
                    try: handle(m)
                    except Exception: open(log_path, "a").write(traceback.format_exc())
            browser.WebMessageReceived += from_browser

            st = {"loaded": False, "shown_err": False, "t": 0}
            timer = WF.Timer(); timer.Interval = 1000

            def tick(s, e):
                st["t"] += 1
                if not st["loaded"] and ready.is_set():
                    st["loaded"] = True; st["t_load"] = st["t"]
                    header.Source = Uri(url + "/?view=header")
                    sidebar.Source = Uri(url + "/?view=sidebar")
                    navstrip.Source = Uri(url + "/?view=nav")
                    miniview.Source = Uri(url + "/?view=mini")
                    dash.Source = Uri(url + "/?view=full&embedded=1")
                    show("browser")
                    for c in (header, sidebar, navstrip, dash, miniview, dlgview):
                        try: c.ZoomFactor = zoom
                        except Exception: pass
                    try: browser.ZoomFactor = bz["z"]
                    except Exception: pass
                    post(navstrip, "bzoom:%d" % round(bz["z"] * 100))
                if st["loaded"] and mascot_js and browser.CoreWebView2 is not None:
                    if not st.get("mjs"):
                        st["mjs"] = True
                        browser.CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync(mascot_js)   # every page; it only wakes on Vest
                        browser.CoreWebView2.ExecuteScriptAsync(mascot_js)
                    if mascot["json"] and st["t"] % 4 == 0:
                        browser.CoreWebView2.ExecuteScriptAsync("window.__ppMascot && window.__ppMascot(" + mascot["json"] + ")")
                try:                                               # Tradovate: read the shown balance every 3 s, only on that site and only if allowed
                    tk = st.get("tv")
                    if tk is not None and tk.IsCompleted:
                        st["tv"] = None
                        if not tk.IsFaulted:
                            import json as _j
                            got = _j.loads(str(tk.Result) or "null"); got = _j.loads(got) if got else None
                            if isinstance(got, dict): engine_post("/api/tradovate", got)
                    if (st["loaded"] and tv_js and st.get("tv") is None and st["t"] % 3 == 0 and '"read_tv": true' in (mascot["json"] or "") and browser.CoreWebView2 is not None
                            and str(browser.Source.Host).lower() == "trader.tradovate.com"):
                        st["tv"] = browser.CoreWebView2.ExecuteScriptAsync(tv_js); st["tv_n"] = st.get("tv_n", 0) + 1
                except Exception: st["tv"] = None; st["tv_err"] = traceback.format_exc()[-160:]
                if done.get("slow") and not st["loaded"] and not st["shown_err"]:
                    st["shown_err"] = True
                    dash.Source = Uri(_data_url(loading_html % "The engine is taking unusually long. If this stays, send Claude the file trade-desk-error.log."))
                if "code" in done:
                    code = done.pop("code")
                    if code == 3:                                  # installing an update: close
                        form.Close(); return
                    err = open(log_path).read()[-3000:] if os.path.exists(log_path) else "(no log)"
                    msg = ("The engine stopped while starting. Send Claude this:<pre style='text-align:left;white-space:pre-wrap;font-size:11px;color:#ef4444;max-width:90vw'>%s</pre>" % err.replace("<", "&lt;")
                           if done.get("early") else "The engine stopped (code %s). Close and reopen Prop Pimpin'; if it repeats, send Claude trade-desk-error.log." % code)
                    show("dashboard"); dash.Source = Uri(_data_url(loading_html % msg))
                if selftest_path and st["loaded"]:                 # CI: drive the window like the buttons do
                    k = st["t"] - st["t_load"]
                    try:
                        if k == 10: handle("site:Topstep")
                        elif k == 18:
                            r = ["browser shows %s" % str(browser.Source.AbsoluteUri)[:60]]
                            handle("view:dashboard"); r.append("dashboard view: dash=%s browser=%s" % (dash.Visible, browser.Visible))
                            handle("view:browser"); r.append("browser view: browser=%s nav=%s" % (browser.Visible, navstrip.Visible))
                            handle("mini:scalper"); r.append("bot window shown=%s" % mini.Visible)
                            handle('toast:{"t":"You\'re up to date","s":"selftest","k":"ok"}'); r.append("toast shown=%s" % (len(toasts) == 1 and toasts[0].Visible))
                            r.append("panels: header=%s sidebar=%s" % (str(header.Source.AbsoluteUri)[-12:], str(sidebar.Source.AbsoluteUri)[-13:]))
                            hb, sb, bb = header.Bounds, sidebar.Bounds, content.Bounds
                            r.append("layout: header h=%d, sidebar w=%d, browser area x=%d y=%d w=%d h=%d, overlap=%s, dpi scale=%.2f"
                                     % (hb.Height, sb.Width, bb.X, bb.Y, bb.Width, bb.Height, bb.X < sb.Right or bb.Y < hb.Bottom, k))
                            header.CoreWebView2.ExecuteScriptAsync("topM('settings')")
                            st["r"] = r
                        elif k == 24:
                            r = st["r"]; r.append("settings click -> dialog shown=%s title=%s" % (dlg.Visible, dlg.Text))
                            st["task"] = dlgview.CoreWebView2.ExecuteScriptAsync("document.getElementById('modalBox').innerText.length")
                        elif k == 27:
                            r = st["r"]
                            try: r.append("settings dialog content chars=%s" % str(st["task"].Result))
                            except Exception as ex_: r.append("settings dialog content: ERROR %r" % ex_)
                            handle("modal:close"); handle("site:Vest Markets")
                            r.append("engine: Chromium %s; Chrome on this PC: %s; bad link refused: %s" % (browser.CoreWebView2.Environment.BrowserVersionString, chrome_path(), open_in_chrome("file:///c:/x") == "none"))
                            z0 = browser.ZoomFactor; handle("bzoom:out"); z1 = browser.ZoomFactor; handle("bzoom:fit")
                            bs = browser.RectangleToScreen(browser.ClientRectangle); ss = sidebar.RectangleToScreen(sidebar.ClientRectangle); hs = header.RectangleToScreen(header.ClientRectangle)
                            r.append("website zoom: start=%.2f, after minus=%.2f, after fit=%.2f || browser on screen x=%d y=%d w=%d h=%d, clear of sidebar=%s, clear of header=%s"
                                     % (z0, z1, browser.ZoomFactor, bs.X, bs.Y, bs.Width, bs.Height, bs.Left >= ss.Right, bs.Top >= hs.Bottom))
                        elif k == 45:
                            st["task2"] = browser.CoreWebView2.ExecuteScriptAsync("JSON.stringify({host:location.host,mascot:!!document.getElementById('ppm'),paperchart:!!document.getElementById('ppx'),source:((document.querySelector('#ppx .src')||{}).textContent||'').slice(0,60),bubble:((document.getElementById('ppmb')||{}).textContent||'').slice(0,80)})")
                        elif k == 48:
                            r = st["r"]
                            try: r.append("vest mascot: %s" % str(st["task2"].Result)[:220])
                            except Exception as ex_: r.append("vest mascot: ERROR %r" % ex_)
                            r.append("mascot data from app: %s" % (mascot["json"] or "none")[:200])
                            handle("site:Tradovate")
                        elif k == 51: sidebar.CoreWebView2.ExecuteScriptAsync("window.__ask='none';setTimeout(()=>{window.__ask=String(confirm('Remove this copy? Its paper record is deleted.'))},0);1")
                        elif k == 54:
                            q_ = asking["f"]; fb = form.Bounds
                            st["r"].append("question box: shown=%s inside app=%s text=%r" % (q_ is not None and q_.Visible, q_ is not None and bool(fb.Contains(q_.Bounds)), str(q_.Controls[0].Text) if q_ is not None else None))
                            if q_ is not None: st["r"].append("question size=%dx%d" % (q_.Width, q_.Height)); asking["yes"].PerformClick()
                        elif k == 57: st["task3"] = sidebar.CoreWebView2.ExecuteScriptAsync("window.__ask")
                        elif k == 60:
                            try: st["r"].append("question answer=%s" % str(st["task3"].Result))
                            except Exception as ex_: st["r"].append("question answer: ERROR %r" % ex_)
                        elif k == 66:
                            r = st["r"]; import urllib.request as _u, json as _j2
                            try: seen_ = _j2.loads(_u.urlopen(url + "/api/state", timeout=20).read().decode("utf-8"))["real"]["state"]
                            except Exception as ex_: seen_ = "ERROR %r" % ex_
                            r.append("tradovate reader: page=%s reads=%s state=%s err=%s" % (str(browser.Source.Host), st.get("tv_n", 0), seen_, st.get("tv_err")))
                            open(selftest_path, "w").write(" || ".join(r) + "\n")
                    except Exception:
                        open(selftest_path, "w").write("window selftest ERROR " + traceback.format_exc().replace("\n", " | "))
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
