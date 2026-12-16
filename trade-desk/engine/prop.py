"""MyFundedFutures Builder 25K, as rules the engine must obey.

Source: MFFU's own help-center article for the Builder 25K plan, read 2026-12-11 and recorded in
docs/memory/mffu-25k-official-rules.md. Every number is in RULES so it can be edited when the vendor changes it.

NOT on the vendor pages, so ASSUMED (and printed in every report): the evaluation price, the contract limit, and
whether a payout may dip below the buffer (modelled: it may not).
Intra-trade breaches use the trade's worst open loss (MAE), the conservative reading of an EOD-trailing floor.
"""
import numpy as np

RULES = dict(
    name="MFFU Builder 25K",
    target=1500.0,           # eval profit target ($)
    mll=1000.0,              # max loss, trails the END-OF-DAY high-water mark
    lock=100.0,              # floor stops trailing once it reaches start + $100
    daily_pause=600.0,       # soft daily loss: no new trades the rest of that day
    min_days=1,              # eval minimum trading days
    funded_start=0.0,        # funded sim account starts at $0 with the same $1,000 trailing floor
    buffer=1100.0,           # balance that must stay behind before a payout
    min_payout=250.0,
    payout_cap=1000.0,
    max_payouts=5,
    split=0.80,              # trader keeps 80%
    payout_consistency=0.50,  # best day may be at most 50% of the cycle's profit
    payout_min_days=2,
    eval_fee=109.0,          # ASSUMPTION: the help pages give no price
    usd_per_pt=2.0,          # MNQ
    contracts=1,
    max_eval_days=400,
)


def max_risk_points(rules=RULES, risk_dollars=250.0):
    """Widest stop (points) a single trade may carry: one stop must never cost more than risk_dollars."""
    return risk_dollars / (rules["usd_per_pt"] * rules["contracts"])


def _by_day(pnl, day, mae):
    order = np.argsort(day, kind="stable")
    pnl, day, mae = pnl[order], day[order], mae[order]
    cuts = np.flatnonzero(np.diff(day)) + 1
    return np.split(day, cuts), np.split(pnl, cuts), np.split(mae, cuts)


def _run_day(bal, floor, pnls, maes, k, pause, sess):
    """Trade one session. Returns (bal, breached, day_pnl, traded)."""
    start = bal
    for pp, mm in zip(pnls, maes):
        if pause and bal - start <= -pause:
            break                                           # soft daily pause: stop for the day
        if bal + mm * k <= floor:
            return bal + (floor - bal), True, floor - start, True
        bal += pp * k
        if bal <= floor:
            return bal, True, bal - start, True
    return bal, False, bal - start, len(pnls) > 0


def simulate_account(pnl, day, mae, n_days, rules=RULES, start_stride=5):
    """Roll an evaluation (then, if passed, a funded account) from every start_stride-th session."""
    R = rules
    k = R["usd_per_pt"] * R["contracts"]
    if len(pnl) == 0:
        return dict(starts=len(range(0, n_days, start_stride)), passed=0, failed=0,
                    open=len(range(0, n_days, start_stride)), days_to_pass=[], funded=[])
    ud, up, um = _by_day(pnl, day, mae)
    tdays = {int(d[0]): i for i, d in enumerate(ud)}
    keys = np.array(sorted(tdays))
    out = dict(starts=0, passed=0, failed=0, open=0, days_to_pass=[], funded=[], )
    for s0 in range(0, n_days, start_stride):
        out["starts"] += 1
        bal, hwm, floor, traded, status, d_end = 0.0, 0.0, -R["mll"], 0, "open", s0
        for d in range(s0, min(n_days, s0 + R["max_eval_days"])):
            i = tdays.get(d)
            if i is not None:
                bal, breach, _, tr = _run_day(bal, floor, up[i], um[i], k, R["daily_pause"], d)
                traded += int(tr)
                if breach:
                    status, d_end = "failed", d; break
            hwm = max(hwm, bal)
            floor = min(hwm - R["mll"], R["lock"])           # EOD trail, locks at start + $100
            if bal >= R["target"] and traded >= R["min_days"]:
                status, d_end = "passed", d; break
        out[status] += 1
        if status != "passed":
            continue
        out["days_to_pass"].append(d_end - s0 + 1)
        # ----- funded stage -----
        bal, hwm, floor = R["funded_start"], R["funded_start"], R["funded_start"] - R["mll"]
        cyc_profit, cyc_best, cyc_days, paid, kept, blown = 0.0, 0.0, 0, 0, 0.0, False
        for d in range(d_end + 1, n_days):
            i = tdays.get(d)
            if i is not None:
                before = bal
                bal, breach, dp, tr = _run_day(bal, floor, up[i], um[i], k, R["daily_pause"], d)
                if breach:
                    blown = True; break
                if tr:
                    cyc_days += 1; cyc_profit += dp; cyc_best = max(cyc_best, dp)
            hwm = max(hwm, bal)
            floor = min(hwm - R["mll"], R["lock"])
            room = bal - R["buffer"]
            if (paid < R["max_payouts"] and room >= R["min_payout"] and cyc_days >= R["payout_min_days"]
                    and cyc_profit > 0 and cyc_best <= R["payout_consistency"] * cyc_profit):
                amt = min(R["payout_cap"], room)
                bal -= amt; kept += amt * R["split"]; paid += 1
                cyc_profit, cyc_best, cyc_days = 0.0, 0.0, 0
                if paid >= R["max_payouts"]:
                    break
        out["funded"].append(dict(paid=paid, kept=kept, blown=blown))
    return out


def summarize(sim, rules=RULES):
    n = max(1, sim["starts"])
    f = sim["funded"]
    kept = np.array([x["kept"] for x in f]) if f else np.array([0.0])
    pass_rate = sim["passed"] / n
    exp_net = pass_rate * kept.mean() - rules["eval_fee"]
    return dict(starts=sim["starts"], pass_rate=pass_rate, fail_rate=sim["failed"] / n,
                still_open=sim["open"] / n,
                median_days_to_pass=float(np.median(sim["days_to_pass"])) if sim["days_to_pass"] else None,
                funded_blown=float(np.mean([x["blown"] for x in f])) if f else None,
                funded_ge_1_payout=float(np.mean([x["paid"] >= 1 for x in f])) if f else None,
                avg_kept_per_funded=float(kept.mean()),
                expected_net_per_attempt=float(exp_net), eval_fee=rules["eval_fee"])
