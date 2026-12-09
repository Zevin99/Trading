"""Kalshi v2 API client (reconstructed from the verified Nov-2026 corrections).

Baked-in facts:
  * Base path is /trade-api/v2 ; demo host demo-api.kalshi.co, prod api.elections.kalshi.com.
  * Orders go to POST /portfolio/events/orders with side bid|ask (YES leg only) and
    DOLLAR-STRING prices like "0.5600". Buy NO = ask at 1 - price. Legacy /portfolio/orders
    is 410 Gone.
  * Auth signs  timestamp(ms) + METHOD + path  with RSA-PSS/SHA-256 (or Ed25519); headers
    KALSHI-ACCESS-KEY / -TIMESTAMP / -SIGNATURE.
  * Numeric fields arrive as *_dollars / *_fp strings now (we also parse legacy int cents).

Public GETs (markets/events) need no auth and work with stdlib. Signing an authenticated
request needs the `cryptography` package; without it, authenticated calls raise a clear
error so paper mode stays fully usable (credential-gated, no-op until keys exist).
"""
import base64
import json
import os
import time
import urllib.parse
import urllib.request

HOSTS = {"demo": "https://demo-api.kalshi.co", "prod": "https://api.elections.kalshi.com"}
BASE = "/trade-api/v2"


class KalshiError(Exception):
    pass


class KalshiClient:
    def __init__(self, cfg, timeout=8):
        k = cfg.get("kalshi", {})
        self.host = HOSTS.get(k.get("env", "demo"), HOSTS["demo"])
        self.access_key = os.environ.get(k.get("access_key_env", "KALSHI_ACCESS_KEY"), "")
        self.key_path = os.environ.get(k.get("private_key_path_env", "KALSHI_PRIVATE_KEY_PATH"), "")
        self.timeout = timeout

    # ---- auth ----
    def _load_private_key(self):
        try:
            from cryptography.hazmat.primitives.serialization import load_pem_private_key
        except ImportError:
            raise KalshiError("authenticated call needs `pip install cryptography` (paper mode doesn't)")
        if not self.key_path or not os.path.exists(self.key_path):
            raise KalshiError("KALSHI_PRIVATE_KEY_PATH not set / file missing")
        with open(self.key_path, "rb") as fh:
            return load_pem_private_key(fh.read(), password=None)

    def _sign(self, method, path):
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding, ed25519, rsa
        ts = str(int(time.time() * 1000))
        msg = (ts + method.upper() + path).encode()
        key = self._load_private_key()
        if isinstance(key, ed25519.Ed25519PrivateKey):
            sig = key.sign(msg)
        elif isinstance(key, rsa.RSAPrivateKey):
            sig = key.sign(msg, padding.PSS(mgf=padding.MGF1(hashes.SHA256()),
                                            salt_length=padding.PSS.DIGEST_LENGTH), hashes.SHA256())
        else:
            raise KalshiError("unsupported private key type (need RSA or Ed25519)")
        return ts, base64.b64encode(sig).decode()

    # ---- transport ----
    def _request(self, method, path, params=None, body=None, auth=False):
        url = self.host + BASE + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        headers = {"content-type": "application/json", "accept": "application/json"}
        if auth:
            if not self.access_key:
                raise KalshiError("KALSHI_ACCESS_KEY not set")
            ts, sig = self._sign(method, BASE + path)
            headers.update({"KALSHI-ACCESS-KEY": self.access_key,
                            "KALSHI-ACCESS-TIMESTAMP": ts, "KALSHI-ACCESS-SIGNATURE": sig})
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise KalshiError(f"HTTP {exc.code} {method} {path}: {exc.read().decode('utf-8', 'ignore')[:200]}")
        except Exception as exc:
            raise KalshiError(f"{method} {path} failed: {exc}")

    # ---- public ----
    def ping(self):
        return self._request("GET", "/exchange/status")

    def markets(self, series_ticker=None, status="open", limit=100):
        params = {"status": status, "limit": limit}
        if series_ticker:
            params["series_ticker"] = series_ticker
        return self._request("GET", "/markets", params=params)

    def market(self, ticker):
        return self._request("GET", f"/markets/{ticker}")

    # ---- authenticated ----
    def place_order(self, ticker, side, price_dollars, count, action="buy"):
        """side: 'bid' or 'ask' (YES leg). price as a dollar string like '0.5600'."""
        body = {"ticker": ticker, "action": action, "side": side,
                "type": "limit", "count": int(count),
                "yes_price_dollars": f"{float(price_dollars):.4f}"}
        return self._request("POST", "/portfolio/events/orders", body=body, auth=True)

    @staticmethod
    def dollars(field):
        """Parse a Kalshi numeric field (dollar-string, *_fp, or legacy int cents)."""
        if field is None:
            return None
        if isinstance(field, str):
            try:
                return float(field)
            except ValueError:
                return None
        # legacy integer cents
        return field / 100.0
