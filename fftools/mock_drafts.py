"""The running list of finished mock drafts, one row each, to compare them.

`players` holds the whole team in draft order as a JSON array. To get lists back:

    pd.read_csv(paths.MOCK_DRAFTS_CSV, converters={"players": json.loads})
"""

import json
from datetime import datetime

import pandas as pd

from fftools import paths
from fftools.replay import Season

SAME_TEAM = ["owner", "season", "slot", "players"]


def mock_row(
    owner: str, season: int, slot: int, players: list[str], mock: Season, real: Season
) -> dict:
    """One mock draft and how its season went.

    `real` is the season played the same way with everyone's real draft.
    """
    games = mock.games[mock.games["owner"] == owner]
    regular = games[games["stage"] == "Regular season"]
    result = mock.table.loc[owner]
    ours = real.table.at[owner, "points"]
    return {
        "owner": owner,
        "season": season,
        "slot": slot,
        "players": json.dumps(players, ensure_ascii=False),
        # Apart, because Excel reads 9-5 as a date.
        "wins": result["wins"],
        "losses": result["losses"],
        "ties": result["ties"],
        "points_for": round(regular["points"].sum(), 2),
        "points_against": round(regular["opponent_points"].sum(), 2),
        "points_per_week": round(result["points"], 1),
        "fair_wins": round(result["fair_wins"], 1),
        "place": result["place"],
        "finish": result["finish"],
        "weeks_played": mock.starts["week"].max(),
        "real_draft_points_per_week": round(ours, 1),
        "vs_real_draft": round(result["points"] - ours, 1),
    }


def save_mock(row: dict, note: str, marked: int) -> int:
    """Add a mock to the file and return how many it holds.

    Saving the same team again replaces its row, so a new note or more weeks played
    don't count it twice.
    """
    row = {
        "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        **row,
        "picks_marked_by_hand": marked,
        "note": note.strip(),
    }
    table = pd.DataFrame([row])
    if paths.MOCK_DRAFTS_CSV.exists():
        old = pd.read_csv(paths.MOCK_DRAFTS_CSV)
        same = (old[SAME_TEAM] == [row[name] for name in SAME_TEAM]).all(axis=1)
        table = pd.concat([old[~same], table]) if (~same).any() else table
    paths.OUTPUT_DIR.mkdir(exist_ok=True)
    # The mark at the start tells Excel the file is UTF-8.
    table.to_csv(paths.MOCK_DRAFTS_CSV, index=False, encoding="utf-8-sig")
    return len(table)
