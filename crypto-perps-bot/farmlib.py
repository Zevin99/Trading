"""Shared helpers for the crypto-perps bots (reconstructed skeletons).

Deliberately dependency-free (stdlib only) and OFFLINE-SAFE:
  * `daily_closes()` tries a public price API through urllib with a short timeout and
    falls back to a deterministic synthetic random walk when the network is unavailable,
    so paper/backtest runs always work. The source used is tagged in the output.
  * Live trading is gated behind explicit flags (`--live --i-understand`); the live
    client is a stub that refuses to send real orders until a real venue client + key
    are wired in. Nothing here can place a real order on its own.

These are APPROXIMATE reconstructions of the originals from the session notes, not the
proven production bots. Treat the strategy logic as a skeleton.
"""
import json
import math
import os
import random
import time
import urllib.request

STATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state")
RUNTIME_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runtime")
HALT_FILE = os.path.join(RUNTIME_DIR, "TRADING_HALTED")


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def ensure_dirs():
    os.makedirs(STATE_DIR, exist_ok=True)
    os.makedirs(RUNTIME_DIR, exist_ok=True)


def halted():
    return os.path.exists(HALT_FILE)


def write_state(name, obj):
    ensure_dirs()
    path = os.path.join(STATE_DIR, name)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2)
    os.replace(tmp, path)
    return path


def append_history(name, point, cap=2000):
    """Append one JSON point to state/<name> (a .jsonl time series), capped to `cap` lines.
    Used for equity curves. Best-effort: never raises into the caller's trading loop."""
    try:
        ensure_dirs()
        path = os.path.join(STATE_DIR, name)
        lines = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                lines = fh.read().splitlines()
        lines.append(json.dumps(point))
        if len(lines) > cap:
            lines = lines[-cap:]
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        os.replace(tmp, path)
    except Exception:
        pass


def read_state(name, default=None):
    path = os.path.join(STATE_DIR, name)
    if not os.path.exists(path):
        return default
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def read_state_or_sample(name, default=None):
    """Read state/<name>.json, falling back to the committed state/<name>.sample.json
    seed (the real carried-over values) when the live file is absent."""
    live = read_state(name, None)
    if live is not None:
        return live
    return read_state(name.replace(".json", ".sample.json"), default)


# ---------------------------------------------------------------- prices
_COINBASE = "https://api.exchange.coinbase.com/products/{pid}/candles?granularity=86400"


