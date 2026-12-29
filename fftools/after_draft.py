"""What each team gained or lost after the draft: trades, pickups and lineup calls.

Every week a team's lineup is worked out four ways, each one step closer to what
really happened:

    1. the players it drafted
    2. those, with its trades made
    3. its real roster, so with its pickups and drops too
    4. the lineup it really started

The first three start whoever ESPN projected highest, as `replay.py` does. So the
gap from 1 to 2 is what trades did, 2 to 3 pickups and drops, and 3 to 4 the
owner's own lineup calls. It measures how things turned out, not whether a move
looked right at the time.
"""

import pandas as pd

from fftools.lineup import replacement_points
from fftools.replay import lineup

PARTS = ["trades", "pickups", "lineup_calls"]


def roster_changes(
    rosters: pd.DataFrame, moves: pd.DataFrame, draft: pd.DataFrame
) -> pd.DataFrame:
    """Every player who changed hands in one season: week, player, from, to and how.

    Compares each week's rosters with the week before's, and week 1's with the
    draft. A player who went straight from one team to another with no pickup on
    record was traded. ESPN's own trade records often leave out the players, and
    include trades that were vetoed. A player who passed through two teams in a week
    counts as going from the first to the last.
    """
    added = moves[moves["move"] == "add"]
    added = set(zip(added["week"], added["owner"], added["player_id"]))
    before = dict(zip(draft["player_id"], draft["owner"]))
    rows = []
    for week, roster in rosters.groupby("week"):
        now = dict(zip(roster["player_id"], roster["owner"]))
        for player in before.keys() | now.keys():
            old, new = before.get(player), now.get(player)
            if old == new:
                continue
            # ESPN can file a pickup under the week it was made in or the next.
            picked_up = any((w, new, player) in added for w in (week - 1, week))
            if new is None:
                how = "drop"
            elif old is None or picked_up:
                how = "pickup"
            else:
                how = "trade"
            rows.append((week, player, old, new, how))
        before = now
    columns = ["week", "player_id", "from", "to", "how"]
    return pd.DataFrame(rows, columns=columns).sort_values(columns[:2])


def _after_trades(
    drafted: set[int], owner: str, trades: pd.DataFrame
) -> list[tuple[int, set[int]]]:
    """An owner's drafted players after each week they traded in: (week, players)."""
    stages = [(0, drafted)]
    theirs = trades[(trades["from"] == owner) | (trades["to"] == owner)]
    for week, group in theirs.groupby("week"):
        gave = set(group.loc[group["from"] == owner, "player_id"])
        got = set(group.loc[group["to"] == owner, "player_id"])
        stages.append((week, (stages[-1][1] - gave) | got))
    return stages


def _names(rows: pd.DataFrame, names: dict[int, str]) -> str:
    rows = rows.sort_values("points", ascending=False)
    return ", ".join(
        f"{names.get(player, 'Unknown')} ({points:.0f})"
        for player, points in zip(rows["player_id"], rows["points"])
    )


