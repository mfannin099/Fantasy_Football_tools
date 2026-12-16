"""Would the draft planner have beaten our real drafts? Replay them and see.

For each season and slot, the planner drafts against the real picks the other
11 teams made, knowing only that season's ADP and projections and how earlier
seasons turned out. If it takes someone a team really picked, that team takes
the best player left by ADP instead.

It's compared with two drafts from the same slot:
  real      what that team really drafted
  ADP list  always taking the best player left by ADP, while making sure to
            fill a legal lineup. A planner that can't beat this adds nothing.

Every draft is scored the same way: points from its best QB, 2 RB, 2 WR, TE
and FLEX over the season, where anyone worse than a free waiver pickup counts
as that pickup. Kickers and defenses are left out.

    uv run scripts/test_draft_planner.py    # about a minute
"""

from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from fftools.advisor import advise, best_by_adp
from fftools.forecast import POSITIONS, Forecast, waiver_points
from fftools.simulate import LATE_PICKS, DraftSimulator, lineup_points, snake_picks
from fftools.storage import MARKET_CSV, REPORTS_DIR, load_saved
from fftools.value import TEAMS

MY_NAME = "Matt Fannin"
XLSX_PATH = REPORTS_DIR / "draft_planner_test.xlsx"


def season_score(positions, points, waivers) -> float:
    roster = {
        p: np.array([[pts for pos, pts in zip(positions, points) if pos == p]])
        for p in POSITIONS
    }
    return float(lineup_points(roster, waivers)[0])


def planner_choice(simulator, taken, mine, pick, my_picks) -> int:
    return advise(simulator, taken, mine, pick, my_picks).pick


def adp_choice(simulator, taken, mine, pick, my_picks) -> int:
    picks_left = sum(p >= pick for p in my_picks)
    return best_by_adp(simulator.players, taken, mine, picks_left)


def replay(choose, simulator, real_order, my_picks) -> list[int]:
    """Draft from one slot against the real picks. `real_order` is the player
    really taken at each overall pick (-1 for a kicker, defense or unknown)."""
    taken, mine = set(), []
    by_adp = simulator.players["adp"].sort_values().index.tolist()
    for pick, real_player in enumerate(real_order, start=1):
        if pick in my_picks:
            player = choose(simulator, taken, mine, pick, my_picks)
            mine.append(player)
        elif real_player < 0:
            continue
        elif real_player in taken:
            player = next(i for i in by_adp if i not in taken)
        else:
            player = real_player
        taken.add(player)
    return mine


def test_season(year: int) -> list[dict]:
    history, _ = load_saved()
    market = pd.read_csv(MARKET_CSV)
    draft = history[history["season"] == year].sort_values("overall_pick")
    season = market[market["season"] == year]
    forecast = Forecast(market[market["season"] < year])
    players = forecast.add_expected(season)
    waivers = waiver_points(season)
    rounds = int(draft["round"].max())
    simulator = DraftSimulator(players, forecast, rounds)

    index_of = {pid: i for i, pid in enumerate(players["player_id"])}
    real_order = [index_of.get(pid, -1) for pid in draft["player_id"]]
    points_of = season.set_index("player_id")["points"]

    rows = []
    for slot in range(1, TEAMS + 1):
        my_picks = snake_picks(slot, rounds)[: rounds - LATE_PICKS]
        owner = draft.loc[draft["overall_pick"] == slot, "owner"].iloc[0]
        real = draft[(draft["owner"] == owner) & draft["position"].isin(POSITIONS)]
        row = {
            "season": year,
            "slot": slot,
            "owner": owner,
            "real": season_score(
                real["position"],
                real["player_id"].map(points_of).fillna(0),
                waivers,
            ),
        }
        for name, choose in [("planner", planner_choice), ("ADP list", adp_choice)]:
            mine = replay(choose, simulator, real_order, my_picks)
            picked = players.loc[mine]
            row[name] = season_score(picked["position"], picked["points"], waivers)
            row[f"{name} picks"] = ", ".join(
                f"{p} {n}" for p, n in zip(picked["position"], picked["player"])
            )
        rows.append(row)
    return rows


def main() -> None:
    if not MARKET_CSV.exists():
        raise SystemExit("No data yet - run `uv run scripts/get_draft_data.py` first.")
    history, _ = load_saved()
    years = sorted(int(y) for y in history["season"].unique())
    with ProcessPoolExecutor() as pool:
        results = pd.DataFrame(
            [row for rows in pool.map(test_season, years) for row in rows]
        )

    methods = ["planner", "ADP list", "real"]
    print("=== Lineup points, averaged over the 12 slots ===")
    by_season = results.groupby("season")[methods].mean()
    by_season.loc["average"] = by_season.mean()
    print(by_season.round(0).astype(int).to_string())

    print("\n=== How often the planner did better, out of 12 slots ===")
    wins = pd.DataFrame(
        {
            f"beat {other}": results["planner"] > results[other]
            for other in ["ADP list", "real"]
        }
    )
    print(wins.groupby(results["season"]).sum().to_string())

    print(f"\n=== From {MY_NAME}'s real slots ===")
    mine = results[results["owner"] == MY_NAME]
    print(mine[["season", "slot", *methods]].round(0).to_string(index=False))
    print(mine[methods].mean().round(0).to_string())

    REPORTS_DIR.mkdir(exist_ok=True)
    results.round(1).to_excel(XLSX_PATH, index=False)
    print(f"\nEvery replayed draft: {XLSX_PATH}")


if __name__ == "__main__":
    main()
