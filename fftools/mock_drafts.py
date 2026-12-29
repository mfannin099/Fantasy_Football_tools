"""The running list of finished mock drafts, one row each, to compare them.

`players` holds the whole team in draft order as a JSON array. To get lists back:

    pd.read_csv(paths.MOCK_DRAFTS_CSV, converters={"players": json.loads})
"""

import json
from datetime import datetime

import pandas as pd

from fftools import paths
from fftools.draft import POSITIONS, lineup_spots, team_picks
from fftools.replay import Season

SAME_TEAM = ["owner", "season", "slot", "players"]
WHOLE_NUMBERS = [
    *["expected_extra_points", "expected_place"],
    *["wins", "losses", "ties", "place", "weeks_played"],
]


def lineup_values(
    full: list[str], players: pd.DataFrame, rounds: int
) -> dict[int, float]:
    """The extra points to expect from each draft slot's best starters.

    Goes by what players at the same cost have returned, so it can be worked out
    before a season is played. Kickers and defenses have no value and don't count.
    """
    known = players.set_index("label", drop=False)
    values = {}
    for slot, picks in enumerate(team_picks(rounds), start=1):
        team = [full[n - 1] for n in picks if n <= len(full) and full[n - 1]]
        team = known.loc[[label for label in team if label in known.index]]
        # By label: two players can share a name.
        team = team[team["position"].isin(POSITIONS)].assign(player=team["label"])
        team = team.sort_values("value_avg", ascending=False)
        starters = [name for spot, name in lineup_spots(team) if spot != "Bench"]
        value = team.set_index("label")["value_avg"].reindex(
            [name for name in starters if name]
        )
        values[slot] = float(value.sum())
    return values


def mock_row(
    owner: str, season: int, slot: int, players: list[str], values: dict[int, float]
) -> dict:
    """One mock draft: the team, and what to expect from it."""
    return {
        "owner": owner,
        "season": season,
        "slot": slot,
        "players": json.dumps(players, ensure_ascii=False),
        "expected_extra_points": round(values[slot]),
        "expected_place": 1 + sum(value > values[slot] for value in values.values()),
    }


def season_columns(owner: str, mock: Season, real: Season) -> dict:
    """How a mock's season went, once it's been played.

    `real` is the season played the same way with everyone's real draft.
    """
    games = mock.games[mock.games["owner"] == owner]
    regular = games[games["stage"] == "Regular season"]
    result = mock.table.loc[owner]
    ours = real.table.at[owner, "points"]
    return {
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


COLUMNS = [
    *["saved_at", "owner", "season", "slot", "note", "players"],
    *["expected_extra_points", "expected_place"],
    *["wins", "losses", "ties", "points_for", "points_against", "points_per_week"],
    *["fair_wins", "place", "finish", "weeks_played"],
    *["real_draft_points_per_week", "vs_real_draft", "picks_marked_by_hand"],
]


def save_mock(row: dict, note: str, marked: int) -> int:
    """Add a mock to the file and return how many it holds.

    Saving the same team again replaces its row, so a new note or more weeks played
    don't count it twice.
    """
    row = {
        **row,
        "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "picks_marked_by_hand": marked,
        "note": note.strip() or None,
    }
    rows = [row]
    if paths.MOCK_DRAFTS_CSV.exists():
        old = pd.read_csv(paths.MOCK_DRAFTS_CSV)
        same = (old[SAME_TEAM] == [row[name] for name in SAME_TEAM]).all(axis=1)
        rows = [*old[~same].to_dict("records"), row]
    # Blank for a season that hasn't been played, so whole numbers need Int64.
    table = pd.DataFrame(rows, columns=COLUMNS).astype(
        dict.fromkeys(WHOLE_NUMBERS, "Int64")
    )
    paths.OUTPUT_DIR.mkdir(exist_ok=True)
    # The mark at the start tells Excel the file is UTF-8.
    table.to_csv(paths.MOCK_DRAFTS_CSV, index=False, encoding="utf-8-sig")
    return len(table)
