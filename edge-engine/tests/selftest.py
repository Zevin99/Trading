"""Does the engine deserve belief?  python tests/selftest.py [path-to-NQ_1m.parquet]

1. PLANTED: a known edge is buried in synthetic data. The engine must find it.
2. NULL x N: the same engine on real data with direction scrambled. It must find nothing, and the fraction of
   runs that wrongly find something is the engine's false-positive rate on your data.
"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np
from engine import data, search, nulltests


def run(d, seed, gens=20, pop=60):
    e = search.Engine(d, ledger_path=None, seed=seed, log=lambda *_: None)
    e.search(generations=gens, pop=pop)
    return e, e.gauntlet()


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "..", "data", "NQ_1m.parquet")
    print("== 1. PLANTED EDGE (must be found)")
    t = time.time()
    e, r = run(nulltests.planted_data(seed=1), 1)
    print("   verdict: %s   survivors: %d   (%.0fs, %d trials)" % (r["verdict"], len(r["survivors"]), time.time() - t, r["trials"]))
    for s in r["survivors"][:2]:
        print("   t train/val/holdout = %+.1f / %+.1f / %+.1f   %s" % (s["t_tr"], s["t_va"], s["t_ho"], s["desc"][:70]))
    found = bool(r["survivors"])
    print("   -> %s\n" % ("PASS: found the planted edge" if found else "FAIL: engine is blind, negatives on real data prove little"))

    print("== 2. NULL DATA, real bars with direction scrambled (must find nothing)")
    real = data.load_sessions(path, None, lambda s: None)
    n, bad = int(os.environ.get("NULL_RUNS", 12)), 0
    for i in range(n):
        e, r = run(nulltests.null_data(real, seed=i), 100 + i)  # null is drift-matched; engine detrends both
        bad += len(r["survivors"]) > 0
        print("   null %2d: %-18s best train t=%+.2f  validated=%d" % (
            i + 1, r["verdict"], max(f["t_tr"] for f in r["finalists"]), sum(f["validated"] for f in r["finalists"])))
    print("   -> false-positive rate %d/%d = %.0f%%  (target <= ~5%%)" % (bad, n, 100 * bad / n))
    return 0 if found and bad / n <= 0.10 else 1


if __name__ == "__main__":
    sys.exit(main())
