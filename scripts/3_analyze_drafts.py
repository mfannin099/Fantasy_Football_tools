"""Step 3 of 8: grade every draft, redraft the league, and save it all as CSVs.

  output/3_draft_grades.csv  one row per team and season: its grades, and its
                             lineup points compared with its redraft
  output/3_draft_picks.csv   one row per pick: who the team took, and beside it
                             who should have gone there in a league-wide
                             hindsight redraft (fftools/optimal.py)

docs/data-dictionary.md explains every column. Needs step 1 first.

    uv run scripts/3_analyze_drafts.py    # a few seconds
"""

import sys

import pandas as pd

from fftools.grades import add_gains, grade_teams
from fftools.lineup import best_lineup
from fftools.optimal import optimal_drafts
from fftools.paths import (
    ADP_CSV,
    GRADES_CSV,
    LEAGUE_DRAFTS_CSV,
    OUTPUT_DIR,
    PICKS_CSV,
    PLAYER_POINTS_CSV,
)
from fftools.progress import step

TEAM = ["season", "team_name"]
PICK_COLUMNS = [
    "season",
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
    "value",
    "pick_value",
    "adp_gain",
    "result_gain",
    "optimal_pick",
    "optimal_position",
    "optimal_points",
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
    drafts: pd.DataFrame, player_points: pd.DataFrame, adp: pd.DataFrame
) -> pd.DataFrame:
    """Every real pick, with the optimal pick at that spot beside it."""
    picks = drafts.copy()
    picks["slot"] = picks.groupby(TEAM)["overall_pick"].transform("min")
    picks = picks.merge(
        adp[["season", "player_id", "adp", "adp_rank", "projected_points"]],
        on=["season", "player_id"],
        how="left",
    )
    picks["in_best_lineup"] = False
    for _, roster in picks.groupby(TEAM):
        picks.loc[roster.index, "in_best_lineup"] = best_lineup(roster)
    picks = add_gains(picks, player_points, adp)
    optimal = optimal_drafts(drafts, player_points)
    picks = picks.merge(optimal, on=[*TEAM, "overall_pick"], how="left")
    return picks.sort_values(["season", "overall_pick"])


def lineup_points(picks: pd.DataFrame) -> pd.DataFrame:
    """Best-lineup points of each team's real and optimal rosters."""
    rows = {}
    for team, roster in picks.groupby(TEAM):
        real = roster[roster["in_best_lineup"]]["actual_points"].sum()
        optimal = roster[["optimal_position", "optimal_points"]].set_axis(
            ["position", "actual_points"], axis=1
        )
        rows[team] = {
            "actual_lineup_points": real,
            "optimal_lineup_points": optimal["actual_points"][
                best_lineup(optimal)
            ].sum(),
        }
    return pd.DataFrame.from_dict(rows, orient="index").rename_axis(TEAM)


def all_grades(picks: pd.DataFrame, adp: pd.DataFrame) -> pd.DataFrame:
    """One row per team and season, best ADP grade first."""
    return (
        picks[[*TEAM, "owner", "slot"]]
        .drop_duplicates()
        .join(grade_teams(picks), on=TEAM)
        .join(lineup_points(picks), on=TEAM)
        .merge(adp[["season", "season_over"]].drop_duplicates(), on="season")
        .sort_values(["season", "adp_place"])
    )


@step(3, "Grading every draft")
def main() -> None:
    if not all(p.exists() for p in (LEAGUE_DRAFTS_CSV, PLAYER_POINTS_CSV, ADP_CSV)):
        sys.exit("No data yet - run `uv run scripts/1_get_data.py` first.")
    drafts = pd.read_csv(LEAGUE_DRAFTS_CSV)
    player_points = pd.read_csv(PLAYER_POINTS_CSV)
    adp = pd.read_csv(ADP_CSV)

    picks = all_picks(drafts, player_points, adp)
    grades = all_grades(picks, adp)

    shown = ["owner", "slot", "adp_grade", "adp_score", "result_grade", "result_score"]
    shown += ["actual_lineup_points", "optimal_lineup_points"]
    for (season, over), teams in grades.groupby(["season", "season_over"]):
        note = "" if over else " (season not over: results will change)"
        print(f"\n=== {season}{note} ===")
        print(teams[shown].to_string(index=False, float_format="{:g}".format))

    OUTPUT_DIR.mkdir(exist_ok=True)
    grades[GRADE_COLUMNS].round(2).to_csv(GRADES_CSV, index=False)
    picks[PICK_COLUMNS].round(2).to_csv(PICKS_CSV, index=False)
    print("\nSaved output/3_draft_grades.csv and output/3_draft_picks.csv")
    print("Next: uv run scripts/4_league_tendencies.py")


if __name__ == "__main__":
    main()
