"""What the draft should have been: the whole league redrafted in hindsight.

All 12 teams draft again in the real draft order, each knowing how the season
turned out. Every player can be taken only once. The team on the clock takes
the player who adds the most to its starting lineup (QB, 2 RB, 2 WR, TE, FLEX,
D/ST, K), measured in points above replacement so positions compare fairly. If
nobody improves the lineup, it fills an empty starting spot, or else takes the
most valuable RB, WR or TE left for the bench. With a team's last picks it
fills any starting spot still empty.

There's no ADP limit: anyone left can go at any pick, as in a real hindsight
redraft. The one exception is kickers and defenses, which can't go before
round 10, since no league takes them sooner.

Weekly lineup choices, byes and waiver pickups aren't modeled.
"""

import pandas as pd

from fftools.lineup import FLEX_POSITIONS, STARTERS, TEAMS, above_replacement

KICKER_DEFENSE_FIRST_PICK = 9 * TEAMS + 1  # the first pick of round 10


def lineup_value(roster: dict[str, list[float]]) -> float:
    """Value of the best starting lineup from a roster of values by position."""
    total, flex = 0.0, []
    for pos, count in STARTERS.items():
        best = sorted(roster.get(pos, []), reverse=True)
        total += sum(best[:count])
        if pos in FLEX_POSITIONS:
            flex += best[count:]
    return total + max(flex, default=0.0)


def open_spots(roster: dict[str, list[float]]) -> dict[str, int]:
    """Empty starting spots by position (the flex aside)."""
    spots = {pos: n - len(roster.get(pos, [])) for pos, n in STARTERS.items()}
    return {pos: n for pos, n in spots.items() if n > 0}


def choose(
    board: pd.DataFrame, pick: int, roster: dict[str, list[float]], picks_left: int
) -> int:
    """Index of the player the team should take at `pick` from `board`."""
    options = board[board["earliest_pick"] <= pick]
    spots = open_spots(roster)
    if picks_left <= sum(spots.values()):  # every pick left must fill a spot
        options = options[options["position"].isin(spots)]
    now = lineup_value(roster)
    best, best_key = None, None
    # Only the most valuable player at each position can be the best choice.
    for pos, group in options.groupby("position"):
        top = group["value"].idxmax()
        value = group.at[top, "value"]
        gain = lineup_value({**roster, pos: [*roster.get(pos, []), value]}) - now
        # A gain wins. With none, fill an empty starting spot, then the bench,
        # which takes RBs, WRs and TEs, never a second QB, K or D/ST.
        key = (max(gain, 0), pos in spots, pos in FLEX_POSITIONS, value)
        if best_key is None or key > best_key:
            best, best_key = top, key
    return best


def season_redraft(draft: pd.DataFrame, players: pd.DataFrame) -> pd.DataFrame:
    """One season's redraft: one row per real pick with who should have gone."""
    board = players[players["position"].isin(STARTERS)].copy()
    board["value"] = above_replacement(board, players)
    kicker_defense = board["position"].isin(["K", "D/ST"])
    board["earliest_pick"] = kicker_defense * KICKER_DEFENSE_FIRST_PICK

    order = draft.sort_values("overall_pick")
    picks_left = order["team_name"].value_counts().to_dict()
    rosters = {team: {} for team in picks_left}
    rows = []
    for pick, team in zip(order["overall_pick"], order["team_name"]):
        taken = choose(board, pick, rosters[team], picks_left[team])
        player = board.loc[taken]
        rosters[team].setdefault(player["position"], []).append(player["value"])
        picks_left[team] -= 1
        board = board.drop(taken)
        rows.append(
            {
                "team_name": team,
                "overall_pick": pick,
                "optimal_player_id": player["player_id"],
                "optimal_pick": player["player"],
                "optimal_position": player["position"],
                "optimal_points": player["actual_points"],
            }
        )
    return pd.DataFrame(rows)


def optimal_drafts(drafts: pd.DataFrame, player_points: pd.DataFrame) -> pd.DataFrame:
    """The redraft of every season: one row per real pick (season, team_name,
    overall_pick) with the optimal player's id, name, position and points."""
    solved = []
    for season, draft in drafts.groupby("season"):
        players = player_points[player_points["season"] == season]
        solved.append(season_redraft(draft, players).assign(season=season))
    return pd.concat(solved, ignore_index=True)
