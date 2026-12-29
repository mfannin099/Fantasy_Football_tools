"""The draft board: every player with ADP, what he costs, and what he might return.

One row per player per season. What a player might return comes from players at
his position with a nearby ADP in other finished seasons: their points above
replacement. It uses only cost and position, so a rookie is judged the same way
a veteran is.

A season never learns from itself: the 2024 board is built from the other
finished seasons only, so a mock draft of 2024 doesn't know how 2024 went.
"""

import numpy as np
import pandas as pd
from scipy.optimize import isotonic_regression

from fftools.adp_projections import last_week
from fftools.busts import (
    POSITIONS,
    RED_FLAGS,
    SHORT,
    finish_ranks,
    is_bust,
    projection_ranks,
    signs,
)
from fftools.lineup import TEAMS, above_replacement

HIGH = 0.9  # the high end: what the best tenth of similar players reached
# A tier holds players within this many points of its best. Of 5, 10, 15 and 20,
# 20 set neighboring tiers furthest apart, with players inside one still even.
TIER_GAP = 20
NEAR_SPOTS = 3  # similar players: at least this many places either side...
NEAR_SHARE = 0.3  # ...or this share of his place at his position, if wider


def _costs_and_results(adp: pd.DataFrame) -> pd.DataFrame:
    """Every player with ADP: his cost, his projected rank, and how he did."""
    adp = adp.reset_index(drop=True)
    by_pos = adp.groupby(["season", "position"])
    adp["adp_pos_rank"] = by_pos["adp"].rank(method="first")
    # The projected rank and the finish are among everyone, with ADP or not.
    adp["proj_rank"] = projection_ranks(adp)
    adp["finish_rank"] = finish_ranks(adp)
    results = adp.dropna(subset=["player_id"])[["season", "player_id", "actual_points"]]
    results = results.assign(season=results["season"] + 1)
    adp["last_year_points"] = adp.merge(
        results, on=["season", "player_id"], how="left", suffixes=("_now", "")
    )["actual_points"].round(1)
    # Points above a free pickup, 0 at worst: a bust gets dropped. Seasons
    # before 2021 were a week shorter, so they're put on today's scale.
    value = above_replacement(adp, adp).clip(lower=0)
    adp["value"] = value * [17 / last_week(year) for year in adp["season"]]
    board = adp[adp["adp"].notna()].copy()
    # ESPN's public scoring only matches our league's for these.
    skill = board["position"].isin(POSITIONS)
    board.loc[~skill, ["value", "finish_rank"]] = np.nan
    board["bust"] = is_bust(board["adp_pos_rank"], board["finish_rank"]).where(skill)
    board.loc[~board["season_over"], ["value", "finish_rank", "bust"]] = np.nan
    board["round"] = np.ceil(board["adp_rank"] / TEAMS).astype(int)
    board["proj_vs_cost"] = board["proj_rank"] - board["adp_pos_rank"]
    return board


def _similar(board: pd.DataFrame) -> pd.DataFrame:
    """What similar players returned: average, high end, useful and bust rates."""
    history = board[board["season_over"] & board["position"].isin(POSITIONS)]
    rows = {}
    for (season, position), group in board.groupby(["season", "position"]):
        if position not in POSITIONS:
            continue
        pool = history[
            (history["position"] == position) & (history["season"] != season)
        ]
        for index, rank in group["adp_pos_rank"].items():
            near = max(NEAR_SPOTS, NEAR_SHARE * rank)
            similar = pool[(pool["adp_pos_rank"] - rank).abs() <= near]
            if similar.empty:
                continue
            rows[index] = {
                "value_avg": similar["value"].mean(),
                "value_high": similar["value"].quantile(HIGH),
                "useful_rate": (similar["value"] > 0).mean(),
                "bust_rate": similar["bust"].mean(),
                "similar_players": len(similar),
            }
    return pd.DataFrame.from_dict(rows, orient="index")


def _level(board: pd.DataFrame) -> pd.DataFrame:
    """Smooth the values so a cheaper player is never worth more than a dearer one.

    Late in the draft a couple of lucky seasons among few similar players can
    lift a TE25 above a TE10. Those bumps are averaged out.
    """
    columns = ["value_avg", "value_high"]
    known = board.dropna(subset=columns).sort_values("adp_pos_rank")
    level = board[columns].copy()
    for _, group in known.groupby(["season", "position"]):
        for column in columns:
            level.loc[group.index, column] = isotonic_regression(
                group[column], weights=group["similar_players"], increasing=False
            ).x
    return level


