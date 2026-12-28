"""Playing a drafted league through a real season, week by week.

Every team keeps the players it drafted: no trades and no lasting pickups. Each
week it starts the players ESPN projected highest before the games, so nobody
sets a lineup knowing the scores. A spot nobody on the team can fill, such as the
kicker's in his bye week, goes for that week to the highest-projected player
nobody drafted. Teams meet on our league's real schedule.
"""

from dataclasses import dataclass

import pandas as pd

from fftools.lineup import FLEX_POSITIONS, STARTERS

PLAYOFF_TEAMS = 6  # the top two skip the first round
ROUND_NAMES = ["round 1", "the semifinal", "the final"]


@dataclass
class Season:
    starts: pd.DataFrame  # one row per starter: week, owner, player_id, points, pickup
    games: pd.DataFrame  # one row per team per game: week, owner, opponent, points...
    table: pd.DataFrame  # by owner, best first: wins, losses, ties, points...


def mock_rosters(
    picks: list[str], ids: dict[str, int], owners: dict[int, str], slot: int, me: str
) -> dict[str, list[int]]:
    """Each owner's player ids after a mock draft.

    `picks` has a label per pick, `ids` the player id by label, and `owners` who
    really had each draft slot. If you mocked from another slot than your own, you
    swap with its owner, so you still play your own schedule.
    """
    owners = dict(owners)
    mine = next(s for s, owner in owners.items() if owner == me)
    owners[mine], owners[slot] = owners[slot], me
    teams = len(owners)
    rosters = {owner: [] for owner in owners.values()}
    for index, label in enumerate(picks):
        row, place = divmod(index, teams)
        if label in ids:
            rosters[owners[place + 1 if row % 2 == 0 else teams - place]].append(
                ids[label]
            )
    return rosters


def lineup(roster: pd.DataFrame, free: pd.DataFrame) -> pd.DataFrame:
    """The starters for one team and week, with `pickup` True for anyone borrowed.

    Both need position, projected and points for that week. `free` is the players
    nobody drafted.
    """
    able = roster[roster["projected"] > 0].sort_values("projected", ascending=False)
    free = free.sort_values("projected", ascending=False)
    chosen = []
    for position, count in STARTERS.items():
        mine = able[able["position"] == position].head(count)
        chosen.append(mine.assign(pickup=False))
        able = able.drop(mine.index)
        extra = free[free["position"] == position].head(count - len(mine))
        chosen.append(extra.assign(pickup=True))
        free = free.drop(extra.index)
    mine = able[able["position"].isin(FLEX_POSITIONS)].head(1)
    extra = free[free["position"].isin(FLEX_POSITIONS)].head(1 - len(mine))
    chosen += [mine.assign(pickup=False), extra.assign(pickup=True)]
    return pd.concat([rows for rows in chosen if len(rows)])


def play(
    rosters: dict[str, list[int]], weekly: pd.DataFrame, matchups: pd.DataFrame
) -> Season:
    """Play one season with each owner's drafted player ids.

    `weekly` is step 1's points by week and `matchups` step 2's games, both for
    that season. Only the weeks our league has finished are played.
    """
    drafted = {player for players in rosters.values() for player in players}
    last = matchups["week"].max()
    starts = []
    for week, players in weekly[weekly["week"] <= last].groupby("week"):
        free = players[~players["player_id"].isin(drafted)]
        for owner, ids in rosters.items():
            team = lineup(players[players["player_id"].isin(ids)], free)
            starts.append(team.assign(owner=owner))
    starts = pd.concat(starts, ignore_index=True)
    scores = starts.groupby(["week", "owner"])["points"].sum().round(2)

    regular = matchups[matchups["game"] == "regular"]
    games = [
        _game(scores, row.week, "Regular season", row.owner, row.opponent)
        for row in regular.itertuples()
    ]
    table = _standings(pd.DataFrame(games), scores)
    if (matchups["game"] != "regular").any():
        seeds = table.index[:PLAYOFF_TEAMS].tolist()
        played, finish = _playoffs(seeds, scores, regular["week"].max() + 1, last)
        games += played
        table["finish"] = table.index.map(finish).fillna("Missed the playoffs")
    else:
        table["finish"] = "Season under way"
    return Season(starts, pd.DataFrame(games), table)


def _game(scores: pd.Series, week: int, stage: str, owner: str, opponent: str) -> dict:
    points, against = scores[week, owner], scores[week, opponent]
    return {
        "week": week,
        "stage": stage,
        "owner": owner,
        "opponent": opponent,
        "points": points,
        "opponent_points": against,
        "result": "W" if points > against else "L" if points < against else "T",
    }


def _standings(games: pd.DataFrame, scores: pd.Series) -> pd.DataFrame:
    """The regular season by wins, then points."""
    results = games.groupby("owner")["result"].value_counts().unstack(fill_value=0)
    results = results.reindex(columns=["W", "L", "T"], fill_value=0)
    table = results.rename(columns={"W": "wins", "L": "losses", "T": "ties"})
    table["points"] = games.groupby("owner")["points"].mean()
    table["fair_wins"] = fair_wins(scores.unstack().loc[: games["week"].max()])
    table["order"] = table["wins"] + table["ties"] / 2
    table = table.sort_values(["order", "points"], ascending=False)
    table["place"] = range(1, len(table) + 1)
    return table.drop(columns="order")


def fair_wins(scores: pd.DataFrame) -> pd.Series:
    """Wins to expect from an average schedule: each week, the share of the other
    teams each one outscored. `scores` has a row per week and a column per team."""
    return ((scores.rank(axis=1) - 1) / (scores.shape[1] - 1)).sum()


def _playoffs(
    seeds: list[str], scores: pd.Series, first: int, last: int
) -> tuple[list[dict], dict[str, str]]:
    """The bracket's games, one week a round, and how far each team got.

    The top two wait for the winners of 4 v 5 and 3 v 6. A tie goes to the
    better seed.
    """
    one, two, three, four, five, six = seeds
    pairs = [(four, five), (three, six)]
    finish = dict.fromkeys(seeds, "Still in the playoffs")
    games = []
    for week, name in enumerate(ROUND_NAMES, start=first):
        if week > last:
            break
        winners = []
        for pair in pairs:
            better, worse = sorted(pair, key=seeds.index)
            won = scores[week, better] >= scores[week, worse]
            winner, loser = (better, worse) if won else (worse, better)
            winners.append(winner)
            finish[loser] = f"Lost in {name}"
            stage = name.removeprefix("the ").capitalize()
            games.append(_game(scores, week, stage, better, worse))
            games.append(_game(scores, week, stage, worse, better))
        if name == ROUND_NAMES[0]:
            pairs = [(one, winners[0]), (two, winners[1])]
        elif len(winners) == 2:
            pairs = [tuple(winners)]
        else:
            finish[winners[0]] = "Champion"
    return games, finish
