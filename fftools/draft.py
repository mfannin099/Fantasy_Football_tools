"""Where a draft stands: your picks, who is likely to last, and what waiting costs.

Our league follows ADP closely early on and loosely later, so the odds of a
player lasting come from his ADP rank and how far the league usually strays
from it.
"""

import numpy as np
import pandas as pd
from scipy.stats import norm

from fftools.lineup import FLEX_POSITIONS, STARTERS, TEAMS

ME = "Matt Fannin"  # as ESPN has it
ROUNDS = 14  # since 2024
POSITIONS = ["RB", "WR", "QB", "TE"]  # what the app advises on
KICKER_DEFENSE = ["K", "D/ST"]
TOP = 3  # the suggestions to show first...
SAME_POSITION = 2  # ...with at most this many at one position
SUGGESTIONS = 10  # all of them...
SAME_POSITION_ALL = 5  # ...with at most this many
ADP_ROUNDS = 2  # rounds in which the suggestions go in ADP order
# Picks after his ADP rank that our league takes a player, past the early rounds.
LATER_THAN_ADP = {"QB": 5, "TE": -2}
SMALL_COST = 10  # losing fewer points than this by waiting is close to nothing


def snake_picks(slot: int) -> list[int]:
    """Overall pick numbers for a draft slot: slot 1 has 1, 24, 25, 48..."""
    return [
        r * TEAMS + (slot if r % 2 == 0 else TEAMS + 1 - slot) for r in range(ROUNDS)
    ]


def fill_picks(
    picks: list[str], real: dict[int, str], players: pd.DataFrame, until: int
) -> list[str]:
    """Fill the empty picks before pick `until` with who went there in a real draft.

    `picks` has a label for each pick from pick 1, "" where nobody is marked yet, and
    `real` a label by pick number. If that player is gone, because you took him, the
    pick goes to the best one left by ADP. With no real draft, use `fill_mock`.
    """
    picks = [*picks, *[""] * (until - 1 - len(picks))]
    gone = set(picks)
    # Who the picks being filled will take, so a pick that needs somebody else
    # doesn't take him first.
    spoken_for = {real.get(n) for n, label in enumerate(picks, start=1) if not label}
    by_adp = players.sort_values("adp_rank")["label"].tolist()
    for index in range(until - 1):
        if picks[index]:
            continue
        label = real.get(index + 1)
        if label is None or label in gone:
            free = [other for other in by_adp if other not in gone]
            label = next(
                (other for other in free if other not in spoken_for),
                free[0] if free else "",
            )
        picks[index] = label
        gone.add(label)
    return picks


def turns(picks: list[int]) -> list[list[int]]:
    """Your round numbers, with two picks in a row (12 and 13) as one turn."""
    grouped: list[list[int]] = []
    for number, pick in enumerate(picks, start=1):
        if number > 1 and pick == picks[number - 2] + 1:
            grouped[-1].append(number)
        else:
            grouped.append([number])
    return grouped


def plan_entry(plan: dict[str, dict], rounds: list[int]) -> tuple[list[str], list[str]]:
    """(positions, players) you want at a turn, players favorite first."""
    positions, players = [], []
    for number in rounds:
        entry = plan.get(str(number), {})
        old = entry.get("position", "Any")  # plans had one position per round
        positions += entry.get("positions", [] if old == "Any" else [old])
        players += entry.get("players", [])
    return list(dict.fromkeys(positions)), list(dict.fromkeys(players))


def still_wanted(
    plan: dict[str, dict], rounds: list[int], left: set[str]
) -> list[tuple[int, str]]:
    """(round, label) of planned players still there: this turn's, then earlier ones."""
    now = [(rounds[0], label) for label in plan_entry(plan, rounds)[1]]
    before = [
        (n, label) for n in range(1, rounds[0]) for label in plan_entry(plan, [n])[1]
    ]
    return [(n, label) for n, label in now + before if label in left]


def pick_to_wait_for(picks: list[int], now: int) -> int | None:
    """Your next pick after `now` that's worth waiting for, if there is one.

    Skips the second of two picks in a row, at the turn: nobody goes between
    them, so the real choice is that pair or the pick after it.
    """
    return next((pick for pick in picks if pick > now + 1), None)


