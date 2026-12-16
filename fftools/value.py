"""What a player is worth compared with a free one."""

import pandas as pd

from fftools.league import FLEX_POSITIONS, STARTERS, TEAMS


def replacement_points(players: pd.DataFrame) -> dict[str, float]:
    """Points of the best player at each position who isn't a league starter.

    `players` is one season of all_players_df. Fill all 12 teams' starting
    spots (then the 12 flex spots) with the top scorers; the next player up at
    each position is "replacement level" - roughly what's free on waivers.
    Points above that are what a draft pick really buys you, and they make
    positions comparable: a 300-point QB is ordinary, a 300-point RB is not.
    """
    ranked = players.sort_values("season_points", ascending=False)
    used = {pos: TEAMS * count for pos, count in STARTERS.items()}
    left_for_flex = pd.concat(
        ranked[ranked["position"] == pos].iloc[used[pos] :] for pos in FLEX_POSITIONS
    )
    flex = left_for_flex.nlargest(TEAMS, "season_points")["position"].value_counts()
    for pos, count in flex.items():
        used[pos] += count
    return {
        pos: ranked.loc[ranked["position"] == pos, "season_points"].iloc[n]
        for pos, n in used.items()
        if (ranked["position"] == pos).any()  # data may leave out K and D/ST
    }


def above_replacement(players: pd.DataFrame, all_players: pd.DataFrame) -> pd.Series:
    """Each player's season points minus replacement level that season.

    `players` is any table with season, position and season_points, such as
    draft picks. `all_players` is what replacement level is worked out from.
    """
    level = {
        (season, position): points
        for season, group in all_players.groupby("season")
        for position, points in replacement_points(group).items()
    }
    levels = [level[key] for key in zip(players["season"], players["position"])]
    return players["season_points"] - levels
