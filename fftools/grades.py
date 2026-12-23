"""Grade every team's draft, from 1 (bad) to 10 (great) and F to A.

There are two grades, because a good decision can still turn out badly:
  ADP grade      did you get players later than they usually go? This is the
                 draft as it looked on draft day.
  results grade  did your players then outscore what your picks normally return?

Both are measured in points, not picks, because reaching 20 spots in round 1
costs far more than in round 12. What each spot in the draft is worth comes
from how players at that ADP have really done since 2018 (`PickValue`).

  ADP gain     value of the player's place in ADP - value of the pick used
  result gain  points above a free pickup he scored - value of the pick used

A team's gains are added up and compared with the other 11 teams that year:
5.5 is an average draft, and every 2 points is one standard deviation.
"""

import numpy as np
import pandas as pd
from scipy.optimize import curve_fit

from fftools.adp_projections import last_week
from fftools.lineup import above_replacement

AVERAGE_SCORE = 5.5
POINTS_PER_DEVIATION = 2
# Lowest score for each letter. Scores bunch around 5.5, so a typical year has
# one or two A's, two or three B's and D's, four or five C's and an F.
LETTERS = {"A": 8.0, "B": 6.5, "C": 4.5, "D": 3.0, "F": 0.0}


class PickValue:
    """Points above a free pickup that each spot in the draft normally returns.

    A falling curve fitted to the players at each ADP rank in finished seasons.
    """

    def __init__(self, adp: pd.DataFrame):
        finished = adp[adp["season_over"]]
        players = finished.dropna(subset=["adp_rank"]).fillna({"actual_points": 0})
        # ESPN's public scoring only matches our league's for these.
        players = players[players["position"].isin(["QB", "RB", "WR", "TE"])]
        value = above_replacement(players, finished).clip(lower=0)
        # Seasons before 2021 were a week shorter; put them on today's scale.
        value *= [17 / last_week(year) for year in players["season"]]
        self.weights, _ = curve_fit(
            self.curve, players["adp_rank"], value, p0=[100, 40, 5]
        )

    @staticmethod
    def curve(spot, top, fade, floor):
        return top * np.exp(-spot / fade) + floor

    def __call__(self, spot: pd.Series) -> pd.Series:
        return self.curve(spot, *self.weights)


def add_gains(
    picks: pd.DataFrame, player_points: pd.DataFrame, adp: pd.DataFrame
) -> pd.DataFrame:
    """Add what each pick returned, against its usual return and against ADP."""
    worth = PickValue(adp)
    pick_worth = worth(picks["overall_pick"])
    # Someone with no ADP went after everyone who has one.
    end_of_list = picks["season"].map(adp.groupby("season")["adp_rank"].max()) + 1
    adp_worth = worth(picks["adp_rank"].fillna(end_of_list))
    # Never below 0: a bust gets dropped for someone off waivers.
    value = above_replacement(picks, player_points).clip(lower=0)
    return picks.assign(
        value=value,
        pick_value=pick_worth,
        adp_gain=adp_worth - pick_worth,
        result_gain=value - pick_worth,
    )


def scores(gains: pd.Series) -> pd.Series:
    """Turn team totals, indexed by season and team, into 1-10 scores."""
    by_season = gains.groupby("season")
    average, spread = by_season.transform("mean"), by_season.transform("std", ddof=0)
    score = AVERAGE_SCORE + POINTS_PER_DEVIATION * (gains - average) / spread
    return score.clip(1, 10).round(1)


def letter(score: float) -> str:
    return next(grade for grade, lowest in LETTERS.items() if score >= lowest)


def grade_teams(picks: pd.DataFrame) -> pd.DataFrame:
    """Both grades for each team, indexed by season and team name."""
    gains = picks.groupby(["season", "team_name"])[["adp_gain", "result_gain"]].sum()
    grades = {}
    for kind in ("adp", "result"):
        gain = gains[f"{kind}_gain"]
        grades[f"{kind}_grade"] = scores(gain).map(letter)
        grades[f"{kind}_score"] = scores(gain)
        grades[f"{kind}_place"] = gain.groupby("season").rank(ascending=False)
    return pd.DataFrame(grades).astype({"adp_place": int, "result_place": int})
