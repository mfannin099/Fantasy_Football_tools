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

optimal_draft.py and draft_strategy.py read those CSVs, so run this first.

    uv run scripts/draft_history.py            # all seasons
    uv run scripts/draft_history.py 2026       # refresh just this season

Refreshing some seasons keeps the others already saved. Season points only
count the weeks our league played (no NFL week 18 since 2023).
"""

import sys

import pandas as pd
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from fftools.espn import all_players_df, connect, fantasy_season_points
from fftools.spreadsheets import write_board_sheet
from fftools.storage import (
    DATA_DIR,
    DRAFTS_CSV,
    PLAYERS_CSV,
    REPORTS_DIR,
    ROOT,
    keep_other_seasons,
)

XLSX_PATH = REPORTS_DIR / "draft_history.xlsx"


def owner_name(team) -> str | None:
    """'First Last' of the team's primary owner, or None if unknown."""
    if not team or not team.owners:
        return None
    owner = team.owners[0]
    name = f"{owner.get('firstName', '')} {owner.get('lastName', '')}".strip()
    return name or owner.get("displayName")


def season_players(league) -> dict:
    """Drafted players' details for that season, keyed by playerId.

    player_info() fetches every drafted player in one request, including
    players later dropped - that's where position and season points come from.
    """
    ids = [pick.playerId for pick in league.draft if pick.playerId]
    players = league.player_info(playerId=ids) if ids else []
    if not isinstance(players, list):
        players = [players] if players else []
    return {p.playerId: p for p in players if p}


def season_draft_df(league) -> pd.DataFrame:
    """One row per pick for the season `league` was connected to."""
    team_count = league.settings.team_count
    players = season_players(league)
    rows = []
    for pick in league.draft:
        player = players.get(pick.playerId)
        rows.append(
            {
                "season": league.year,
                "overall_pick": (pick.round_num - 1) * team_count + pick.round_pick,
                "round": pick.round_num,
                "round_pick": pick.round_pick,
                "player": pick.playerName,
                "position": player.position if player else None,
                "season_points": (
                    fantasy_season_points(player, league) if player else None
                ),
                "player_id": pick.playerId,
                "team_name": pick.team.team_name if pick.team else None,
                "owner": owner_name(pick.team),
                "keeper": pick.keeper_status,
                "bid_amount": pick.bid_amount,
            }
        )
    return pd.DataFrame(rows)


def write_workbook(history: pd.DataFrame) -> None:
    with pd.ExcelWriter(XLSX_PATH, engine="openpyxl") as writer:
        for season, season_df in history.groupby("season"):
            write_board_sheet(writer, season, season_df)
        write_all_picks_sheet(writer, history)


def write_all_picks_sheet(writer, history: pd.DataFrame) -> None:
    history.to_excel(writer, sheet_name="All picks", index=False)
    ws = writer.sheets["All picks"]
    ws.auto_filter.ref = ws.dimensions
    ws.freeze_panes = "A2"
    for col, name in enumerate(history.columns, start=1):
        longest = max(len(str(name)), history[name].astype(str).str.len().max())
        ws.column_dimensions[get_column_letter(col)].width = min(longest + 2, 30)
        ws.cell(row=1, column=col).font = Font(bold=True)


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
