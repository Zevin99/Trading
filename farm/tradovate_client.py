#!/usr/bin/env python3
"""Tradovate (NinjaTrader) futures client — safe by default.

Credentials are read from the LOCAL environment, never from code, chat or the repo.
What Tradovate calls an "API Key" is a bundle of secrets; provide it one of two ways:

  1) TRADOVATE_CREDS_FILE = path to a JSON file (keep it OUTSIDE git) holding:
       {"name": "...", "password": "...", "appId": "...",
        "appVersion": "1.0", "cid": "...", "sec": "..."}
  2) individual env vars:
       TRADOVATE_NAME TRADOVATE_PASSWORD TRADOVATE_APPID TRADOVATE_APPVERSION
       TRADOVATE_CID TRADOVATE_SEC  (optional TRADOVATE_DEVICE_ID)

  TRADOVATE_ENV = "demo" (default) or "live".

Auth flow (per docs.ninjatrader.com / partner.tradovate.com):
  POST {base}/auth/accesstokenrequest  with the bundle + deviceId
    -> {accessToken, expirationTime, mdAccessToken, userId, ...}  (~80 min)
  Tokens are cached to runtime/tradovate_token.json and renewed before expiry
  via /auth/renewaccesstoken, so we don't hammer the auth endpoint (it rate-limits).

SAFE BY DEFAULT: the base URL is the DEMO host unless TRADOVATE_ENV=live. Even on
live, place_order()/flatten() refuse unless the caller passes confirm_live=True,
and both refuse while the kill switch (runtime/TRADING_HALTED) is present.
Secrets are never printed or logged.
"""
import json
import os
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME = os.path.join(HERE, "runtime")
TOKEN_FILE = os.path.join(RUNTIME, "tradovate_token.json")
HALT_FILE = os.path.join(RUNTIME, "TRADING_HALTED")

BASES = {
    "demo": "https://demo.tradovateapi.com/v1",
    "live": "https://live.tradovateapi.com/v1",
}


def env_name():
    return "live" if os.environ.get("TRADOVATE_ENV", "demo").lower() == "live" else "demo"


def is_halted():
    return os.path.exists(HALT_FILE)


def _mask(s):
    s = str(s or "")
    return (s[:3] + "…" + s[-2:]) if len(s) > 6 else "***"


class TradovateError(Exception):
    pass


def load_creds():
    """Return the credential bundle from a local file or env. Never logged."""
    path = os.environ.get("TRADOVATE_CREDS_FILE")
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            c = json.load(fh)
    else:
        c = {
            "name": os.environ.get("TRADOVATE_NAME"),
            "password": os.environ.get("TRADOVATE_PASSWORD"),
            "appId": os.environ.get("TRADOVATE_APPID"),
            "appVersion": os.environ.get("TRADOVATE_APPVERSION", "1.0"),
            "cid": os.environ.get("TRADOVATE_CID"),
            "sec": os.environ.get("TRADOVATE_SEC"),
        }
    c.setdefault("appVersion", "1.0")
    c["deviceId"] = os.environ.get("TRADOVATE_DEVICE_ID", "jarvis-farm")
    missing = [k for k in ("name", "password", "appId", "cid", "sec") if not c.get(k)]
    if missing:
        raise TradovateError(
            "missing Tradovate credentials: " + ", ".join(missing)
            + " — set TRADOVATE_CREDS_FILE or the TRADOVATE_* env vars locally (never in chat/git)."
        )
    return c


