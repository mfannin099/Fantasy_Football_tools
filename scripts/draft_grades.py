"""Grade every team's draft, every season: 1-10 and A-F.

Each team gets two grades, compared with the other teams that year:
  ADP grade      did they get players later than average draft position (ADP)?
  results grade  did those players then do better than the picks normally return?

fftools/grades.py explains how both are worked out. For a season still being
played, the ADP grade is final but the results grade can change.

Output:
  reports/draft_grades.xlsx     grades by season, plus every pick
  site_data/draft_grades.json   the same, for the future website
Run draft_history.py and get_draft_data.py first; this reads what they save.

    uv run scripts/draft_grades.py
"""

import sys

import pandas as pd
from openpyxl.styles import PatternFill

from fftools.grades import grade_picks, grade_teams
from fftools.league import MY_NAME
from fftools.spreadsheets import write_table_sheet
from fftools.storage import (
    REPORTS_DIR,
    load_market,
    load_saved,
    records,
    save_for_site,
)

XLSX_PATH = REPORTS_DIR / "draft_grades.xlsx"
GRADE_COLORS = {
    "A": "63BE7B",
    "B": "B1D580",
    "C": "FFEB84",
    "D": "FBAA77",
    "F": "F8696B",
}
PICK_COLUMNS = [
    "round",
    "overall_pick",
    "player",
    "player_id",
    "position",
    "adp",
    "has_adp",
    "adp_rank",
    "picks_after_adp",
    "adp_gain",
    "season_points",
    "value",
    "result_gain",
]


def add_best_and_worst(teams: pd.DataFrame, picks: pd.DataFrame) -> pd.DataFrame:
    """Name each team's biggest bargain and biggest reach against ADP."""
    by_team = picks.groupby(["season", "team_name"])["adp_gain"]
    for column, rows in [
        ("biggest_bargain", by_team.idxmax()),
        ("biggest_reach", by_team.idxmin()),
    ]:
        names = [
            f"{pick.player} (pick {pick.overall_pick}, ADP "
            f"{pick.adp_rank if pick.has_adp else 'unlisted'})"
            for pick in picks.loc[rows].itertuples()
        ]
        teams = teams.join(
            pd.Series(names, index=rows.index, name=column),
            on=["season", "team_name"],
        )
    return teams


def write_workbook(teams: pd.DataFrame, picks: pd.DataFrame) -> None:
    with pd.ExcelWriter(XLSX_PATH, engine="openpyxl") as writer:
        write_table_sheet(writer, "Grades", teams.round(1))
        for year, season in teams.groupby("season"):
            write_table_sheet(writer, str(year), season.round(1))
        shown = ["season", "owner", "team_name", *PICK_COLUMNS]
        write_table_sheet(writer, "Every pick", picks[shown].round(1))
        for sheet in writer.sheets.values():
            for column in sheet.iter_cols(min_row=1):
                if column[0].value in {"adp_grade", "result_grade"}:
                    for cell in column[1:]:
                        cell.fill = PatternFill("solid", fgColor=GRADE_COLORS[cell.value])


def for_site(
    teams: pd.DataFrame, picks: pd.DataFrame, over: dict[int, bool]
) -> list[dict]:
    """Seasons, each with its teams in grade order, each with its picks."""
    rosters = picks.groupby(["season", "team_name"])
    seasons = []
    for year, season in teams.groupby("season"):
        rows = records(season.drop(columns="season"))
        for row in rows:
            roster = rosters.get_group((year, row["team_name"]))
            row["picks"] = records(roster[PICK_COLUMNS])
        seasons.append(
            {"season": int(year), "season_over": bool(over[year]), "teams": rows}
        )
    return seasons


def main() -> None:
    history, all_players = load_saved()
    market = load_market()
    drafted = set(history["season"])
    missing = sorted(drafted - set(market.dropna(subset=["adp"])["season"]))
    if missing:
        sys.exit(f"No ADP for {missing} - run `uv run scripts/get_draft_data.py` first.")

    picks = grade_picks(history, all_players, market)
    teams = add_best_and_worst(grade_teams(picks), picks)
    over = all_players.groupby("season")["season_over"].first().to_dict()

    for year, season in teams.groupby("season"):
        note = "" if over[year] else " (season still going: results will change)"
        print(f"\n=== {year} draft grades{note} ===")
        table = pd.DataFrame(
            {
                "owner": season["owner"],
                "slot": season["slot"],
                "ADP": season["adp_grade"],
                "score": season["adp_score"],
                "results": season["result_grade"],
                "results score": season["result_score"],
                "biggest bargain": season["biggest_bargain"],
            }
        )
        print(table.to_string(index=False))

    print("\n=== Average over every season ===")
    average = teams.groupby("owner").agg(
        drafts=("season", "size"),
        adp_score=("adp_score", "mean"),
        results_score=("result_score", "mean"),
    )
    print(average.sort_values("adp_score", ascending=False).round(1).to_string())

    print(f"\n=== {MY_NAME} ===")
    mine = teams[teams["owner"] == MY_NAME]
    columns = ["season", "slot", "adp_grade", "adp_score", "adp_rank"]
    columns += ["result_grade", "result_score", "result_rank", "biggest_reach"]
    print(mine[columns].to_string(index=False))

    REPORTS_DIR.mkdir(exist_ok=True)
    write_workbook(teams, picks)
    site_path = save_for_site("draft_grades", for_site(teams, picks, over))
    print(f"\nSaved {XLSX_PATH}")
    print(f"For the website: {site_path}")


if __name__ == "__main__":
    main()