def usual_pick(adp_rank, position):
    """When a player usually goes in our league.

    That's his ADP rank, except that past the early rounds our league waits on
    quarterbacks and is quicker to take tight ends.
    """
    # From nothing at pick 36 to all of it from pick 96 on.
    later = np.clip((adp_rank - 36) / 60, 0, 1)
    return adp_rank + pd.Series(position).map(LATER_THAN_ADP).fillna(0).values * later


def usual_spread(adp_rank):
    """How far from his usual pick a player tends to go."""
    return 1.15 * np.minimum(1 + 0.2 * adp_rank, 20)


def chance_left(players: pd.DataFrame, now: int, later: int) -> pd.Series:
    """Chance each player still there at pick `now` is there at pick `later`.

    `players` needs adp_rank and position. When a player goes is spread around his
    usual pick by about 1 pick at the top of the draft and 23 from pick 95 on. Both
    were fit to picks 1-120 of our 2022-2026 drafts. Fit without each season and
    tested on it, they beat the ADP rank and a narrower spread in four of the five.
    """
    adp_rank = players["adp_rank"].astype(float)
    usual, spread = usual_pick(adp_rank, players["position"]), usual_spread(adp_rank)
    # Logs, because a player who has fallen a long way has tiny odds at both.
    gone_by = [norm.logsf((pick - 0.5 - usual) / spread) for pick in (now, later)]
    return pd.Series(np.exp(gone_by[1] - gone_by[0]), index=adp_rank.index)


def best_left(players: pd.DataFrame, chance: pd.Series) -> tuple[float, str]:
    """The value to expect from the best player left, and who he likely is.

    `players` needs value_avg and player. The likely player is the first, best
    to worst, with a better than even chance that he or someone above him lasts.
    """
    expected, all_gone, likely = 0.0, 1.0, "nobody"
    ranked = players.sort_values("value_avg", ascending=False, kind="stable")
    for index, value, name in zip(ranked.index, ranked["value_avg"], ranked["player"]):
        expected += all_gone * chance[index] * value
        all_gone *= 1 - chance[index]
        if likely == "nobody" and all_gone < 0.5:
            likely = name
    return expected, likely


def lineup_spots(mine: pd.DataFrame) -> list[tuple[str, str | None]]:
    """Your starting spots and who fills each, then the bench. None = empty.

    `mine` needs player and position, in the order you drafted them.
    """
    left = list(zip(mine["position"], mine["player"]))
    spots = []
    for position in POSITIONS:
        for _ in range(STARTERS[position]):
            found = next((p for p in left if p[0] == position), None)
            if found:
                left.remove(found)
            spots.append((position, found and found[1]))
    flex = next((p for p in left if p[0] in FLEX_POSITIONS), None)
    if flex:
        left.remove(flex)
    spots.append(("FLEX", flex and flex[1]))
    for position in KICKER_DEFENSE:
        found = next((p for p in left if p[0] == position), None)
        if found:
            left.remove(found)
        spots.append((position, found and found[1]))
    return spots + [("Bench", player) for _, player in left]


def empty_spots(mine: pd.DataFrame) -> tuple[list[str], list[str]]:
    """Starting spots to fill: (RB to FLEX, then kicker and defense)."""
    empty = [spot for spot, player in lineup_spots(mine) if player is None]
    return (
        [spot for spot in empty if spot not in KICKER_DEFENSE],
        [spot for spot in empty if spot in KICKER_DEFENSE],
    )


def same_bye(player: pd.Series, mine: pd.DataFrame) -> list[str]:
    """Your players at his position who are off the same week he is."""
    clash = (mine["position"] == player["position"]) & (mine["bye"] == player["bye"])
    return mine.loc[clash.fillna(False), "player"].tolist()


def filled(mine: pd.DataFrame) -> list[str]:
    """QB and TE once you have one: you only start one of each."""
    have = mine["position"].value_counts()
    return [p for p in ("QB", "TE") if have.get(p, 0) >= STARTERS[p]]


