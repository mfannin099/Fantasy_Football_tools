"""The best draft each team could realistically have made, in hindsight.

The rules: one team redrafts knowing how the season turned out, while the
other 11 teams make exactly the picks they really made. At each of its picks a
player is a fair option if both are true:

  - he was still on the board in the real draft, and
  - his ADP rank is no more than one round (12 picks) after the pick, so
    nobody would have called it a wild reach. Fallers, whose ADP rank is
    earlier than the pick, count too. A player with no ADP counts only in the
    last round. Kickers and defenses have no ADP limit.

The player a team really took at a pick is always a fair option there, so the
optimal draft is never worse than the real one.

"Best" means the starting lineup (QB, 2 RB, 2 WR, TE, FLEX, D/ST, K) with the
most season points. Weekly lineup choices, byes and waiver pickups aren't
modeled. Each team is solved on its own, so the same player can show up in
several teams' optimal drafts.
"""

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp

from fftools.lineup import FLEX_POSITIONS, STARTERS, TEAMS, above_replacement

LINEUP_SIZE = sum(STARTERS.values()) + 1  # +1 for the flex
REACH_LIMIT = TEAMS  # how far ahead of his ADP rank a player can be taken
NO_ADP_LIMIT = {"K", "D/ST"}

# Bench players barely count: just enough to fill the bench sensibly without
# ever costing the starting lineup a point that matters.
BENCH_WEIGHT = 0.001


def lineup_constraints(positions: pd.Series, n_vars: int) -> list[LinearConstraint]:
    """A legal starting lineup, where the first len(positions) variables are
    1 if that player starts."""
    constraints = []
    for pos, count in STARTERS.items():
        row = np.zeros(n_vars)
        row[: len(positions)] = positions == pos
        most = count + 1 if pos in FLEX_POSITIONS else count
        constraints.append(LinearConstraint(row, count, most))
    size = np.zeros(n_vars)
    size[: len(positions)] = 1
    constraints.append(LinearConstraint(size, LINEUP_SIZE, LINEUP_SIZE))
    return constraints


def pick_windows(
    pool: pd.DataFrame, my_picks: list[int], my_players: set[int], draft_size: int
) -> pd.DataFrame:
    """Add `first` and `last`: the range of our picks (0 = our first) at which
    each player is a fair option. Players with no fair pick are dropped.

    `pool` needs `gone_after` (the overall pick at which he was really taken,
    infinity if undrafted) and `adp_rank`. `my_players` are the ids this team
    really drafted.
    """
    picks = np.array(my_picks)
    # Still on the board: our picks up to the one where he was really taken.
    last = np.searchsorted(picks, pool["gone_after"], side="right") - 1
    # Not a wild reach: our picks no more than REACH_LIMIT before his ADP rank.
    rank = pool["adp_rank"].fillna(draft_size + 1)
    rank = rank.where(~pool["position"].isin(NO_ADP_LIMIT), 0)
    first = np.searchsorted(picks, rank - REACH_LIMIT, side="left")
    # What the team really did is always allowed.
    first = np.where(pool["player_id"].isin(my_players), np.minimum(first, last), first)
    windowed = pool.assign(first=first, last=last)
    return windowed[windowed["first"] <= windowed["last"]]


def best_roster(pool: pd.DataFrame, n_picks: int) -> pd.DataFrame:
    """The best roster of `n_picks` players that can be drafted in order.

    `pool` needs `first` and `last` from `pick_windows`. The roster comes back
    sorted into the order of our picks.
    """
    # Only the top scorers at a position can ever matter: at each of our picks
    # at most n_picks - 1 others could be on the roster ahead of him. Trimming
    # the rest keeps the solver fast.
    keep = set()
    for i in range(n_picks):
        options = pool[(pool["first"] <= i) & (pool["last"] >= i)]
        for _, group in options.groupby("position"):
            keep.update(group.nlargest(n_picks, "actual_points").index)
    pool = pool.loc[sorted(keep)].reset_index(drop=True)

    # Variables: [starts_0..starts_n, benched_0..benched_n], each 0 or 1.
    n = len(pool)
    value = np.concatenate(
        [pool["actual_points"], BENCH_WEIGHT * pool["above_replacement"]]
    )
    constraints = lineup_constraints(pool["position"], 2 * n)
    constraints.append(LinearConstraint(np.hstack([np.eye(n)] * 2), 0, 1))
    constraints.append(LinearConstraint(np.ones(2 * n), n_picks, n_picks))
    # Each player needs one of our picks inside his window. That's possible
    # exactly when, for every run of our picks i..j, no more players than
    # there are picks in it can only be taken within it.
    first, last = pool["first"].to_numpy(), pool["last"].to_numpy()
    for i in range(n_picks):
        for j in range(i, n_picks):
            inside = ((first >= i) & (last <= j)).astype(float)
            if inside.any():
                constraints.append(LinearConstraint(np.tile(inside, 2), 0, j - i + 1))

    result = milp(
        -value,
        constraints=constraints,
        integrality=np.ones(2 * n),
        bounds=Bounds(0, 1),
        options={"mip_rel_gap": 0},  # the true best, not "close enough"
    )
    if not result.success:
        raise RuntimeError(f"No legal draft found for {n_picks} picks")

    chosen = np.round(result.x).astype(bool)
    return in_pick_order(pool[chosen[:n] | chosen[n:]], n_picks)


def in_pick_order(roster: pd.DataFrame, n_picks: int) -> pd.DataFrame:
    """Give each player one of our picks inside his window.

    At each pick, take whoever's window closes soonest (then the most points).
    That always works when any order does.
    """
    left = roster.copy()
    order = []
    for i in range(n_picks):
        options = left[(left["first"] <= i) & (left["last"] >= i)]
        if options.empty:
            raise RuntimeError("No order fits every player's window")
        best = options.sort_values(["last", "actual_points"], ascending=[True, False])
        order.append(best.index[0])
        left = left.drop(best.index[0])
    return roster.loc[order]


def optimal_drafts(
    drafts: pd.DataFrame, player_points: pd.DataFrame, adp: pd.DataFrame
) -> pd.DataFrame:
    """Every team's optimal pick at each of its real picks, every season.

    One row per real pick: season, team_name, overall_pick, and the optimal
    player's id, name, position and points.
    """
    solved = []
    for season, draft in drafts.groupby("season"):
        players = player_points[player_points["season"] == season]
        pool = players[players["position"].isin(STARTERS)].copy()
        taken_at = draft.set_index("player_id")["overall_pick"]
        pool["gone_after"] = pool["player_id"].map(taken_at).fillna(np.inf)
        ranks = adp[adp["season"] == season].dropna(subset=["player_id"])
        pool["adp_rank"] = pool["player_id"].map(
            ranks.set_index("player_id")["adp_rank"]
        )
        pool["above_replacement"] = above_replacement(pool, players)
        draft_size = draft["overall_pick"].max()
        for team_name, real in draft.groupby("team_name"):
            my_picks = sorted(real["overall_pick"])
            options = pick_windows(pool, my_picks, set(real["player_id"]), draft_size)
            roster = best_roster(options, len(my_picks))
            solved.append(
                pd.DataFrame(
                    {
                        "season": season,
                        "team_name": team_name,
                        "overall_pick": my_picks,
                        "optimal_player_id": roster["player_id"].to_numpy(),
                        "optimal_pick": roster["player"].to_numpy(),
                        "optimal_position": roster["position"].to_numpy(),
                        "optimal_points": roster["actual_points"].to_numpy(),
                    }
                )
            )
    return pd.concat(solved, ignore_index=True)
