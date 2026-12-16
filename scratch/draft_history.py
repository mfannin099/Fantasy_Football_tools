"""Pull every draft this league has had, from the first season to the current one.

ESPN treats each season as its own League object, so this connects once per
year and reads `league.draft` from each. Which years exist comes from ESPN
itself (`league.previousSeasons` on the current season) rather than being
hard-coded, so next season gets picked up automatically.

Team names change year to year, so each pick also carries the owner's name -
that's the stable key for comparing one manager's drafts across seasons.

Output, in scratch/output/:
  draft_history.csv   - every pick, for loading into pandas later
  draft_history.xlsx  - the same data to browse: one draft-board sheet per
                        season (color-coded by position) plus a filterable
                        "All picks" sheet. Open it in Excel or Numbers.
  all_players.csv     - season points for every NFL player, drafted or not.
                        optimal_draft.py and draft_strategy.py read this and
                        draft_history.csv, so run this script first.

    uv run scratch/draft_history.py            # all seasons
    uv run scratch/draft_history.py 2026       # refresh just this season

Refreshing some seasons keeps the others already saved. Season points only
count the weeks our league played (no NFL week 18 since 2023).
"""

import sys
from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import all_players_df, connect, fantasy_season_points

OUTPUT_DIR = Path(__file__).resolve().parent / "output"
CSV_PATH = OUTPUT_DIR / "draft_history.csv"
XLSX_PATH = OUTPUT_DIR / "draft_history.xlsx"
PLAYERS_PATH = OUTPUT_DIR / "all_players.csv"

# Light fills so the black player names stay readable.
POSITION_COLORS = {
    "QB": "F8C8DC",
    "RB": "C6EFCE",
    "WR": "BDD7EE",
    "TE": "FCE4C4",
    "K": "E7E6E6",
    "D/ST": "D9D2E9",
}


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


def draft_board(season_df: pd.DataFrame) -> pd.DataFrame:
    """Rounds down the side, teams across the top in first-round order.

    Each team stays in its own column, so the snake shows up the way it does
    on ESPN's board: round 2 reads right to left.
    """
    first_round = season_df[season_df["round"] == 1].sort_values("round_pick")
    team_order = first_round["team_name"].tolist()
    board = season_df.pivot(index="round", columns="team_name", values="player")
    return board[team_order]


def write_workbook(history: pd.DataFrame) -> None:
    with pd.ExcelWriter(XLSX_PATH, engine="openpyxl") as writer:
        for season, season_df in history.groupby("season"):
            write_board_sheet(writer, season, season_df)
        write_all_picks_sheet(writer, history)


def write_board_sheet(writer, season: int, season_df: pd.DataFrame) -> None:
    board = draft_board(season_df)
    sheet_name = str(season)
    # Leave rows 1-2 for our own headers (owner, team name).
    board.to_excel(writer, sheet_name=sheet_name, startrow=2, header=False)
    ws = writer.sheets[sheet_name]

    owners = season_df.drop_duplicates("team_name").set_index("team_name")["owner"]
    position_of = season_df.set_index(["round", "team_name"])["position"]
    points_of = season_df.set_index(["round", "team_name"])["season_points"]

    bold = Font(bold=True)
    wrap = Alignment(wrap_text=True, vertical="center", horizontal="center")
    ws.cell(row=1, column=1, value="Owner").font = bold
    ws.cell(row=2, column=1, value="Round").font = bold
    for col, team in enumerate(board.columns, start=2):
        ws.cell(row=1, column=col, value=owners[team]).font = bold
        ws.cell(row=2, column=col, value=team).alignment = wrap
        ws.column_dimensions[get_column_letter(col)].width = 20
    ws.column_dimensions["A"].width = 8

    for row, rnd in enumerate(board.index, start=3):
        ws.row_dimensions[row].height = 32
        ws.cell(row=row, column=1).alignment = Alignment(horizontal="center")
        for col, team in enumerate(board.columns, start=2):
            cell = ws.cell(row=row, column=col)
            position = position_of.get((rnd, team))
            points = points_of.get((rnd, team))
            if cell.value and position:
                cell.value = f"{cell.value}\n{position} - {points:g} pts"
            cell.alignment = wrap
            if position in POSITION_COLORS:
                cell.fill = PatternFill("solid", fgColor=POSITION_COLORS[position])

    ws.freeze_panes = "B3"


def write_all_picks_sheet(writer, history: pd.DataFrame) -> None:
    history.to_excel(writer, sheet_name="All picks", index=False)
    ws = writer.sheets["All picks"]
    ws.auto_filter.ref = ws.dimensions
    ws.freeze_panes = "A2"
    for col, name in enumerate(history.columns, start=1):
        longest = max(len(str(name)), history[name].astype(str).str.len().max())
        ws.column_dimensions[get_column_letter(col)].width = min(longest + 2, 30)
        ws.cell(row=1, column=col).font = Font(bold=True)


def keep_other_seasons(new: pd.DataFrame, path: Path) -> pd.DataFrame:
    """Add the seasons already saved at `path` that `new` doesn't replace."""
    if not path.exists():
        return new
    saved = pd.read_csv(path)
    others = saved[~saved["season"].isin(new["season"])]
    return pd.concat([others, new], ignore_index=True) if len(others) else new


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

    history = keep_other_seasons(pd.concat(frames, ignore_index=True), CSV_PATH)
    history = history.sort_values(["season", "overall_pick"])
    players = keep_other_seasons(
        pd.concat(player_frames, ignore_index=True), PLAYERS_PATH
    ).sort_values("season", kind="stable")

    OUTPUT_DIR.mkdir(exist_ok=True)
    history.to_csv(CSV_PATH, index=False)
    write_workbook(history)
    players.to_csv(PLAYERS_PATH, index=False)
    saved_years = sorted(int(year) for year in history["season"].unique())
    print(f"\nSaved {len(history)} picks, seasons {saved_years}, to:")
    for path in (CSV_PATH, XLSX_PATH, PLAYERS_PATH):
        print(f"  {path.relative_to(Path.cwd())}")


if __name__ == "__main__":
    main([int(arg) for arg in sys.argv[1:]])