class TradovateClient:
    def __init__(self, env=None):
        self.env = env or env_name()
        self.base = BASES[self.env]
        self._tok = None
        self._md = None
        self._exp = 0

    # ---- low-level HTTP ----
    def _request(self, method, path, body=None, auth=True, timeout=20):
        url = self.base + path
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if auth:
            headers["Authorization"] = "Bearer " + self._access_token()
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            raise TradovateError("HTTP %s on %s: %s" % (e.code, path, raw[:300]))
        except urllib.error.URLError as e:
            raise TradovateError("network error on %s: %s" % (path, e.reason))
        return json.loads(raw) if raw.strip() else {}

    # ---- auth (cached + renewed) ----
    def _load_cached_token(self):
        try:
            with open(TOKEN_FILE, "r", encoding="utf-8") as fh:
                t = json.load(fh)
            if t.get("env") == self.env and t.get("exp", 0) - time.time() > 120:
                self._tok, self._md, self._exp = t["accessToken"], t.get("md"), t["exp"]
                return True
        except Exception:
            pass
        return False

    def _save_token(self):
        os.makedirs(RUNTIME, exist_ok=True)
        tmp = TOKEN_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"env": self.env, "accessToken": self._tok, "md": self._md, "exp": self._exp}, fh)
        os.replace(tmp, TOKEN_FILE)
        try:
            os.chmod(TOKEN_FILE, 0o600)
        except Exception:
            pass

    def _access_token(self):
        if self._tok and self._exp - time.time() > 120:
            return self._tok
        if self._load_cached_token():
            return self._tok
        return self._authenticate()

    def _authenticate(self):
        c = load_creds()
        body = {
            "name": c["name"], "password": c["password"],
            "appId": c["appId"], "appVersion": c.get("appVersion", "1.0"),
            "cid": c["cid"], "sec": c["sec"], "deviceId": c.get("deviceId", "jarvis-farm"),
        }
        res = self._request("POST", "/auth/accesstokenrequest", body=body, auth=False)
        if res.get("p-ticket") or res.get("pTicket"):
            raise TradovateError("auth returned a penalty ticket (too many attempts / captcha). "
                                 "Wait and retry; do not loop the auth endpoint.")
        tok = res.get("accessToken")
        if not tok:
            raise TradovateError("auth failed: " + json.dumps(res)[:200])
        self._tok = tok
        self._md = res.get("mdAccessToken")
        # expirationTime is ISO; fall back to 80 min from now
        self._exp = time.time() + 80 * 60
        self._save_token()
        return self._tok

    def ping(self):
        """Authenticate and return a non-secret summary (for `auth` smoke test)."""
        self._access_token()
        c = load_creds()
        return {"env": self.env, "base": self.base, "name": _mask(c["name"]),
                "token": _mask(self._tok), "md_token": bool(self._md)}

    # ---- reads ----
    def accounts(self):
        return self._request("GET", "/account/list")

    def cash_balance(self, account_id):
        return self._request("POST", "/cashBalance/getcashbalancesnapshot",
                             body={"accountId": int(account_id)})

    def positions(self):
        return self._request("GET", "/position/list")

    def contract_find(self, symbol):
        from urllib.parse import quote
        return self._request("GET", "/contract/find?name=" + quote(symbol))

    # ---- writes (guarded) ----
    def place_order(self, account_id, symbol, action, qty, order_type="Market", confirm_live=False):
        """action: 'Buy'|'Sell'. Refuses on halt, and on live without confirm_live."""
        if is_halted():
            raise TradovateError("kill switch present (runtime/TRADING_HALTED) — refusing to order.")
        if self.env == "live" and not confirm_live:
            raise TradovateError("live order refused: pass confirm_live=True (and mean it).")
        body = {"accountId": int(account_id), "symbol": symbol, "action": action,
                "orderQty": int(qty), "orderType": order_type, "isAutomated": True}
        return self._request("POST", "/order/placeorder", body=body)

    def liquidate(self, account_id, symbol, confirm_live=False):
        if is_halted():
            raise TradovateError("kill switch present — refusing to liquidate via order path.")
        if self.env == "live" and not confirm_live:
            raise TradovateError("live liquidate refused: pass confirm_live=True.")
        return self._request("POST", "/order/liquidateposition",
                             body={"accountId": int(account_id), "symbol": symbol, "admin": False})


if __name__ == "__main__":
    # No secrets required for this: just shows the resolved, safe-by-default config.
    cl = TradovateClient()
    print("env:", cl.env, "| base:", cl.base, "| halted:", is_halted())
    print("creds source:", "file" if os.environ.get("TRADOVATE_CREDS_FILE") else "env vars")