def _tiers(board: pd.DataFrame, gap: float = TIER_GAP) -> pd.Series:
    """Each player's tier at his position that season, 1 = best.

    A new tier starts when a player's average value is more than `gap` points
    below the best player in the current one.
    """
    tiers = {}
    ranked = board[board["value_avg"].notna()].sort_values(
        ["value_avg", "adp_rank"], ascending=[False, True]
    )
    for _, group in ranked.groupby(["season", "position"]):
        tier, top = 0, np.inf
        for index, value in group["value_avg"].items():
            if top - value > gap:
                tier, top = tier + 1, value
            tiers[index] = tier
    return pd.Series(tiers, name="tier")


def _warning_signs(board: pd.DataFrame, nfl: pd.DataFrame) -> pd.DataFrame:
    """Step 6's warning signs for every QB, RB, WR and TE on the board."""
    skill = board[board["position"].isin(POSITIONS)]
    flagged = signs(
        skill[["season", "player_id", "position", "adp_pos_rank", "proj_rank"]], nfl
    )
    text = flagged.apply(
        lambda row: ", ".join(SHORT[key] for key in RED_FLAGS if row[key] == 1), axis=1
    )
    return pd.DataFrame(
        {
            "rookie": flagged["is_rookie"],
            "age": flagged["age"].round(1),
            "red_flags": flagged["red_flags"],
            "warning_signs": text,
            "proj_lower": flagged["proj_lower"],
            "proven": flagged["proven"],
        },
        index=skill.index,
    )


def _byes(board: pd.DataFrame, nfl: pd.DataFrame, byes: pd.DataFrame) -> pd.Series:
    """Each player's bye week, from the team he started the season with.

    Step 1 knows only his team today, so it's used just for the newest season,
    for players who haven't played in it.
    """
    started = nfl.dropna(subset=["espn_id"]).drop_duplicates(["season", "espn_id"])
    started = started.set_index(["season", "espn_id"])["first_team"]
    keys = list(zip(board["season"], board["player_id"].astype(float)))
    team = pd.Series(started.reindex(keys).to_numpy(), index=board.index)
    # The newest with a schedule: a coming season joins the board before it has one.
    newest = board["season"] == byes["season"].max()
    team = team.fillna(board["nfl_team"].where(newest))
    weeks = byes.set_index(["season", "nfl_team"])["bye"]
    off = weeks.reindex(list(zip(board["season"], team)))
    return pd.Series(off.to_numpy(), index=board.index, name="bye")


COLUMNS = [
    "season",
    "season_over",
    "player_id",
    "player",
    "position",
    "bye",
    "adp",
    "adp_source",
    "adp_rank",
    "round",
    "adp_pos_rank",
    "projected_points",
    "rotowire_points",
    "last_year_points",
    "proj_rank",
    "proj_vs_cost",
    "tier",
    "value_avg",
    "value_high",
    "useful_rate",
    "bust_rate",
    "similar_players",
    "rookie",
    "age",
    "red_flags",
    "warning_signs",
    "proj_lower",
    "proven",
    "actual_points",
    "value",
    "finish_rank",
    "bust",
]


def draft_board(
    adp: pd.DataFrame, nfl: pd.DataFrame, byes: pd.DataFrame
) -> pd.DataFrame:
    """The board for every season with ADP, by season then ADP.

    `adp` is step 1's ADP and projections, `nfl` and `byes` step 6's
    NFL player seasons and bye weeks.
    """
    board = _costs_and_results(adp)
    board = board.join(_similar(board)).join(_warning_signs(board, nfl))
    board[["value_avg", "value_high"]] = _level(board)
    board = board.join(_tiers(board)).join(_byes(board, nfl, byes))
    board["tier"] = board["tier"].astype("Int64")
    board["player_id"] = board["player_id"].astype("Int64")
    board["similar_players"] = board["similar_players"].astype("Int64")
    board["bye"] = board["bye"].astype("Int64")
    board["red_flags"] = board["red_flags"].astype("Int64")
    for column in ["value_avg", "value_high", "value"]:
        board[column] = board[column].round(1)
    for column in ["useful_rate", "bust_rate"]:
        board[column] = board[column].round(3)
    return (
        board[COLUMNS]
        .sort_values(["season", "adp_rank", "player"])
        .reset_index(drop=True)
    )
