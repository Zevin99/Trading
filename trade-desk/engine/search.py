"""Evolutionary search with a protocol that cannot be gamed by the search itself.

  TRAIN (first 60% of sessions)   the ONLY data the search ever sees. Fitness = train t-statistic.
  VALIDATE (next 20%)             tests the K finalists once. Must beat a Bonferroni-corrected bar over K.
  HOLDOUT (last 20%)              tests the validated survivors once. Bonferroni over M survivors.
  PROP (Builder 25K)              survivors must also pass the funded-account simulation on every period.

The ledger remembers every strategy ever evaluated, so the engine improves across runs (it seeds from the best
of what it has seen and never re-spends effort on a repeat) - and the count of total trials is printed with the
significance bar it implies, so more searching raises the bar rather than hiding it.
"""
import json, os, random, time, threading
import numpy as np
from . import sim, prop, stats, nulltests
from .data import split_bounds, detrend

GRID = dict(
    min_gap=[2, 3, 4, 6, 8, 12, 16, 24],
    min_risk=[3.3, 5, 8, 12, 16],
    rr=[1.0, 1.5, 2.0, 3.0],
    pad=[0.0, 0.5, 1.0, 2.0, 4.0],
    ef=[0.0, 0.5],
    maxwait=[3, 6, 12, 24],
    s0=[1, 3, 6, 12],
    s1=[12, 24, 40, 77],
    dirm=[0, 1, 2],
    trm=[0, 1, 2],
    maxtd=[1, 2, 3, 99],
    flm=[0, 1],
    tstop=[0, 6, 12, 24],
    setup=[0, 3, 4],                  # 0 = FVG retest, 3 = order block retest, 4 = supertrend flip   (1 ORB, 2 sweep exist but are off)
    tf=[5, 5, 1],                     # timeframe in minutes the strategy trades on
    stp=[7, 10, 14],                  # supertrend ATR period (in 5-minute-bar units)
    stm=[1.5, 2.0, 3.0],              # supertrend band multiple
    obx=[1.0, 1.5, 2.0],
    zt=[1, 2, 3],                     # Zone Killer: touches a zone may take before it is dead              # order block: displacement candle must be this many times the recent average bar
    orn=[3, 6, 12],                   # opening-range length in bars (setup 1)
    look=[6, 12, 24],                 # sweep lookback in bars (setup 2)
    volm=[0, 0, 1, 2],                # 0 any day, 1 only after a wide-range day, 2 only after a narrow one
    gapx=[0.0, 0.0, 0.5, 1.0],        # FVG must be this many times the recent average bar range
    be=[0.0, 0.0, 1.0],               # move stop to entry after this many R in favour
    trail=[0.0, 0.0, 1.0, 2.0],       # trail the stop this many R behind the best price, after that many R
)
GENES = list(GRID)
MIN_TRAIN_TRADES = 300
MIN_VAL_TRADES = 100
SEEDLESS_RISK_DOLLARS = 250.0


GENE_DEFAULTS = dict(zt=1)


def key(g):
    return "|".join(str(g.get(k, GENE_DEFAULTS.get(k))) for k in GENES)


def to_params(g, max_risk):
    mu = 5 if g.get("tf", 5) == 1 else 1                    # bar-count genes are in 5-minute units; 1-minute data has 5x the bars
    return [g["min_gap"], g["min_risk"], g["rr"], g["pad"], g["ef"], g["maxwait"] * mu, g["s0"] * mu, min(g["s1"] * mu + (mu - 1), 389 if mu == 5 else 77),
            g["dirm"], g["trm"], g["maxtd"], g["flm"], g["tstop"] * mu, max_risk, sim.THROUGH, sim.FEE, sim.SLIP,
            g["setup"], g["orn"] * mu, g["look"] * mu, g["volm"], g["gapx"], g["be"], g["trail"],
            g.get("stp", 10) * mu, g.get("stm", 3.0), g.get("obx", 1.5), g.get("zt", 1)]


