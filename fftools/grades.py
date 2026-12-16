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

from fftools.forecast import POSITIONS, finished
from fftools.market import last_week
from fftools.value import above_replacement

AVERAGE_SCORE = 5.5
POINTS_PER_DEVIATION = 2
# Lowest score for each letter. Scores bunch around 5.5, so a typical year has
# one or two A's, two or three B's and D's, four or five C's and an F.
LETTERS = {"A": 8.0, "B": 6.5, "C": 4.5, "D": 3.0, "F": 0.0}


def add_adp_rank(market: pd.DataFrame) -> pd.DataFrame:
    """The players with an ADP, numbered 1, 2, 3... in each season.

    The rank, not the ADP itself, is what compares with a pick number: ADPs are
    averages, so they bunch up, and nobody's is exactly 1. Ties share a rank.
    """
    drafted = market[market["adp"].notna()].copy()
    ranks = drafted.groupby("season")["adp"].rank(method="min")
    return drafted.assign(adp_rank=ranks.astype(int))


class PickValue:
    """Points above a free pickup that each spot in the draft normally returns.

    A falling curve fitted to the players at each ADP rank in finished seasons.
    Kickers and defenses still take up ranks, but aren't used in the fit.
    """

    def __init__(self, market: pd.DataFrame):
        over = [season for _, season in market.groupby("season") if finished(season)]
        everyone = pd.concat(over).rename(columns={"points": "season_points"})
        players = add_adp_rank(everyone).fillna({"season_points": 0})
        players = players[players["position"].isin(POSITIONS)]
        value = above_replacement(players, everyone).clip(lower=0)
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


def grade_picks(
    history: pd.DataFrame, all_players: pd.DataFrame, market: pd.DataFrame
) -> pd.DataFrame:
    """Every draft pick, with how it compared with ADP and how it turned out."""
    ranked = add_adp_rank(market)
    picks = history.merge(
        ranked[["season", "player_id", "adp", "adp_rank"]],
        on=["season", "player_id"],
        how="left",
    )
    # Someone with no ADP went after everyone who has one.
    end_of_list = picks["season"].map(ranked.groupby("season")["adp_rank"].max()) + 1
    picks["has_adp"] = picks["adp_rank"].notna()
    picks["adp_rank"] = picks["adp_rank"].fillna(end_of_list).astype(int)
    # Above 0: taken later than ADP, a bargain. Below 0: a reach.
    picks["picks_after_adp"] = picks["overall_pick"] - picks["adp_rank"]

    worth = PickValue(market)
    picks["pick_worth"] = worth(picks["overall_pick"])
    picks["adp_gain"] = worth(picks["adp_rank"]) - picks["pick_worth"]
    # Never below 0: a bust gets dropped for someone off waivers.
    picks["value"] = above_replacement(picks, all_players).clip(lower=0)
    picks["result_gain"] = picks["value"] - picks["pick_worth"]
    return picks


def scores(gains: pd.Series, seasons: pd.Series) -> pd.Series:
    """Turn teams' total gains into 1-10 scores against their own season."""
    by_season = gains.groupby(seasons)
    average, spread = by_season.transform("mean"), by_season.transform("std", ddof=0)
    score = AVERAGE_SCORE + POINTS_PER_DEVIATION * (gains - average) / spread
    return score.clip(1, 10).round(1)


def letter(score: float) -> str:
    return next(grade for grade, lowest in LETTERS.items() if score >= lowest)


def grade_teams(picks: pd.DataFrame) -> pd.DataFrame:
    """One row per team and season, best ADP grade first."""
    first_round = picks[picks["round"] == 1]
    teams = first_round[["season", "owner", "team_name", "round_pick"]]
    teams = teams.rename(columns={"round_pick": "slot"})
    gains = picks.groupby(["season", "team_name"])[["adp_gain", "result_gain"]].sum()
    teams = teams.join(gains, on=["season", "team_name"])
    for kind in ("adp", "result"):
        gain = teams[f"{kind}_gain"]
        teams[f"{kind}_score"] = scores(gain, teams["season"])
        teams[f"{kind}_grade"] = teams[f"{kind}_score"].map(letter)
        teams[f"{kind}_rank"] = (
            gain.groupby(teams["season"]).rank(ascending=False).astype(int)
        )
    return teams.sort_values(["season", "adp_rank"], ignore_index=True)