def suggestions(
    left: pd.DataFrame, mine: pd.DataFrame, current: int, now: int, later: int
) -> pd.DataFrame:
    """Up to 10 players to take at pick `now`, best first.

    The first three hold at most two of a position, so there's always a choice.

    Rounds 1 and 2 go in ADP order. The best few at each position are worth about the
    same there, and on 2018-2026 drafts going by `gain` instead lost about half a
    point a week, though that could be luck.

    After that `gain` sets the order. It's what passing on a player costs: what
    waiting until pick `later` costs at his position, less how far he is behind the
    best one there. Before your turn, only players likely to last until it count.

    Once waiting costs little everywhere, empty starting spots come first. With
    none left it's about the bench: the thinner of RB and WR, then the highest
    upside. On our 2022-2025 drafts no bench rule clearly beat another, so this
    one just keeps the bench balanced.
    """
    empty, _ = empty_spots(mine)
    rows = []
    for position in POSITIONS:
        group = left[left["position"] == position]
        if position in filled(mine) or group.empty:
            continue
        at_now = chance_left(group, current, now)
        cost = best_left(group, at_now)[0]
        cost -= best_left(group, chance_left(group, current, later))[0]
        likely = group[at_now >= 0.5]
        behind = likely["value_avg"].max() - likely["value_avg"]
        spot = position if position in empty else None
        if spot is None and "FLEX" in empty and position in FLEX_POSITIONS:
            spot = "FLEX"
        rows.append(likely.assign(gain=cost - behind, spot=spot))
    if not rows:
        return left.iloc[0:0].assign(gain=0.0, spot=None)
    ranked = pd.concat(rows)
    if now <= ADP_ROUNDS * TEAMS:
        ranked["early"] = -ranked["adp_rank"]
        order = ["early"]
    elif ranked["gain"].max() >= SMALL_COST:
        order = ["gain", "value_avg"]
    elif empty:
        ranked["fills"] = ranked["spot"].notna()
        order = ["fills", "value_avg"]
    else:
        have = mine["position"].value_counts()
        thin = "RB" if have.get("RB", 0) <= have.get("WR", 0) else "WR"
        ranked["thin"] = ranked["position"] == thin
        order = ["thin", "value_high"]
    ranked = ranked.sort_values(order, ascending=False)
    at_position = ranked.groupby("position").cumcount()
    top = ranked[at_position < SAME_POSITION].head(TOP)
    rest = ranked[at_position < SAME_POSITION_ALL].drop(top.index, errors="ignore")
    return pd.concat([top, rest]).head(SUGGESTIONS)


def fill_mock(
    picks: list[str], players: pd.DataFrame, until: int, rounds: int, seed: int
) -> list[str]:
    """Fill the empty picks before pick `until` when there's no real draft to copy.

    Teams follow ADP, strayed from by as much as our league does (see `chance_left`),
    so each `seed` is a different draft. A team doesn't take a second QB or TE before
    its other starters, or a third at all, and leaves room for a full lineup.
    """
    picks = [*picks, *[""] * (until - 1 - len(picks))]
    ranks = players["adp_rank"].to_numpy()
    usual = usual_pick(ranks, players["position"])
    strayed = usual + np.random.default_rng(seed).normal(0, usual_spread(ranks))
    order = players.assign(strayed=strayed).sort_values("strayed")
    order = list(zip(order["label"], order["position"]))
    position_of = dict(zip(players["label"], players["position"]))
    gone = set(picks)
    teams = team_picks(rounds)
    team_of = {pick: team for team in teams for pick in team}
    for index in range(until - 1):
        if picks[index]:
            continue
        theirs = team_of[index + 1]
        have = [picks[n - 1] for n in theirs if n <= len(picks) and picks[n - 1]]
        have = pd.DataFrame(
            {"player": have, "position": [position_of.get(label) for label in have]}
        )
        empty, late = empty_spots(have)
        turns_left = len(theirs) - len(have)
        counts = have["position"].value_counts()
        blocked = {p for p in KICKER_DEFENSE if counts.get(p, 0)}
        for position in ("QB", "TE"):
            count = counts.get(position, 0)
            if count >= 2 or (count and empty):
                blocked.add(position)
        needed = {*empty, *late}
        if "FLEX" in needed:
            needed |= set(FLEX_POSITIONS)
        only = needed if turns_left <= len(empty) + len(late) else None
        free = [(label, p) for label, p in order if label not in gone]
        label = next(
            (
                label
                for label, p in free
                if p not in blocked and (only is None or p in only)
            ),
            free[0][0] if free else "",
        )
        picks[index] = label
        gone.add(label)
    return picks


def team_picks(rounds: int) -> list[list[int]]:
    """Each draft slot's overall picks, slot 1 first."""
    return [snake_picks(slot)[:rounds] for slot in range(1, TEAMS + 1)]
