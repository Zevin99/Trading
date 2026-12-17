"""Self-update from public GitHub Releases (the repo is public): no key needed. Each successful build of the app
publishes TradeDesk-Setup.exe as a release tagged prop-pimpin-build-<N>."""
import json, os, subprocess, sys, urllib.request, urllib.error

REPO = "Zevin99/Trading"
API = "https://api.github.com"
TAG = "prop-pimpin-build-"
UA = {"User-Agent": "prop-pimpin-updater", "Accept": "application/vnd.github+json"}


def _get(url, token=None):
    h = dict(UA)
    if token: h["Authorization"] = "Bearer " + token
    try:
        return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30).read())
    except urllib.error.HTTPError as e:
        if e.code == 403: raise RuntimeError("GitHub is rate-limiting update checks right now; try again in a few minutes.")
        if e.code == 404: raise RuntimeError("Could not find the app's downloads on GitHub (%s)." % REPO)
        raise
    except urllib.error.URLError as e:
        raise RuntimeError("No internet connection to GitHub (%s)." % e.reason)


def current(here):
    p = os.path.join(here, "version.json")
    return json.load(open(p)) if os.path.exists(p) else dict(run=0, sha="dev")


def latest(token=None):
    """Newest published build: {run, sha, when, msg, url, size}."""
    rels = _get("%s/repos/%s/releases?per_page=30" % (API, REPO), token)
    best = None
    for r in rels:
        tag = r.get("tag_name", "")
        if not tag.startswith(TAG) or r.get("draft"): continue
        asset = next((a for a in r.get("assets", []) if a["name"] == "TradeDesk-Setup.exe"), None)
        if not asset: continue
        try: n = int(tag[len(TAG):])
        except ValueError: continue
        if not best or n > best["run"]:
            best = dict(run=n, sha=(r.get("target_commitish") or "")[:7], when=r.get("published_at") or "",
                        msg=(r.get("body") or "").split("\n")[0][:200], url=asset["browser_download_url"], size=asset["size"])
    return best


def install(token, here, log=print):
    """Download the newest installer (public) and run it silently into this same folder. It replaces the program files
    only: your paper records, learned rules, browser logins and data stay. The installer reopens the app when done."""
    lt = latest(token)
    if not lt: raise RuntimeError("no published build found")
    log("downloading build #%d (%.0f MB)..." % (lt["run"], lt["size"] / 1e6))
    stage = os.path.join(here, "_update")
    os.makedirs(stage, exist_ok=True)
    setup = os.path.join(stage, "TradeDesk-Setup.exe")
    with urllib.request.urlopen(urllib.request.Request(lt["url"], headers={"User-Agent": UA["User-Agent"]}), timeout=900) as r, open(setup, "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk: break
            f.write(chunk)
    if os.path.getsize(setup) < 1e6: raise RuntimeError("the download looks incomplete; try again")
    bat = os.path.join(here, "apply_update.bat")
    open(bat, "w").write('@echo off\ntimeout /t 4 /nobreak >nul\nrmdir /s /q "%%~dp0.numba_cache"\n"%s" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS "/DIR=%s"\n' % (setup, here))
    log("update ready; the app will close, install and reopen")
    subprocess.Popen(["cmd", "/c", bat], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return lt


def report_bug(token, title, body):
    """Files a GitHub issue labelled trade-desk-bug. The scheduled fixer agent reads these."""
    data = json.dumps(dict(title=title[:200], body=body[:60000], labels=["trade-desk-bug"])).encode()
    req = urllib.request.Request("%s/repos/%s/issues" % (API, REPO), data=data, method="POST",
                                 headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
                                          "User-Agent": "trade-desk-updater", "Content-Type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=30).read())["html_url"]
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404):
            raise RuntimeError("GitHub refused (%d). The token also needs Issues: Read and write on %s." % (e.code, REPO))
        raise
