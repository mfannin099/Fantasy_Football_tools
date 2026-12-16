"""Pull every draft this league has had, from the first season to the current one.

ESPN treats each season as its own League object, so this connects once per
year and reads `league.draft` from each. Which years exist comes from ESPN
itself (`league.previousSeasons` on the current season) rather than being
hard-coded, so next season gets picked up automatically.

Team names change year to year, so each pick also carries the owner's name -
that's the stable key for comparing one manager's drafts across seasons.

Output:
  reports/draft_history.xlsx  - one draft-board sheet per season (color-coded
                                by position) plus a filterable "All picks"
                                sheet. Open it in Excel or Numbers.
  data/draft_history.csv      - every pick, for the other scripts
  data/all_players.csv        - season points for every NFL player, drafted or
                                not, for the other scripts

The other looking-back scripts read those CSVs, so run this first.

    uv run scripts/draft_history.py            # all seasons
    uv run scripts/draft_history.py 2026       # refresh just this season

Refreshing some seasons keeps the others already saved. Season points only
count the weeks our league played (no NFL week 18 since 2023).
"""

import sys

import pandas as pd

from fftools.espn import all_players_df, connect, season_draft_df
from fftools.spreadsheets import write_board_sheet, write_table_sheet
from fftools.storage import (
    DATA_DIR,
    DRAFTS_CSV,
    PLAYERS_CSV,
    REPORTS_DIR,
    ROOT,
    keep_other_seasons,
)

XLSX_PATH = REPORTS_DIR / "draft_history.xlsx"


def write_workbook(history: pd.DataFrame) -> None:
    with pd.ExcelWriter(XLSX_PATH, engine="openpyxl") as writer:
        for season, season_df in history.groupby("season"):
            write_board_sheet(writer, season, season_df)
        write_table_sheet(writer, "All picks", history)


def main(requested_years: list[int]) -> None:
    current = connect()
    all_years = sorted([*current.previousSeasons, current.year])
    print(f"{current.settings.name}: ESPN has seasons {all_years}")

    years = requested_years or all_years
    missing = set(years) - set(all_years)
    if missing:
        print(f"  Skipping {sorted(missing)} - not seasons of this league")
        years = [y for y in years if y in all_years]

    frames = []
    player_frames = []
    for year in years:
        # Reuse the connection we already have for the current season.
        league = current if year == current.year else connect(year)
        df = season_draft_df(league)
        if df.empty:
            print(f"  {year}: no draft recorded")
            continue
        unnamed = (df["player"] == "").sum()
        note = f" ({unnamed} picks with no player name)" if unnamed else ""
        print(f"  {year}: {len(df)} picks, {df['round'].max()} rounds{note}")
        frames.append(df)
        player_frames.append(all_players_df(league))

    if not frames:
        print("No drafts found.")
        return

    history = keep_other_seasons(pd.concat(frames, ignore_index=True), DRAFTS_CSV)
    history = history.sort_values(["season", "overall_pick"])
    players = keep_other_seasons(
        pd.concat(player_frames, ignore_index=True), PLAYERS_CSV
    ).sort_values("season", kind="stable")

    DATA_DIR.mkdir(exist_ok=True)
    REPORTS_DIR.mkdir(exist_ok=True)
    history.to_csv(DRAFTS_CSV, index=False)
    write_workbook(history)
    players.to_csv(PLAYERS_CSV, index=False)
    saved_years = sorted(int(year) for year in history["season"].unique())
    print(f"\nSaved {len(history)} picks, seasons {saved_years}, to:")
    for path in (DRAFTS_CSV, XLSX_PATH, PLAYERS_CSV):
        print(f"  {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main([int(arg) for arg in sys.argv[1:]])
