"""Self-update from the repo's GitHub Actions builds. The repo is private, so this needs a GitHub token with
read access to Actions on that one repository, saved on this computer only."""
import json, os, subprocess, sys, urllib.request, urllib.error, zipfile, io

REPO = "Zevin99/Trading"
WORKFLOW = "build-trade-desk.yml"
BRANCH = "claude/awesome-dirac-0m54a2"
API = "https://api.github.com"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None


def _get(url, token, raw=False):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
                                               "User-Agent": "trade-desk-updater"})
    try:
        r = urllib.request.build_opener(_NoRedirect).open(req, timeout=30)
        body = r.read()
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308):                   # artifact zips redirect to signed storage: no auth there
            return urllib.request.urlopen(urllib.request.Request(e.headers["Location"], headers={"User-Agent": "trade-desk-updater"}), timeout=600).read()
        if e.code in (401, 403, 404):
            raise RuntimeError("GitHub refused the token (%d). It needs read access to Actions on %s." % (e.code, REPO))
        raise
    return body if raw else json.loads(body)


def current(here):
    p = os.path.join(here, "version.json")
    return json.load(open(p)) if os.path.exists(p) else dict(run=0, sha="dev")


def latest(token):
    j = _get("%s/repos/%s/actions/workflows/%s/runs?branch=%s&status=success&per_page=1" % (API, REPO, WORKFLOW, BRANCH), token)
    if not j.get("workflow_runs"): return None
    r = j["workflow_runs"][0]
    return dict(run=r["run_number"], id=r["id"], sha=r["head_sha"][:7], when=r["created_at"], msg=(r.get("head_commit") or {}).get("message", "").split("\n")[0])


def install(token, here, log=print):
    """Download the newest installer and run it silently into this same folder. It replaces the program files only:
    your paper records, learned rules, browser logins and data stay. The installer restarts the app when done."""
    lt = latest(token)
    if not lt: raise RuntimeError("no successful build found")
    arts = _get("%s/repos/%s/actions/runs/%d/artifacts" % (API, REPO, lt["id"]), token)["artifacts"]
    art = next((a for a in arts if a["name"] == "TradeDesk-Setup" and not a.get("expired")), None)
    if not art: raise RuntimeError("that build's download has expired; run a new build")
    log("downloading build #%d (%.0f MB)..." % (lt["run"], art["size_in_bytes"] / 1e6))
    data = _get(art["archive_download_url"], token, raw=True)
    stage = os.path.join(here, "_update")
    os.makedirs(stage, exist_ok=True)
    zipfile.ZipFile(io.BytesIO(data)).extractall(stage)
    setup = os.path.join(stage, "TradeDesk-Setup.exe")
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
