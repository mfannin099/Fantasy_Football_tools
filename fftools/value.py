"""The league's lineup, and what a player is worth compared with a free one."""

import pandas as pd

# Starters per team. The league has used this lineup every season since 2022.
TEAMS = 12
STARTERS = {"QB": 1, "RB": 2, "WR": 2, "TE": 1, "D/ST": 1, "K": 1}
FLEX_POSITIONS = ["RB", "WR", "TE"]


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
