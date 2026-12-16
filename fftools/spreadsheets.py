"""Spreadsheet layouts shared by the scripts."""

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

# Light fills so the black player names stay readable.
POSITION_COLORS = {
    "QB": "F8C8DC",
    "RB": "C6EFCE",
    "WR": "BDD7EE",
    "TE": "FCE4C4",
    "K": "E7E6E6",
    "D/ST": "D9D2E9",
}


def draft_board(season_df: pd.DataFrame) -> pd.DataFrame:
    """Rounds down the side, teams across the top in first-round order.

    Each team stays in its own column, so the snake shows up the way it does
    on ESPN's board: round 2 reads right to left.
    """
    first_round = season_df[season_df["round"] == 1].sort_values("round_pick")
    team_order = first_round["team_name"].tolist()
    board = season_df.pivot(index="round", columns="team_name", values="player")
    return board[team_order]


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


def write_table_sheet(writer, name: str, table: pd.DataFrame) -> None:
    """A plain table with filters, a frozen header and columns that fit."""
    table.to_excel(writer, sheet_name=name, index=False)
    ws = writer.sheets[name]
    ws.auto_filter.ref = ws.dimensions
    ws.freeze_panes = "A2"
    for col, heading in enumerate(table.columns, start=1):
        longest = max(len(str(heading)), table[heading].astype(str).str.len().max())
        ws.column_dimensions[get_column_letter(col)].width = min(longest + 2, 30)
        ws.cell(row=1, column=col).font = Font(bold=True)
