"""The running lists of finished mock drafts and of draft plans, one row each.

`players` holds the whole team, or everyone on the plan, in draft order as a JSON array. To get lists back:

    pd.read_csv(paths.MOCK_DRAFTS_CSV, converters={"players": json.loads})
"""

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from fftools import paths
from fftools.draft import POSITIONS, ROUNDS, lineup_spots, team_picks
from fftools.replay import Season

ROUND_COLUMNS = [f"round_{n}" for n in range(1, ROUNDS + 1)]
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
    row = {**row, "picks_marked_by_hand": marked}
    # Blank for a season that hasn't been played, so whole numbers need Int64.
    whole = dict.fromkeys(WHOLE_NUMBERS, "Int64")
    return _add_row(paths.MOCK_DRAFTS_CSV, row, note, SAME_TEAM, COLUMNS, whole)


SAME_PLAN = ["owner", "season", "slot", "players", *ROUND_COLUMNS]
PLAN_COLUMNS = [
    *["saved_at", "owner", "season", "slot", "note", "players"],
    *ROUND_COLUMNS,
]


def plan_row(
    owner: str, season: int, slot: int, wants: list[tuple[list[str], list[str]]]
) -> dict:
    """One draft plan: everyone on it, and what you want in each round.

    `wants` has the positions and the players, favorite first, for each round.
    """
    everyone = dict.fromkeys(name for _, players in wants for name in players)
    rounds = [
        ": ".join(filter(None, [" or ".join(positions), ", ".join(players)]))
        for positions, players in wants
    ]
    return {
        "owner": owner,
        "season": season,
        "slot": slot,
        "players": json.dumps(list(everyone), ensure_ascii=False),
        # Drafts before 2024 were a round shorter.
        **dict.fromkeys(ROUND_COLUMNS, ""),
        **dict(zip(ROUND_COLUMNS, rounds)),
    }


def save_plan(row: dict, note: str) -> int:
    """Add a plan to the file and return how many it holds."""
    return _add_row(paths.DRAFT_PLANS_CSV, row, note, SAME_PLAN, PLAN_COLUMNS, {})


def _add_row(
    file: Path, row: dict, note: str, same: list[str], columns: list[str], types: dict
) -> int:
    """Add a row to a file, in place of one with the same `same` columns."""
    row = {
        **row,
        "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "note": note.strip() or None,
    }
    rows = [row]
    if file.exists():
        old = pd.read_csv(file)
        match = old[same].astype(object).fillna("") == [row[name] for name in same]
        rows = [*old[~match.all(axis=1)].to_dict("records"), row]
    table = pd.DataFrame(rows, columns=columns).astype(types)
    paths.OUTPUT_DIR.mkdir(exist_ok=True)
    # The mark at the start tells Excel the file is UTF-8.
    table.to_csv(file, index=False, encoding="utf-8-sig")
    return len(table)