def split_season(
    rosters: pd.DataFrame,
    changes: pd.DataFrame,
    draft: pd.DataFrame,
    weekly: pd.DataFrame,
    games: pd.DataFrame,
    names: dict[int, str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(one row per team per week, one row per team per week it traded in).

    Everything is for one season. `games` is its regular-season games, and `names` a
    player's name by id. The first table's parts add up: drafted + trades + pickups +
    lineup_calls + adjustment = points. The second has `lineup_effect`, the points
    those trades added to the team's lineups over the rest of the regular season. An
    owner's add up to their `trades` for the season.
    """
    drafted = draft.groupby("owner")["player_id"].apply(set).to_dict()
    undrafted = ~weekly["player_id"].isin(draft["player_id"])
    trades = changes[changes["how"] == "trade"]
    stages = {
        owner: _after_trades(players, owner, trades)
        for owner, players in drafted.items()
    }
    effects = {(owner, week): 0.0 for owner in stages for week, _ in stages[owner][1:]}
    rows = []
    for week, played in games.groupby("week"):
        players = weekly[weekly["week"] == week]
        free = players[undrafted.loc[players.index]]
        on_rosters = rosters[rosters["week"] == week]
        really_free = players[~players["player_id"].isin(on_rosters["player_id"])]
        for game in played.itertuples():
            scores = []
            for start, team in stages[game.owner]:
                if start > week:
                    break
                able = players[players["player_id"].isin(team)]
                borrow = free[~free["player_id"].isin(team)]
                scores.append(lineup(able, borrow)["points"].sum())
                if start:
                    effects[game.owner, start] += scores[-1] - scores[-2]
            real = on_rosters[on_rosters["owner"] == game.owner]
            able = real[real["slot"] != "injured reserve"]
            able = players[players["player_id"].isin(able["player_id"])]
            projected = lineup(able, really_free)
            started = real[real["slot"] == "starter"]
            scored = started["points"].sum()
            # The best lineup in hindsight, from the same players.
            best = lineup(able.assign(projected=able["points"]), players.iloc[:0])
            rows.append(
                {
                    "season": game.season,
                    "week": week,
                    "owner": game.owner,
                    "drafted": scores[0],
                    "trades": scores[-1] - scores[0],
                    "pickups": projected["points"].sum() - scores[-1],
                    "lineup_calls": scored - projected["points"].sum(),
                    "adjustment": game.points - scored,
                    "points": game.points,
                    "best_lineup": max(best["points"].sum(), scored),
                    "started": _names(
                        started[~started["player_id"].isin(projected["player_id"])],
                        names,
                    ),
                    "espn_had": _names(
                        projected[~projected["player_id"].isin(started["player_id"])],
                        names,
                    ),
                }
            )
    effects = [
        {"owner": owner, "week": week, "lineup_effect": round(effect, 2)}
        for (owner, week), effect in effects.items()
    ]
    return (
        pd.DataFrame(rows).round(2),
        pd.DataFrame(effects, columns=["owner", "week", "lineup_effect"]),
    )


def trade_table(
    changes: pd.DataFrame,
    effects: pd.DataFrame,
    weekly: pd.DataFrame,
    names: dict[int, str],
) -> pd.DataFrame:
    """One row per player per side of a trade, for one season.

    So a traded player has two: one for the owner who gave him, one for who got him.
    `weekly` is that season's regular-season weeks.
    """
    trades = changes[changes["how"] == "trade"]
    sides = []
    for side, owner, partner in [("got", "to", "from"), ("gave", "from", "to")]:
        columns = {owner: "owner", partner: "partner"}
        sides.append(trades.rename(columns=columns).assign(side=side))
    table = pd.concat(sides, ignore_index=True)
    table["player"] = table["player_id"].map(names)
    positions = weekly.drop_duplicates("player_id").set_index("player_id")["position"]
    table["position"] = table["player_id"].map(positions)
    table["points_after"] = [
        round(
            weekly.loc[
                (weekly["player_id"] == player) & (weekly["week"] >= week), "points"
            ].sum(),
            2,
        )
        for player, week in zip(table["player_id"], table["week"])
    ]
    table = table.merge(effects, on=["owner", "week"], how="left")
    columns = ["week", "owner", "partner", "side", "player_id", "player", "position"]
    return table[[*columns, "points_after", "lineup_effect"]].sort_values(
        ["week", "owner", "side", "points_after"], ascending=[True, True, False, False]
    )


def free_pickup_points(weekly: pd.DataFrame) -> dict[str, float]:
    """What a free pickup scores a week at each position, in one season."""
    season = weekly.groupby(["player_id", "position"], as_index=False)["points"].sum()
    level = replacement_points(season.rename(columns={"points": "actual_points"}))
    games = weekly["week"].nunique() - 1  # everyone has a week off
    return {position: points / games for position, points in level.items()}


def pickups_and_drops(
    rosters: pd.DataFrame, changes: pd.DataFrame, weekly: pd.DataFrame
) -> pd.DataFrame:
    """One row per pickup and per drop in one season, with the points that came of it.

    A pickup is worth what he scored in the weeks he started for that team, and a drop
    what he scored in the rest of the regular season, for anyone. `extra` is those
    points above what a free pickup at his position scores in as many games.
    """
    level = free_pickup_points(weekly)
    scored = weekly.set_index(["player_id", "week"])["points"].to_dict()
    weeks_of = weekly.groupby("player_id")["week"].apply(list).to_dict()
    position_of = dict(zip(weekly["player_id"], weekly["position"]))
    starts = rosters[rosters["slot"] == "starter"]
    starts = starts.groupby(["owner", "player_id"])["week"].apply(list).to_dict()
    rows = []
    # A player dropped by one team and claimed by another the same week is both.
    for change in changes[changes["how"] != "trade"].itertuples(index=False):
        week, player, old, new, _ = change
        for owner, how in [(old, "drop"), (new, "pickup")]:
            if owner is None or pd.isna(owner):
                continue
            if how == "drop":
                weeks = [w for w in weeks_of.get(player, []) if w >= week]
            else:
                left = changes[
                    (changes["player_id"] == player)
                    & (changes["from"] == owner)
                    & (changes["week"] > week)
                ]["week"]
                until = left.min() if len(left) else 99
                weeks = [
                    w for w in starts.get((owner, player), []) if week <= w < until
                ]
            points = sum(scored.get((player, w), 0) for w in weeks)
            position = position_of.get(player)
            rows.append(
                {
                    "week": week,
                    "owner": owner,
                    "how": how,
                    "player_id": player,
                    "position": position,
                    "games": len(weeks),
                    "points": points,
                    "extra": points - level.get(position, 0) * len(weeks),
                }
            )
    return pd.DataFrame(rows)
