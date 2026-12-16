"""The perfect draft in hindsight, from each of the 12 draft slots, every season.

The rules: one team drafts knowing how the season turned out, while the other
11 teams make exactly the picks they really made. At each of its turns that
team can take anyone not yet picked in the real draft, including players
nobody in the league drafted.

"Perfect" means the starting lineup (QB, 2 RB, 2 WR, TE, FLEX, D/ST, K) with
the most season points. Each slot is solved on its own, so the same player can
show up in several columns of the board.

Two limits to keep in mind:
  - Points are totals for our fantasy season. Weekly lineup choices, byes and
    waiver pickups aren't modeled.
  - This is hindsight, so it's a ceiling, not a plan. What repeats from year
    to year (see draft_strategy.py) is the useful part.

Output, always covering every saved season:
  reports/optimal_draft.xlsx   one board per season
  site_data/optimal_draft.json the same drafts, for the future website
Run draft_history.py first; this reads the CSVs it saves.

    uv run scripts/optimal_draft.py
"""

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp

from fftools.league import FLEX_POSITIONS, STARTERS, TEAMS
from fftools.spreadsheets import write_board_sheet
from fftools.storage import REPORTS_DIR, load_saved, records, save_for_site
from fftools.value import above_replacement

XLSX_PATH = REPORTS_DIR / "optimal_draft.xlsx"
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


def best_lineup_points(roster: pd.DataFrame) -> float:
    """Most points a legal lineup from this roster could have scored.

    Spots the roster can't fill (say, no kicker drafted) score zero.
    """
    total, leftovers = 0.0, []
    for pos, count in STARTERS.items():
        points = roster.loc[roster["position"] == pos, "season_points"]
        points = points.sort_values(ascending=False)
        total += points.iloc[:count].sum()
        if pos in FLEX_POSITIONS:
            leftovers += points.iloc[count:].tolist()
    return total + max(leftovers, default=0)


def perfect_draft(pool: pd.DataFrame, my_picks: list[int]) -> pd.DataFrame:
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
            keep.update(group.nlargest(n_picks, "season_points").index)
    pool = pool.loc[sorted(keep)].reset_index(drop=True)

    # Variables: [starts_0..starts_n, benched_0..benched_n], each 0 or 1.
    n = len(pool)
    value = np.concatenate(
        [pool["season_points"], BENCH_WEIGHT * pool["above_replacement"]]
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
    roster = pool[chosen[:n] | chosen[n:]].copy()
    roster["starter"] = chosen[:n][roster.index]
    # Take whoever would be gone soonest first; ties (undrafted) by points.
    roster = roster.sort_values(
        ["gone_after", "season_points"], ascending=[True, False]
    ).reset_index(drop=True)
    roster["overall_pick"] = my_picks
    roster["round"] = range(1, n_picks + 1)
    return roster


def solve_season(draft: pd.DataFrame, players: pd.DataFrame) -> pd.DataFrame:
    """Perfect drafts for all 12 slots in one season, one row per pick."""
    pool = players[players["position"].isin(STARTERS)].copy()
    taken_at = draft.set_index("player_id")["overall_pick"]
    pool["gone_after"] = pool["player_id"].map(taken_at).fillna(np.inf)
    pool["above_replacement"] = above_replacement(pool, players)

    frames = []
    for _, real in draft.groupby("team_name"):
        real = real.sort_values("overall_pick")
        roster = perfect_draft(pool, real["overall_pick"].tolist())
        slot = int(real["round_pick"].iloc[0])
        roster["slot"] = slot
        # team_name, owner and round_pick are what the board layout expects.
        roster["team_name"] = f"Slot {slot}"
        roster["owner"] = real["owner"].iloc[0]
        roster["round_pick"] = real["round_pick"].to_numpy()
        roster["perfect_points"] = best_lineup_points(roster)
        roster["real_points"] = best_lineup_points(real)
        frames.append(roster)
    return pd.concat(frames, ignore_index=True)


def for_site(perfect: pd.DataFrame) -> list[dict]:
    """Seasons, each with its 12 slots, each with its picks."""
    picks = perfect.rename(columns={"gone_after": "really_picked_at"})
    seasons = []
    for (season, over), drafts in picks.groupby(["season", "season_over"]):
        slots = drafts.drop_duplicates("slot").sort_values("slot")
        slots = records(slots[["slot", "owner", "perfect_points", "real_points"]])
        for slot in slots:
            roster = drafts[drafts["slot"] == slot["slot"]]
            slot["picks"] = records(
                roster[
                    [
                        "round",
                        "overall_pick",
                        "player",
                        "player_id",
                        "position",
                        "season_points",
                        "starter",
                        "really_picked_at",  # null if nobody drafted him
                    ]
                ]
            )
        seasons.append(
            {"season": int(season), "season_over": bool(over), "slots": slots}
        )
    return seasons


def main() -> None:
    history, all_players = load_saved()
    perfect = pd.concat(
        [
            solve_season(draft, all_players[all_players["season"] == year])
            for year, draft in history.groupby("season")
        ],
        ignore_index=True,
    )
    REPORTS_DIR.mkdir(exist_ok=True)
    with pd.ExcelWriter(XLSX_PATH, engine="openpyxl") as writer:
        for year, solved in perfect.groupby("season"):
            write_board_sheet(writer, year, solved)
    site_path = save_for_site("optimal_draft", for_site(perfect))

    print("=== Starting lineup points: perfect draft vs. what was really drafted ===")
    print("(averaged over the 12 slots; 'real' uses each team's best 9 drafted players)")
    teams = perfect.drop_duplicates(["season", "slot"])
    summary = teams.groupby("season")[["perfect_points", "real_points"]].mean()
    print(summary.round(0).astype(int).to_string())

    print("\n=== Perfect points by draft slot ===")
    by_slot = teams.pivot(index="slot", columns="season", values="perfect_points")
    print(by_slot.round(0).astype(int).to_string())

    print("\n=== Where the league really picked the perfect drafts' starters ===")
    print("(% of each position's starters, by the round they were really taken)")
    starters = perfect[perfect["starter"]]
    real_round = np.ceil(starters["gone_after"] / TEAMS)
    stage = pd.cut(
        real_round,
        [0, 2, 4, 6, 9, 14, np.inf],
        labels=["1-2", "3-4", "5-6", "7-9", "10-14", "undrafted"],
        include_lowest=True,
    )
    # pd.cut leaves infinity out of the last bin, so label those directly.
    stage = stage.where(np.isfinite(real_round), "undrafted")
    share = pd.crosstab(stage, starters["position"], normalize="columns")
    print((share * 100).round(0).astype(int).to_string())

    print("\n=== Players in the most perfect drafts (out of 12 slots) ===")
    common = (
        starters.groupby(["season", "player", "position", "season_points", "gone_after"])
        .size()
        .rename("slots")
        .reset_index()
        .sort_values(["season", "slots"], ascending=[True, False])
        .groupby("season")
        .head(5)
    )
    common["really_picked"] = [
        "undrafted" if np.isinf(pick) else f"pick {pick:.0f}"
        for pick in common["gone_after"]
    ]
    print(common.drop(columns="gone_after").to_string(index=False))

    print(f"\nFull boards: {XLSX_PATH}")
    print(f"For the website: {site_path}")


if __name__ == "__main__":
    main()