def describe(g):
    d = {0: "both sides", 1: "long only", 2: "short only"}[g["dirm"]]
    tr = {0: "", 1: ", with the daily trend", 2: ", against the daily trend"}[g["trm"]]
    f = ", needs real order-flow agreement" if g["flm"] else ""
    win = "bars %d-%d" % (g["s0"], g["s1"])
    ts = ", time stop %d bars" % g["tstop"] if g["tstop"] else ""
    ex = "%gR target" % g["rr"] + (", break-even at %gR" % g["be"] if g["be"] else "") + (", trailing %gR" % g["trail"] if g["trail"] else "")
    vol = {0: "", 1: ", after wide-range days", 2: ", after narrow-range days"}[g["volm"]]
    tf = "%dm " % g.get("tf", 5)
    if g["setup"] == 5:
        what = "FVG Zone Killer: %gpt+ 5m gaps%s, enter on the 1m rejection (%s), stop %gpt past the zone, zone dies after %d touch%s or %d bars" % (
            g["min_gap"], (", gap >= %gx avg bar" % g["gapx"]) if g["gapx"] else "", "close back outside the zone" if not g["ef"] else "close past the midpoint",
            g["pad"], g.get("zt", 1), "" if g.get("zt", 1) == 1 else "es", g["maxwait"] * (5 if g.get("tf", 5) == 1 else 1))
    elif g["setup"] == 3:
        what = "%sOrder block (displacement >= %gx avg bar), enter at %s, stop %gpt past the block, wait %d bars" % (tf, g["obx"], "block midpoint" if g["ef"] else "block edge", g["pad"], g["maxwait"])
    elif g["setup"] == 4:
        what = "%sSupertrend flip (ATR %d x %g), stop rides the band" % (tf, g["stp"], g["stm"])
    elif g["setup"] == 0:
        e = "gap midpoint" if g["ef"] else "gap edge"
        gx = ", gap >= %gx avg bar" % g["gapx"] if g["gapx"] else ""
        what = tf + "FVG >= %gpt%s, enter at %s, stop %gpt past far edge, wait %d bars" % (g["min_gap"], gx, e, g["pad"], g["maxwait"])
    elif g["setup"] == 1:
        what = "Opening-range breakout (%d bars), stop %gpt past the other side" % (g["orn"], g["pad"])
    else:
        what = "Liquidity sweep reversal (%d-bar lookback), stop %gpt past the sweep" % (g["look"], g["pad"])
    return "%s, %s, risk >= %gpt, %s%s%s, %s, max %s/day%s%s" % (what, ex, g["min_risk"], d, tr, f, win, g["maxtd"], ts, vol)


class Ledger:
    def __init__(self, path):
        self.path, self.rows, self.seen = path, [], {}
        if path and os.path.exists(path):
            for ln in open(path):
                try:
                    r = json.loads(ln)
                    for k_, v_ in GENE_DEFAULTS.items(): r["g"].setdefault(k_, v_)
                    if not all(k in r["g"] for k in GENES): continue      # written by an older engine version
                    self.rows.append(r); self.seen[r["k"]] = r
                except Exception:
                    pass

    @property
    def trials(self):
        return len(self.rows)

    def add(self, g, m):
        r = dict(k=key(g), g=g, **m)
        self.rows.append(r); self.seen[r["k"]] = r
        if self.path:
            with open(self.path, "a") as f:
                f.write(json.dumps(r) + "\n")

    def best(self, n):
        ok = [r for r in self.rows if r.get("n_tr", 0) >= MIN_TRAIN_TRADES]
        return [r["g"] for r in sorted(ok, key=lambda r: -r["t_tr"])[:n]]


