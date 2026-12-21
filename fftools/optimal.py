"""The best possible draft in hindsight, from each of the 12 draft slots.

The rules: one team drafts knowing how the season turned out, while the other
11 teams make exactly the picks they really made. At each of its turns that
team can take anyone not yet picked in the real draft, including players
nobody in the league drafted.

"Best" means the starting lineup (QB, 2 RB, 2 WR, TE, FLEX, D/ST, K) with the
most season points. Weekly lineup choices, byes and waiver pickups aren't
modeled. Each slot is solved on its own, so the same player can show up in
several teams' optimal drafts.
"""

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp

from fftools.lineup import FLEX_POSITIONS, STARTERS, above_replacement

LINEUP_SIZE = sum(STARTERS.values()) + 1  # +1 for the flex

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


def best_roster(pool: pd.DataFrame, my_picks: list[int]) -> pd.DataFrame:
    """Best roster available to a team holding the overall picks `my_picks`.

    `pool` needs `gone_after`: the overall pick at which the player was really
    taken (infinity if undrafted). We can only take him at that pick or sooner.
    """
    # Only the top scorers at a position can ever matter: at most one roster's
    # worth of players better than him could be taken ahead of him, at each of
    # our picks. Trimming the rest keeps the solver fast.
    n_picks = len(my_picks)
    keep = set()
    for pick in my_picks:
        available = pool[pool["gone_after"] >= pick]
        for _, group in available.groupby("position"):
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
    # Before our (k+1)th pick we've only made k picks, so at most k of the
    # players we end up with can be ones who are gone by then.
    for k, pick in enumerate(my_picks):
        gone = (pool["gone_after"] < pick).to_numpy(dtype=float)
        constraints.append(LinearConstraint(np.tile(gone, 2), 0, k))

    result = milp(
        -value,
        constraints=constraints,
        integrality=np.ones(2 * n),
        bounds=Bounds(0, 1),
        options={"mip_rel_gap": 0},  # the true best, not "close enough"
    )
    if not result.success:
        raise RuntimeError(f"No legal draft found for picks {my_picks}")

    chosen = np.round(result.x).astype(bool)
    roster = pool[chosen[:n] | chosen[n:]]
    # Take whoever would be gone soonest first; ties (undrafted) by points.
    return roster.sort_values(["gone_after", "actual_points"], ascending=[True, False])


def optimal_drafts(drafts: pd.DataFrame, player_points: pd.DataFrame) -> pd.DataFrame:
    """Every team's optimal draft, every season: the same rows as `drafts`, but
    with the players they should have taken."""
    player_columns = ["player_id", "player", "position", "actual_points"]
    solved = []
    for season, draft in drafts.groupby("season"):
        players = player_points[player_points["season"] == season]
        pool = players[players["position"].isin(STARTERS)].copy()
        taken_at = draft.set_index("player_id")["overall_pick"]
        pool["gone_after"] = pool["player_id"].map(taken_at).fillna(np.inf)
        pool["above_replacement"] = above_replacement(pool, players)
        for _, real in draft.groupby("team_name"):
            real = real.sort_values("overall_pick")
            roster = best_roster(pool, real["overall_pick"].tolist())
            best = real.copy()
            best[player_columns] = roster[player_columns].to_numpy()
            solved.append(best)
    optimal = pd.concat(solved, ignore_index=True)
    return optimal.astype({"player_id": int, "actual_points": float})
