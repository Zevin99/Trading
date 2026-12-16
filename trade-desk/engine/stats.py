import math
from statistics import NormalDist

_N = NormalDist()


def tstat(x):
    n = len(x)
    if n < 3:
        return 0.0
    sd = float(np_std(x))
    return float(np_mean(x)) / (sd / math.sqrt(n)) if sd > 0 else 0.0


def np_mean(x):
    return sum(x) / len(x) if not hasattr(x, "mean") else x.mean()


def np_std(x):
    if hasattr(x, "std"):
        return x.std(ddof=1)
    m = np_mean(x)
    return math.sqrt(sum((v - m) ** 2 for v in x) / (len(x) - 1))


def z_one_sided(alpha, k):
    """Critical z for ONE test out of k, Bonferroni-corrected."""
    return _N.inv_cdf(1 - alpha / max(1, k))


def expected_max_t(n_trials):
    """Largest t you expect to see among n_trials independent strategies with NO edge (~sqrt(2 ln N)).
    Strategies in a search are correlated, so this overstates the bar a little - which is the safe direction."""
    return math.sqrt(2 * math.log(max(2, n_trials)))