class Engine:
    def __init__(self, data, ledger_path=None, seed=0, risk_dollars=SEEDLESS_RISK_DOLLARS, rules=prop.RULES,
                 has_flow=None, log=print, drift_neutral=True, data1=None, setups=None):
        self.raw = data
        self.d = detrend(data) if drift_neutral else data
        self.raw1 = data1
        self.sets = {5: self.d}
        if data1 is not None: self.sets[1] = detrend(data1) if drift_neutral else data1
        self.grid = {k: list(v) for k, v in GRID.items()}
        if setups: self.grid["setup"] = list(setups)
        if data1 is None: self.grid["tf"] = [5]
        self.rules, self.log = rules, log
        self.drift_neutral = drift_neutral
        self.rng = random.Random(seed)
        self.a, self.b = split_bounds(len(data["days"]))
        self.max_risk = prop.max_risk_points(rules, risk_dollars)
        self.risk_dollars = risk_dollars
        self.led = Ledger(ledger_path)
        self.has_flow = bool(np.isfinite(data["FL"]).any()) if has_flow is None else has_flow
        self.stop = threading.Event()
        self.state = dict(phase="idle", gen=0, best_t=None, evals=0)
        self._nulls = {}

    # ------------------------------------------------------------ mechanical-bias control
    def D(self, g):
        return self.sets.get(g.get("tf", 5), self.d)

    def nulls(self, tf=5, n_shuffle=2, n_walk=2):
        """Structureless datasets with the real data's volatility. Whatever a rule set earns on THESE is mechanics
        (fill model, bar resolution, exit stacking), not edge, and is subtracted before significance is judged."""
        if tf not in self._nulls:
            raw = self.raw if tf == 5 else self.raw1
            self.log("building %dm control datasets (%d shuffled-real, %d fine-path random walks)..." % (tf, n_shuffle, n_walk))
            sig = float(np.nanstd(raw["C"] - raw["O"]))
            out = [detrend(nulltests.null_data(raw, seed=900 + i)) for i in range(n_shuffle)]
            slots = raw["O"].shape[1]
            out += [nulltests.planted_data(n_days=900 if tf == 5 else 400, slots=slots, sigma=sig, edge=0.0,
                                           n_sub=40 if tf == 5 else 16, seed=700 + i) for i in range(n_walk)]
            self._nulls[tf] = out
        return self._nulls[tf]

    def bias(self, g):
        """Mean P&L per trade the same rules earn on structureless data (never negative: a negative bias must not
        flatter a strategy)."""
        means = []
        for nd in self.nulls(g.get("tf", 5)):
            pnl = sim.run(nd, to_params(g, self.max_risk))[0]
            if len(pnl) >= 30:
                means.append(float(pnl.mean()))
        return max(0.0, float(np.mean(means))) if means else 0.0

    # ------------------------------------------------------------ evaluation
    def _era(self, day):
        return day < self.a, (day >= self.a) & (day < self.b), day >= self.b

    def metrics(self, g):
        pnl, day, risk, mae = sim.run(self.D(g), to_params(g, self.max_risk))
        tr, va, ho = self._era(day)
        b = self.bias(g)
        out = {"bias": b}
        for nm, m in (("tr", tr), ("va", va), ("ho", ho)):
            x = pnl[m]
            n = int(len(x))
            out["n_" + nm] = n
            out["m_raw_" + nm] = float(x.mean()) if n else 0.0
            out["m_" + nm] = out["m_raw_" + nm] - b                 # edge AFTER removing what structureless data pays
            sd = float(x.std(ddof=1)) if n > 2 else 0.0
            out["t_" + nm] = float(out["m_" + nm] / (sd / np.sqrt(n))) if sd > 0 else 0.0
        return out, (pnl, day, risk, mae)

    def fitness(self, g):
        k = key(g)
        if k in self.led.seen:
            r = self.led.seen[k]
        else:
            m, _ = self.metrics(g)
            self.led.add(g, m); r = m
            self.state["evals"] += 1
        if g["flm"] and not self.has_flow:
            return -9.0
        if r["n_tr"] < MIN_TRAIN_TRADES or r["m_tr"] <= 0:
            return -5.0 + min(r["n_tr"], MIN_TRAIN_TRADES) / MIN_TRAIN_TRADES
        return r["t_tr"]

    # ------------------------------------------------------------ evolution
    def random_genome(self):
        return {k: self.rng.choice(v) for k, v in self.grid.items()}

    def mutate(self, g, rate):
        c = dict(g)
        for k, v in self.grid.items():
            if self.rng.random() < rate:
                c[k] = self.rng.choice(v)
        if c["s1"] < c["s0"] + 2:
            c["s1"] = max(GRID["s1"])
        return c

    def cross(self, a, b):
        return {k: (a[k] if self.rng.random() < 0.5 else b[k]) for k in GENES}

    def search(self, generations=30, pop=80, elite=8):
        self.state["phase"] = "searching"
        seeds = self.led.best(pop // 2)
        P = seeds + [self.random_genome() for _ in range(pop - len(seeds))]
        if seeds:
            self.log("seeded %d strategies from the ledger (%d trials remembered)" % (len(seeds), self.led.trials))
        rate = 0.25
        for gen in range(generations):
            if self.stop.is_set():
                break
            F = [(self.fitness(g), g) for g in P]
            F.sort(key=lambda x: -x[0])
            best = F[0][0]
            self.state.update(gen=gen + 1, best_t=round(best, 3))
            self.log("gen %2d/%d  best train t=%+.2f   trials so far %d   (bar for chance alone: t~%.1f)" %
                     (gen + 1, generations, best, self.led.trials, stats.expected_max_t(self.led.trials)))
            nxt = [g for _, g in F[:elite]]
            while len(nxt) < pop:
                def pick():
                    return max(self.rng.sample(F, 4), key=lambda x: x[0])[1]
                c = self.mutate(self.cross(pick(), pick()), rate)
                nxt.append(c)
            P = nxt
            rate = max(0.08, rate * 0.97)
        return self

    def flow_overlay(self, g):
        """Does REAL order flow separate good trades from bad ones? Uses the delta of the gap's confirmation bar (closed
        before any entry), on the sessions where the tape exists. Reports agree-vs-disagree, plus size-matched random
        subsets so the contrast can be judged against chance."""
        if g.get("tf", 5) != 5: return None
        pnl, day, risk, mae, side, conf = sim.run(self.d, to_params(g, self.max_risk), full=True)
        f = self.d["FL"][day, conf]
        ok = np.isfinite(f) & (f != 0)
        if ok.sum() < 60:
            return None
        agree = (np.sign(f) == side) & ok
        dis = (np.sign(f) != side) & ok
        x_a, x_d = pnl[agree], pnl[dis]
        diff = float(x_a.mean() - x_d.mean())
        se = float(np.sqrt(x_a.var(ddof=1) / len(x_a) + x_d.var(ddof=1) / len(x_d)))
        rng = np.random.default_rng(0)
        ctrl = []
        for _ in range(200):
            m = rng.random(ok.sum()) < agree.sum() / ok.sum()
            sub = pnl[ok]
            ctrl.append(sub[m].mean() - sub[~m].mean())
        return dict(n=int(ok.sum()), n_agree=int(agree.sum()), n_disagree=int(dis.sum()),
                    mean_agree=float(x_a.mean()), mean_disagree=float(x_d.mean()), contrast=diff,
                    contrast_t=diff / se if se > 0 else 0.0,
                    chance_sd=float(np.std(ctrl)), beats_chance_pct=float(100 * np.mean(np.array(ctrl) < diff)))

    def walk_forward(self, top=150, lookback=500, step=63, min_t=1.0):
        """Honest rolling test. Starting where the search's training data ends, every `step` sessions pick, from the
        best strategies the engine found, the one with the best t-stat over the PRECEDING `lookback` sessions only,
        trade it for the next `step` sessions, and stitch those out-of-sample slices together. Sits out when nothing
        looks good (best t < min_t)."""
        seen, cands = set(), []
        for r in sorted(self.led.rows, key=lambda r: -r.get("t_tr", -9)):
            bk = (r.get("n_tr"), round(r.get("m_raw_tr", r.get("m_tr", 0)), 6), r.get("n_va"))   # same trades = same strategy
            if r["n_tr"] >= MIN_TRAIN_TRADES and r["k"] not in seen and bk not in seen and not (r["g"]["flm"] and not self.has_flow):
                seen.add(bk)
                seen.add(r["k"]); cands.append(r["g"])
            if len(cands) >= top: break
        if len(cands) < 5: return None
        runs = []
        for g in cands:
            pnl, day, risk, mae = sim.run(self.D(g), to_params(g, self.max_risk))
            b = self.bias(g)
            runs.append((g, pnl - b, day, mae))
        D = len(self.d["days"]); out_p, out_d, out_m, wins = [], [], [], []
        for t0 in range(self.a, D, step):
            lo, hi = max(0, t0 - lookback), min(D, t0 + step)
            best, bt = None, min_t
            for g, pnl, day, mae in runs:
                m = (day >= lo) & (day < t0)
                if m.sum() < 60: continue
                x = pnl[m]; sd = x.std(ddof=1)
                tt = x.mean() / (sd / np.sqrt(len(x))) if sd > 0 else 0
                if tt > bt: best, bt = (g, pnl, day, mae), tt
            if best is None:
                wins.append(dict(start=str(self.d["days"][t0])[:10], desc="sat out (nothing looked good)", train_t=None, n=0, usd=0.0)); continue
            g, pnl, day, mae = best
            m = (day >= t0) & (day < hi)
            out_p.append(pnl[m]); out_d.append(day[m]); out_m.append(mae[m])
            wins.append(dict(start=str(self.d["days"][t0])[:10], desc=describe(g), train_t=float(bt), n=int(m.sum()),
                             usd=float(pnl[m].sum() * self.rules["usd_per_pt"])))
        if not out_p: return dict(windows=wins, n=0, mean_pt=0.0, t=0.0, eq=[], dates=[], prop=None)
        P, Dd, M = np.concatenate(out_p), np.concatenate(out_d), np.concatenate(out_m)
        sd = P.std(ddof=1) if len(P) > 2 else 0
        st = max(1, len(P) // 300)
        eq = np.cumsum(P) * self.rules["usd_per_pt"]
        return dict(windows=wins, n=int(len(P)), mean_pt=float(P.mean()), t=float(P.mean() / (sd / np.sqrt(len(P)))) if sd > 0 else 0.0,
                    eq=eq[::st].tolist(), dates=[str(self.d["days"][i])[:10] for i in Dd[::st]],
                    prop=prop.summarize(prop.simulate_account(P, Dd, M, D, self.rules, start_stride=5), self.rules))

    # ------------------------------------------------------------ the gauntlet
    def gauntlet(self, k=10, alpha=0.05, alpha_val=0.10):
        self.state["phase"] = "validating"
        seen, fin = set(), []
        for r in sorted(self.led.rows, key=lambda r: -r.get("t_tr", -9)):
            bk = (r.get("n_tr"), round(r.get("m_raw_tr", r.get("m_tr", 0)), 6), r.get("n_va"))   # same trades = same strategy
            if r["n_tr"] >= MIN_TRAIN_TRADES and r["m_tr"] > 0 and r["k"] not in seen and bk not in seen \
                    and not (r["g"]["flm"] and not self.has_flow):
                seen.add(bk)
                seen.add(r["k"]); fin.append(r["g"])
            if len(fin) >= k:
                break
        rep = dict(trials=self.led.trials, chance_bar=stats.expected_max_t(self.led.trials), finalists=[],
                   survivors=[], k=len(fin), verdict="NO EDGE SURVIVED")
        zv = stats.z_one_sided(alpha_val, len(fin))
        rep["val_bar"] = zv
        passed_val = []
        for g in fin:
            m, trade = self.metrics(g)
            ok = m["n_va"] >= MIN_VAL_TRADES and m["m_va"] > 0 and m["t_va"] >= zv
            shown = dict(m) if ok else {kk: vv for kk, vv in m.items() if not kk.endswith("_ho")}  # holdout stays sealed
            rep["finalists"].append(dict(g=g, desc=describe(g), validated=bool(ok), **shown))
            if ok:
                passed_val.append((g, m, trade))
        self.log("validation: %d of %d finalists cleared t >= %.2f on data the search never saw" %
                 (len(passed_val), len(fin), zv))
        self.state["phase"] = "holdout"
        zh = stats.z_one_sided(alpha, max(1, len(passed_val)))
        rep["holdout_bar"] = zh
        for g, m, (pnl, day, risk, mae) in passed_val:
            ok = m["n_ho"] >= MIN_VAL_TRADES and m["m_ho"] > 0 and m["t_ho"] >= zh
            if not ok:
                continue
            sim_all = prop.summarize(prop.simulate_account(pnl, day, mae, len(self.d["days"]), self.rules), self.rules)
            ho_mask = day >= self.b
            sim_ho = prop.summarize(prop.simulate_account(
                pnl[ho_mask], day[ho_mask], mae[ho_mask], len(self.d["days"]), self.rules, start_stride=3), self.rules)
            rep["survivors"].append(dict(g=g, desc=describe(g), flow=self.flow_overlay(g), prop_all=sim_all, prop_holdout=sim_ho,
                                         equity=np.cumsum(pnl).round(1)[::max(1, len(pnl) // 400)].tolist(),
                                         days=day[::max(1, len(day) // 400)].tolist(), **m))
        if rep["survivors"]:
            rep["verdict"] = "SURVIVORS FOUND"
        self.state["phase"] = "walk-forward"
        rep["walk_forward"] = self.walk_forward()
        self.state["phase"] = "done"
        return rep
