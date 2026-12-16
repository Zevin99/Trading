"""Controls that tell you whether to believe the engine.

null_data        keeps every real bar's size, gaps and volatility but flips each session's direction at random, so
                 there is NO directional edge anywhere. A trustworthy engine must find nothing here.
planted_data     synthetic sessions where a known edge is buried: after a gap forms, price drifts through it. A
                 working engine must find it. If it cannot, a negative on real data means little.
"""
import numpy as np


def mirror_data(data, seed=0):
    """Flip each session upside-down at random. This removes DIRECTIONAL edges (long-only, trend, drift) but a strategy
    that trades both sides gets bit-identical P&L, so it is NOT a null for those. Kept only as a directional check."""
    rng = np.random.default_rng(seed)
    d = {k: v.copy() if hasattr(v, "copy") else v for k, v in data.items()}
    flip = rng.random(len(d["days"])) < 0.5
    for i in np.flatnonzero(flip):
        o0 = d["O"][i, 0]
        for k in ("O", "H", "L", "C"):
            d[k][i] = 2 * o0 - d[k][i]
        d["H"][i], d["L"][i] = d["L"][i].copy(), d["H"][i].copy()
    d["trend"] = np.where(flip, -d["trend"], d["trend"])
    d["FL"] = np.where(flip[:, None], -d["FL"], d["FL"])
    return d


def null_data(data, seed=0):
    """A true null for gap strategies: every bar keeps its own size, range and overnight-free volatility, but the ORDER
    of bars is shuffled inside each session and the order of sessions is shuffled, so a gap cannot predict what follows
    and yesterday cannot predict today. Real order flow is dropped (it would no longer line up with the bars)."""
    from .data import finish
    rng = np.random.default_rng(seed)
    O, H, L, C = (data[k] for k in ("O", "H", "L", "C"))
    D, S = O.shape
    nO, nH, nL, nC = (np.full((D, S), np.nan) for _ in range(4))
    order = rng.permutation(D)
    for new_i, src in enumerate(order):
        ok = np.isfinite(C[src])
        idx = np.flatnonzero(ok)
        ret = (C[src, idx] - O[src, idx])
        up = H[src, idx] - np.maximum(O[src, idx], C[src, idx])
        dn = np.minimum(O[src, idx], C[src, idx]) - L[src, idx]
        jump = np.zeros(len(idx))
        jump[1:] = O[src, idx][1:] - C[src, idx][:-1]
        perm = rng.permutation(len(idx))
        px = O[src, idx[0]]
        for slot, q in zip(idx, perm):
            o = px + jump[q] if slot != idx[0] else px
            c = o + ret[q]
            nO[new_i, slot], nC[new_i, slot] = o, c
            nH[new_i, slot] = max(o, c) + up[q]
            nL[new_i, slot] = min(o, c) - dn[q]
            px = c
    return finish(nO, nH, nL, nC, np.full((D, S), np.nan), data["days"])


def planted_data(n_days=2200, slots=78, sigma=5.0, edge=1.6, seed=0, min_gap=6.0, n_sub=24):
    """Sessions built from a FINE random walk (n_sub steps per bar), so each bar's high/low/close come from one real
    path and a limit-order touch carries no free reversion. With edge=0 this is a true martingale: any strategy must
    earn ~0 on it. With edge>0, after a gap of >= min_gap forms, the next 10 bars drift with it (edge points per bar)."""
    rng = np.random.default_rng(seed)
    O = np.full((n_days, slots), np.nan); H = O.copy(); L = O.copy(); C = O.copy()
    price = 15000.0
    step = sigma / np.sqrt(n_sub)
    for d in range(n_days):
        px = price + rng.normal(0, 40)
        drift_left, drift_dir = 0, 0
        hist = []
        for s in range(slots):
            mu = drift_dir * edge if drift_left > 0 else 0.0
            drift_left = max(0, drift_left - 1)
            path = px + np.cumsum(rng.normal(mu / n_sub, step, n_sub))
            o, c = px, path[-1]
            h, l = max(o, path.max()), min(o, path.min())
            O[d, s], H[d, s], L[d, s], C[d, s] = o, h, l, c
            hist.append((h, l))
            if len(hist) >= 3 and drift_left == 0:
                if hist[-1][1] - hist[-3][0] >= min_gap:
                    drift_left, drift_dir = 10, 1
                elif hist[-3][1] - hist[-1][0] >= min_gap:
                    drift_left, drift_dir = 10, -1
            px = c
        price = px
    from .data import finish
    base = np.datetime64("2017-12-01")
    days = np.array([str(base + np.timedelta64(int(i * 1.45), "D")) for i in range(n_days)])
    return finish(O, H, L, C, np.full(O.shape, np.nan), days)
