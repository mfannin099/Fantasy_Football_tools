"""Turn what's known before a draft into expected points and a range of outcomes.

For each position, a straight-line fit learned from past seasons:

    expected points = a + b * log(ADP + 20) + c * ESPN projection

Both inputs earn their place: in 2018-2025, projections told us something ADP
didn't for RBs and TEs every year, and ADP covers the years ESPN's saved
projections are unusable. The fit also corrects projections for running high.
The 20 stops the curve from shooting up at the first few picks, where it would
otherwise promise receivers 50 points more than they've delivered.

The range of outcomes comes from how far similar players really finished from
their own forecast, so it includes real injuries and breakouts.
"""

import sys
from dataclasses import dataclass

import numpy as np
import pandas as pd

from fftools.market import last_week
from fftools.storage import MARKET_CSV
from fftools.value import replacement_points

POSITIONS = ["QB", "RB", "WR", "TE"]
UNDRAFTED_ADP = 200.0
CURVE_OFFSET = 20
SIMILAR_PLAYERS = 40


def usable_projections(season: pd.DataFrame) -> bool:
    """False once ESPN has overwritten a season's preseason projections.

    During the season they shrink to "points still to come", and for 2023 they
    were never restored. Real ones average over 200 for early picks.
    """
    early = season[season["adp"] <= 100]
    return bool(early["projection"].mean() > 150)


def finished(season: pd.DataFrame) -> bool:
    year = int(season["season"].iloc[0])
    return season["last_week_played"].max() >= last_week(year)


def clean(season: pd.DataFrame) -> pd.DataFrame:
    """Draftable players, with unusable projections blanked out."""
    season = season[season["player_id"].notna()].copy()
    if not usable_projections(season):
        season["projection"] = np.nan
    # A zero means he was ruled out for the year right before week 1, which
    # drafters didn't know yet.
    season.loc[season["projection"] <= 0, "projection"] = np.nan
    drafted = season["adp"].notna()
    # Keep some undrafted players too, so late rounds don't run out of names.
    extras = season[~drafted].nlargest(60, "projection")
    extras = extras.assign(adp=UNDRAFTED_ADP + np.arange(len(extras)))
    return pd.concat([season[drafted], extras]).reset_index(drop=True)


def features(players: pd.DataFrame, with_projection: bool) -> np.ndarray:
    adp = players["adp"].to_numpy(dtype=float)
    columns = [np.ones(len(players)), np.log(adp + CURVE_OFFSET)]
    if with_projection:
        columns.append(players["projection"].to_numpy(dtype=float))
    return np.column_stack(columns)


def waiver_points(season: pd.DataFrame) -> dict[str, float]:
    """Points a free pickup was worth at each position that season."""
    return replacement_points(season.rename(columns={"points": "season_points"}))


@dataclass
class Fit:
    weights: np.ndarray
    expected: np.ndarray  # past players' forecasts, in order
    miss: np.ndarray  # how far each of them finished from it


class Forecast:
    """Learned from `past` (finished seasons of market data)."""

    def __init__(self, past: pd.DataFrame):
        seasons = [clean(s) for _, s in past.groupby("season") if finished(s)]
        if not seasons:
            raise ValueError("No finished seasons to learn from")
        levels = pd.DataFrame(
            [waiver_points(s) for _, s in past.groupby("season") if finished(s)]
        )
        self.waivers = levels.mean().to_dict()
        known = pd.concat(seasons)
        known = known[known["adp"] < UNDRAFTED_ADP]
        # Seasons before 2021 were a week shorter; put them on today's scale.
        known["points"] *= [17 / last_week(year) for year in known["season"]]
        self.fits = {}
        for position in POSITIONS:
            group = known[known["position"] == position]
            for with_projection in (True, False):
                rows = group.dropna(subset=["projection"]) if with_projection else group
                x = features(rows, with_projection)
                y = rows["points"].to_numpy(dtype=float)
                weights = np.linalg.lstsq(x, y, rcond=None)[0]
                expected = x @ weights
                order = np.argsort(expected)
                self.fits[position, with_projection] = Fit(
                    weights, expected[order], (y - expected)[order]
                )

    def add_expected(self, season: pd.DataFrame) -> pd.DataFrame:
        """The season's draftable players with an `expected` points column."""
        players = clean(season)
        players["expected"] = 0.0
        has_projection = players["projection"].notna()
        for (position, with_projection), fit in self.fits.items():
            rows = (players["position"] == position) & (
                has_projection == with_projection
            )
            if rows.any():
                x = features(players[rows], with_projection)
                players.loc[rows, "expected"] = np.maximum(x @ fit.weights, 0)
        return players

    def sample(self, players: pd.DataFrame, sims: int, rng) -> np.ndarray:
        """Made-up season points: one row per simulation, one column per player."""
        outcomes = np.zeros((sims, len(players)))
        columns = zip(
            players["position"], players["projection"].notna(), players["expected"]
        )
        for i, (position, with_projection, expected) in enumerate(columns):
            fit = self.fits[position, with_projection]
            size = min(SIMILAR_PLAYERS, len(fit.miss))
            start = np.searchsorted(fit.expected, expected) - size // 2
            start = int(np.clip(start, 0, len(fit.miss) - size))
            similar = fit.miss[start : start + size]
            outcomes[:, i] = expected + rng.choice(similar, size=sims)
        return np.maximum(outcomes, 0)


def load_season_to_draft(year: int | None = None):
    """(year, Forecast, players) ready to draft, for the newest season with ADP.

    The forecast only learns from earlier seasons.
    """
    if not MARKET_CSV.exists():
        sys.exit("No data yet - run `uv run scripts/get_draft_data.py` first.")
    market = pd.read_csv(MARKET_CSV)
    have_adp = sorted(int(y) for y in market.dropna(subset=["adp"])["season"].unique())
    year = year or have_adp[-1]
    if year not in have_adp[1:]:
        sys.exit(f"No ADP for {year}. Seasons available: {have_adp[1:]}")
    season = market[market["season"] == year]
    if not usable_projections(season):
        print(f"Note: no preseason projections for {year}, so this uses ADP alone.")
    forecast = Forecast(market[market["season"] < year])
    return year, forecast, forecast.add_expected(season)
