"""Step 2: grade every draft, find the optimal ones, and save it all as CSVs.

  output/draft_grades.csv  one row per team and season: its grades, and its
                           lineup points compared with its optimal draft
  output/draft_picks.csv   one row per pick, for both the actual drafts and the
                           optimal ones (see the `draft` column)

docs/draft-grades.md explains every column. Run get_data.py first.

    uv run scripts/analyze_drafts.py    # a few seconds
"""

import sys

import pandas as pd

from fftools.grades import add_gains, grade_teams
from fftools.lineup import best_lineup
from fftools.optimal import optimal_drafts
from fftools.storage import (
    DRAFTS_CSV,
    GRADES_CSV,
    MARKET_CSV,
    OUTPUT_DIR,
    PICKS_CSV,
    PLAYERS_CSV,
)

TEAM = ["season", "team_name"]
PICK_COLUMNS = [
    "season",
    "draft",
    "owner",
    "team_name",
    "slot",
    "round",
    "overall_pick",
    "player",
    "position",
    "adp",
    "adp_rank",
    "projected_points",
    "actual_points",
    "in_best_lineup",
    "adp_gain",
    "result_gain",
]
GRADE_COLUMNS = [
    "season",
    "season_over",
    "owner",
    "team_name",
    "slot",
    "adp_grade",
    "adp_score",
    "adp_place",
    "result_grade",
    "result_score",
    "result_place",
    "actual_lineup_points",
    "optimal_lineup_points",
]


def all_picks(
    history: pd.DataFrame, all_players: pd.DataFrame, market: pd.DataFrame
) -> pd.DataFrame:
    """Every pick of the actual and the optimal drafts."""
    optimal = optimal_drafts(history, all_players)
    picks = pd.concat(
        [history.assign(draft="actual"), optimal.assign(draft="optimal")],
        ignore_index=True,
    )
    picks["slot"] = picks.groupby(TEAM)["overall_pick"].transform("min")
    picks = picks.merge(
        market[["season", "player_id", "adp", "adp_rank", "projected_points"]],
        on=["season", "player_id"],
        how="left",
    )
    picks["in_best_lineup"] = False
    for _, roster in picks.groupby(["draft", *TEAM]):
        picks.loc[roster.index, "in_best_lineup"] = best_lineup(roster)
    return add_gains(picks, all_players, market)


def all_grades(picks: pd.DataFrame, market: pd.DataFrame) -> pd.DataFrame:
    """One row per team and season, best ADP grade first."""
    actual = picks[picks["draft"] == "actual"]
    lineups = picks[picks["in_best_lineup"]].pivot_table(
        index=TEAM, columns="draft", values="actual_points", aggfunc="sum"
    )
    return (
        actual[[*TEAM, "owner", "slot"]]
        .drop_duplicates()
        .join(grade_teams(actual), on=TEAM)
        .join(lineups.add_suffix("_lineup_points"), on=TEAM)
        .merge(market[["season", "season_over"]].drop_duplicates(), on="season")
        .sort_values(["season", "adp_place"])
    )


def main() -> None:
    if not all(path.exists() for path in (DRAFTS_CSV, PLAYERS_CSV, MARKET_CSV)):
        sys.exit("No data yet - run `uv run scripts/get_data.py` first.")
    history = pd.read_csv(DRAFTS_CSV)
    all_players = pd.read_csv(PLAYERS_CSV)
    market = pd.read_csv(MARKET_CSV)

    picks = all_picks(history, all_players, market)
    grades = all_grades(picks, market)

    shown = ["owner", "slot", "adp_grade", "adp_score", "result_grade", "result_score"]
    shown += ["actual_lineup_points", "optimal_lineup_points"]
    for (season, over), teams in grades.groupby(["season", "season_over"]):
        note = "" if over else " (season not over: results will change)"
        print(f"\n=== {season}{note} ===")
        print(teams[shown].to_string(index=False, float_format="{:g}".format))

    OUTPUT_DIR.mkdir(exist_ok=True)
    grades[GRADE_COLUMNS].round(2).to_csv(GRADES_CSV, index=False)
    picks[PICK_COLUMNS].round(2).to_csv(PICKS_CSV, index=False)
    print(f"\nSaved {GRADES_CSV}\nSaved {PICKS_CSV}")


if __name__ == "__main__":
    main()
