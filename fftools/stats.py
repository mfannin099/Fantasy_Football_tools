"""Small-sample statistics for step 5.

The league has 60 team-seasons, 48 of them finished, and 4 champions, so the
tests here assume nothing about the shape of the data and are run against
chance directly:

  Spearman's rho   correlation of ranks, from -1 to 1. One huge season can't
                   drive it the way it can drive an ordinary correlation.
  permutation p    shuffle the outcome among the teams of each season 10,000
                   times; p is the share of shuffles that look at least as
                   strong as the real data. Small p = hard to get by chance.
  bootstrap range  resample the team-seasons 2,000 times; 95% of the rhos fall
                   inside this range.
  q-value          p adjusted for running many tests at once (Benjamini-
                   Hochberg). Test 30 things and one or two will have p < 0.05
                   by luck alone, so q < 0.10 is the bar for "worth noticing".
"""

from itertools import product

import numpy as np
import pandas as pd
from scipy.stats import rankdata

PERMUTATIONS = 10_000
BOOTSTRAPS = 2_000
RNG_SEED = 2026  # fixed, so every run prints the same numbers


def rng() -> np.random.Generator:
    return np.random.default_rng(RNG_SEED)


def _rowwise_corr(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Correlation of x with each row of y (or of each row pair)."""
    x = x - x.mean(axis=-1, keepdims=True)
    y = y - y.mean(axis=-1, keepdims=True)
    top = (x * y).sum(axis=-1)
    bottom = np.sqrt((x * x).sum(axis=-1) * (y * y).sum(axis=-1))
    with np.errstate(invalid="ignore", divide="ignore"):
        return top / bottom


def within_season_shuffles(seasons: np.ndarray, n: int) -> np.ndarray:
    """`n` rows of indices, each a shuffle that only swaps teams of one season."""
    generator = rng()
    index = np.tile(np.arange(len(seasons)), (n, 1))
    for season in np.unique(seasons):
        cols = np.flatnonzero(seasons == season)
        index[:, cols] = generator.permuted(index[:, cols], axis=1)
    return index


def spearman(x: pd.Series, y: pd.Series, seasons: pd.Series) -> dict:
    """rho, its bootstrap 95% range, and a within-season permutation p."""
    keep = x.notna() & y.notna()
    x, y, seasons = x[keep].to_numpy(), y[keep].to_numpy(), seasons[keep].to_numpy()
    rx, ry = rankdata(x), rankdata(y)
    rho = float(_rowwise_corr(rx, ry))
    if np.isnan(rho):
        return {"n": len(x), "rho": np.nan, "low": np.nan, "high": np.nan, "p": 1.0}
    shuffled = ry[within_season_shuffles(seasons, PERMUTATIONS)]
    null = _rowwise_corr(rx, shuffled)
    p = (1 + np.sum(np.abs(null) >= abs(rho) - 1e-12)) / (1 + PERMUTATIONS)
    draws = rng().integers(0, len(x), size=(BOOTSTRAPS, len(x)))
    boot = _rowwise_corr(rankdata(x[draws], axis=1), rankdata(y[draws], axis=1))
    low, high = np.nanpercentile(boot, [2.5, 97.5])
    return {"n": len(x), "rho": rho, "low": low, "high": high, "p": p}


def group_difference(
    flag: pd.Series, outcome: pd.Series, seasons: pd.Series
) -> tuple[float, float]:
    """Mean outcome with the flag minus without it, and its permutation p."""
    keep = outcome.notna()
    f = flag[keep].to_numpy(bool)
    y = outcome[keep].to_numpy(float)
    if f.all() or not f.any():
        return np.nan, 1.0
    real = y[f].mean() - y[~f].mean()
    shuffled = y[within_season_shuffles(seasons[keep].to_numpy(), PERMUTATIONS)]
    null = shuffled[:, f].mean(axis=1) - shuffled[:, ~f].mean(axis=1)
    p = (1 + np.sum(np.abs(null) >= abs(real) - 1e-12)) / (1 + PERMUTATIONS)
    return real, p


def q_values(p: pd.Series) -> pd.Series:
    """Benjamini-Hochberg: p adjusted for how many tests were run."""
    order = p.sort_values()
    m = len(order)
    adjusted = (order * m / np.arange(1, m + 1))[::-1].cummin()[::-1].clip(upper=1)
    return adjusted.reindex(p.index)


def exact_mean_rank_p(ranks_by_season: list[np.ndarray], picked: list[float]) -> float:
    """Chance that one random team per season averages a rank at least as far
    from the middle as the `picked` teams did. Every combination is counted, so
    this is exact (12^4 = 20,736 combinations for 4 seasons)."""
    middle = np.mean([r.mean() for r in ranks_by_season])
    seen = abs(np.mean(picked) - middle)
    means = np.array([np.mean(c) for c in product(*ranks_by_season)])
    return float(np.mean(np.abs(means - middle) >= seen - 1e-9))


def icc(
    values: pd.Series, groups: pd.Series, seasons: pd.Series
) -> tuple[float, float]:
    """How much of the spread is between owners rather than within them
    (one-way intraclass correlation), and a permutation p that shuffles owners
    among the teams of each season. 0 = owners don't differ; 1 = an owner gets
    the same result every year."""
    keep = values.notna()
    y, s = values[keep].to_numpy(float), seasons[keep]
    g = pd.factorize(groups[keep])[0]
    n, k = len(y), g.max() + 1

    def statistic(labels: np.ndarray) -> float:
        sizes = np.bincount(labels, minlength=k)
        means = np.bincount(labels, weights=y, minlength=k) / sizes
        between = (sizes * (means - y.mean()) ** 2).sum()
        within = ((y - means[labels]) ** 2).sum()
        ms_between, ms_within = between / (k - 1), within / (n - k)
        k0 = (n - (sizes**2).sum() / n) / (k - 1)
        return (ms_between - ms_within) / (ms_between + (k0 - 1) * ms_within)

    real = statistic(g)
    shuffles = within_season_shuffles(s.to_numpy(), 1_000)
    null = np.array([statistic(g[row]) for row in shuffles])
    p = (1 + np.sum(null >= real - 1e-12)) / (1 + len(null))
    return real, p


def stars(q: float) -> str:
    return "**" if q < 0.05 else "*" if q < 0.10 else ""
