"""What after_draft.py must get right: who was traded, and parts that add up."""

import pandas as pd
import pytest

from fftools.after_draft import (
    pickups_and_drops,
    roster_changes,
    split_season,
    trade_table,
)
from fftools.lineup import STARTERS

ME, OTHER, THIRD = "Matt Fannin", "Owner B", "Owner C"
NO_MOVES = pd.DataFrame(columns=["week", "owner", "move", "player_id"])


def drafted(teams: dict[str, list[int]]) -> pd.DataFrame:
    rows = [(player, owner) for owner, ids in teams.items() for player in ids]
    return pd.DataFrame(rows, columns=["player_id", "owner"])


def rostered(weeks: list[dict[str, list[int]]]) -> pd.DataFrame:
    rows = [
        (week, owner, player, "bench", 0.0)
        for week, teams in enumerate(weeks, start=1)
        for owner, ids in teams.items()
        for player in ids
    ]
    return pd.DataFrame(rows, columns=["week", "owner", "player_id", "slot", "points"])


def added(week: int, owner: str, player: int) -> pd.DataFrame:
    return pd.DataFrame(
        [(week, owner, "add", player)], columns=["week", "owner", "move", "player_id"]
    )


def how(changes: pd.DataFrame) -> dict[int, str]:
    return dict(zip(changes["player_id"], changes["how"]))


def test_a_swap_is_a_trade():
    start = {ME: [1], OTHER: [2]}
    changes = roster_changes(
        rostered([start, {ME: [2], OTHER: [1]}]), NO_MOVES, drafted(start)
    )
    assert how(changes) == {1: "trade", 2: "trade"}


def test_a_three_team_trade_is_a_trade():
    start = {ME: [1], OTHER: [2], THIRD: [3]}
    after = {ME: [3], OTHER: [1], THIRD: [2]}
    changes = roster_changes(rostered([start, after]), NO_MOVES, drafted(start))
    assert set(how(changes).values()) == {"trade"}


@pytest.mark.parametrize("filed", [1, 2])
def test_a_player_dropped_and_claimed_is_a_pickup(filed):
    start = {ME: [1], OTHER: [2]}
    changes = roster_changes(
        rostered([start, {ME: [], OTHER: [1, 2]}]),
        added(filed, OTHER, 1),
        drafted(start),
    )
    assert how(changes) == {1: "pickup"}


def test_leaving_every_roster_is_a_drop():
    start = {ME: [1, 2]}
    changes = roster_changes(rostered([start, {ME: [1]}]), NO_MOVES, drafted(start))
    assert how(changes) == {2: "drop"}


@pytest.fixture
def season():
    """Two weeks, two full teams, and one trade before week 2.

    Matt gives RB 2, who scores 10, for RB 102, who scores 30. In week 2 he also picks
    up kicker 201 for kicker 9, and starts his 5-point bench WR over a 10-point one.
    """
    spots = [spot for spot, count in STARTERS.items() for _ in range(count)]
    spots += ["WR", "WR"]  # the flex, then the bench
    players = {}
    for first in (1, 101):
        for n, position in enumerate(spots):
            players[first + n] = position
    ids = list(players)
    mine, theirs = ids[: len(spots)], ids[len(spots) :]
    kicker = next(p for p in mine if players[p] == "K")
    players[201] = "K"
    rb, their_rb = 2, 102
    assert players[rb] == players[their_rb] == "RB"
    bench = mine[-1]
    points = {p: 10.0 for p in players} | {their_rb: 30.0, bench: 5.0, 201: 12.0}
    projected = {p: 10.0 for p in players} | {bench: 1.0, theirs[-1]: 1.0}
    weekly = pd.DataFrame(
        [
            (week, p, position, projected[p], points[p])
            for week in (1, 2)
            for p, position in players.items()
        ],
        columns=["week", "player_id", "position", "projected", "points"],
    )
    week_2 = [their_rb if p == rb else 201 if p == kicker else p for p in mine]
    rosters = rostered(
        [
            {ME: mine, OTHER: theirs},
            {ME: week_2, OTHER: [rb if p == their_rb else p for p in theirs]},
        ]
    )
    rosters["slot"] = "starter"
    rosters.loc[rosters["player_id"].isin([bench, theirs[-1]]), "slot"] = "bench"
    second = (rosters["week"] == 2) & (rosters["owner"] == ME)
    flex = mine[-2]
    rosters.loc[second & (rosters["player_id"] == flex), "slot"] = "bench"
    rosters.loc[second & (rosters["player_id"] == bench), "slot"] = "starter"
    rosters["points"] = rosters["player_id"].map(points)
    scores = rosters[rosters["slot"] == "starter"].groupby(["week", "owner"])["points"]
    games = scores.sum().reset_index().assign(season=2026)
    draft = drafted({ME: mine, OTHER: theirs})
    changes = roster_changes(rosters, added(2, ME, 201), draft)
    return rosters, changes, draft, weekly, games


def test_each_part_gets_its_own_points(season):
    rosters, changes, draft, weekly, games = season
    weeks, effects = split_season(rosters, changes, draft, weekly, games, {})
    mine = weeks[weeks["owner"] == ME].set_index("week")
    assert mine.loc[1, ["trades", "pickups", "lineup_calls"]].tolist() == [0, 0, 0]
    assert mine.loc[2, "trades"] == 20  # 30 instead of 10
    assert mine.loc[2, "pickups"] == 2  # 12 instead of 10
    assert mine.loc[2, "lineup_calls"] == -5  # 5 instead of 10
    assert mine.loc[2, "best_lineup"] == mine.loc[2, "points"] + 5
    assert effects.set_index("owner")["lineup_effect"].to_dict() == {ME: 20, OTHER: -20}


def test_the_parts_add_up_to_the_score(season):
    rosters, changes, draft, weekly, games = season
    games = games.assign(points=games["points"] - 5)  # the commissioner took 5
    weeks, _ = split_season(rosters, changes, draft, weekly, games, {})
    parts = ["drafted", "trades", "pickups", "lineup_calls", "adjustment"]
    assert weeks[parts].sum(axis=1).tolist() == pytest.approx(weeks["points"].tolist())
    assert (weeks["adjustment"] == -5).all()


def test_both_sides_of_a_trade_are_listed(season):
    rosters, changes, draft, weekly, games = season
    _, effects = split_season(rosters, changes, draft, weekly, games, {})
    trades = trade_table(changes, effects, weekly, {})
    mine = trades[trades["owner"] == ME].set_index("side")
    assert mine["player_id"].to_dict() == {"got": 102, "gave": 2}
    assert mine["points_after"].to_dict() == {"got": 30, "gave": 10}


def test_a_pickup_counts_only_the_weeks_he_started(monkeypatch, season):
    monkeypatch.setattr("fftools.after_draft.free_pickup_points", lambda _: {"K": 8})
    rosters, changes, _, weekly, _ = season
    moves = pickups_and_drops(rosters, changes, weekly).set_index("how")
    assert moves.loc["pickup", ["games", "points", "extra"]].tolist() == [1, 12, 4]
    assert moves.loc["drop", "points"] == 10