def _try_coinbase_daily(symbol, timeout=2.0):
    pid = {"BTC": "BTC-USD", "ETH": "ETH-USD", "SOL": "SOL-USD",
           "DOGE": "DOGE-USD", "LTC": "LTC-USD", "BCH": "BCH-USD",
           "LINK": "LINK-USD", "ADA": "ADA-USD"}.get(symbol.upper(), f"{symbol.upper()}-USD")
    try:
        req = urllib.request.Request(_COINBASE.format(pid=pid),
                                     headers={"User-Agent": "farmlib/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            rows = json.loads(resp.read().decode("utf-8"))
        # candles: [time, low, high, open, close, volume], newest first
        closes = [r[4] for r in sorted(rows, key=lambda r: r[0])]
        return closes or None
    except Exception:
        return None


def _synth_daily(symbol, n=400, start=None):
    seed = abs(hash(symbol.upper())) % (2 ** 32)
    rng = random.Random(seed)
    px = start or {"BTC": 95000, "ETH": 3300, "SOL": 180, "DOGE": 0.33,
                   "LTC": 95, "BCH": 480, "LINK": 22, "ADA": 0.9}.get(symbol.upper(), 100.0)
    out = []
    drift = rng.uniform(-0.0004, 0.0008)
    for _ in range(n):
        shock = rng.gauss(drift, 0.03)
        px = max(0.0001, px * math.exp(shock))
        out.append(round(px, 6))
    return out


def daily_closes(symbol, n=400, allow_network=True):
    """Return (closes, source). source is 'coinbase' or 'synthetic'."""
    if allow_network:
        live = _try_coinbase_daily(symbol)
        if live and len(live) >= 30:
            return live[-n:], "coinbase"
    return _synth_daily(symbol, n), "synthetic"


_COINBASE_TICKER = "https://api.exchange.coinbase.com/products/{pid}/ticker"
_PID_MAP = {"BTC": "BTC-USD", "ETH": "ETH-USD", "SOL": "SOL-USD", "DOGE": "DOGE-USD",
            "LTC": "LTC-USD", "BCH": "BCH-USD", "LINK": "LINK-USD", "ADA": "ADA-USD"}
_START_PX = {"BTC": 95000, "ETH": 3300, "SOL": 180, "DOGE": 0.33,
             "LTC": 95, "BCH": 480, "LINK": 22, "ADA": 0.9}


def spot_price(symbol, last=None, allow_network=True, timeout=2.0):
    """Return (price, source). The live ticker if reachable, otherwise a small synthetic
    random walk from `last` (or a seed price) so paper sims keep moving while offline.
    source is 'coinbase' or 'synthetic' — always tagged, never silently faked."""
    sym = symbol.upper()
    if allow_network:
        try:
            pid = _PID_MAP.get(sym, f"{sym}-USD")
            req = urllib.request.Request(_COINBASE_TICKER.format(pid=pid),
                                         headers={"User-Agent": "farmlib/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                d = json.loads(resp.read().decode("utf-8"))
            p = float(d.get("price"))
            if p > 0:
                return round(p, 6), "coinbase"
        except Exception:
            pass
    base = float(last) if last else float(_START_PX.get(sym, 100.0))
    px = max(1e-6, base * math.exp(random.gauss(0.0, 0.01)))
    return round(px, 6), "synthetic"


# ---------------------------------------------------------------- signals
def ema(series, span):
    if not series:
        return []
    k = 2.0 / (span + 1)
    out = [series[0]]
    for x in series[1:]:
        out.append(out[-1] + k * (x - out[-1]))
    return out


def sma(series, win):
    if len(series) < win:
        return None
    return sum(series[-win:]) / win


def trend_vote(closes, win=50):
    """+1 if last close is above its `win`-day average, else -1 (0 if not enough data)."""
    m = sma(closes, win)
    if m is None:
        return 0
    return 1 if closes[-1] > m else -1


def ema_cross(closes, fast=12, slow=26):
    if len(closes) < slow + 1:
        return 0
    f, s = ema(closes, fast), ema(closes, slow)
    return 1 if f[-1] > s[-1] else -1


def realized_vol(closes, win=30):
    if len(closes) < win + 1:
        return None
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(-win, 0)]
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    return math.sqrt(var) * math.sqrt(365)


# ---------------------------------------------------------------- live gate
def live_requested(argv):
    return "--live" in argv


def live_confirmed(argv):
    return "--live" in argv and "--i-understand" in argv


def arg_val(argv, flag, default=None, cast=str):
    if flag in argv:
        i = argv.index(flag)
        if i + 1 < len(argv):
            try:
                return cast(argv[i + 1])
            except ValueError:
                return default
    return default


class LiveClientStub:
    """Placeholder for a real venue client. Refuses to trade until wired up."""
    def __init__(self, venue):
        self.venue = venue

    def submit(self, *a, **k):
        raise RuntimeError(
            f"{self.venue}: live client not wired in this repo. Supply a real client + key "
            "(e.g. FP_API_KEY for MFP) and implement submit(); nothing was sent.")


class PaperBook:
    """Minimal paper ledger with a hard max-loss floor and a soft stop."""
    def __init__(self, equity=500.0, max_loss_usd=None, stop_frac=0.7):
        self.start = float(equity)
        self.equity = float(equity)
        self.position = 0.0        # signed notional USD
        self.realized = 0.0
        self.max_loss_usd = max_loss_usd
        self.stop_frac = stop_frac
        self.fills = 0

    @property
    def floor(self):
        return None if self.max_loss_usd is None else self.start - self.max_loss_usd

    @property
    def soft_stop(self):
        return None if self.max_loss_usd is None else self.start - self.stop_frac * self.max_loss_usd

    def apply(self, target_notional, price):
        """Move toward a target signed notional; book a tiny commission."""
        delta = target_notional - self.position
        if abs(delta) < 1e-9:
            return
        comm = abs(delta) * 0.0003
        self.realized -= comm
        self.position = target_notional
        self.fills += 1

    def mark(self, pnl_usd):
        self.realized += pnl_usd
        self.equity = self.start + self.realized

    def breached(self):
        return self.floor is not None and self.equity <= self.floor

    def to_dict(self):
        return {"start": self.start, "equity": round(self.equity, 4),
                "position_usd": round(self.position, 2), "realized": round(self.realized, 4),
                "fills": self.fills, "floor": self.floor, "soft_stop": self.soft_stop,
                "breached": self.breached(), "updated": now_iso()}
