"""The league's lineup rules, and what a player is worth under them."""

import pandas as pd

TEAMS = 12
# Starters per team. The league has used this lineup every season since 2022.
STARTERS = {"QB": 1, "RB": 2, "WR": 2, "TE": 1, "D/ST": 1, "K": 1}
FLEX_POSITIONS = ["RB", "WR", "TE"]


def best_lineup(roster: pd.DataFrame) -> pd.Series:
    """True for the players in the roster's highest-scoring legal lineup."""
    ranked = roster.sort_values("actual_points", ascending=False)
    place = ranked.groupby("position").cumcount()
    starts = place < ranked["position"].map(STARTERS)
    flex = ranked.index[~starts & ranked["position"].isin(FLEX_POSITIONS)][:1]
    starts[flex] = True
    return starts.reindex(roster.index)


def replacement_points(players: pd.DataFrame) -> dict[str, float]:
    """Points of the best player at each position who isn't a league starter.

    `players` is everyone in one season. Fill all 12 teams' starting spots (then
    the 12 flex spots) with the top scorers; the next player up at each position
    is "replacement level" - roughly what's free on waivers. Points above that
    are what a draft pick really buys you, and they make positions comparable: a
    300-point QB is ordinary, a 300-point RB is not.
    """
    ranked = players.sort_values("actual_points", ascending=False)
    used = {pos: TEAMS * count for pos, count in STARTERS.items()}
    left_for_flex = pd.concat(
        ranked[ranked["position"] == pos].iloc[used[pos] :] for pos in FLEX_POSITIONS
    )
    flex = left_for_flex.nlargest(TEAMS, "actual_points")["position"].value_counts()
    for pos, count in flex.items():
        used[pos] += count
    return {
        pos: ranked.loc[ranked["position"] == pos, "actual_points"].iloc[n]
        for pos, n in used.items()
    }


def above_replacement(players: pd.DataFrame, everyone: pd.DataFrame) -> pd.Series:
    """Each player's points minus replacement level that season.

    Replacement level is worked out from `everyone`, drafted or not.
    """
    level = {
        (season, position): points
        for season, group in everyone.groupby("season")
        for position, points in replacement_points(group).items()
    }
    levels = [level[key] for key in zip(players["season"], players["position"])]
    return players["actual_points"] - levels
