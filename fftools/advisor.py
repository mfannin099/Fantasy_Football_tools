"""What to do with the next pick: follow ADP unless there's a good reason not to.

The default is the best player left by ADP who still lets us fill a lineup.
The simulator (fftools/simulate.py) then works out what each position is worth
at this pick. Its choice replaces the default only when it promises at least
ENOUGH_GAIN more season points.

In practice drafts over 2018-2026 this scored about the same as plain ADP on
average (see docs/draft-research.md). Treat its choices as a second opinion,
not as an edge.
"""

from dataclasses import dataclass

import pandas as pd

from fftools.forecast import POSITIONS
from fftools.league import STARTERS
from fftools.simulate import MOST_AT_POSITION, DraftSimulator

# Tested 0, 10 and 25. All tied with ADP on average; 0 swung twice as much from
# season to season, and 25 almost never disagreed with ADP.
ENOUGH_GAIN = 10


def best_by_adp(
    players: pd.DataFrame, taken: set[int], mine: list[int], picks_left: int
) -> int:
    """The best player left by ADP, saving enough picks to fill the lineup."""
    have = players.loc[mine, "position"].tolist()
    needed = [p for p in POSITIONS for _ in range(STARTERS[p] - have.count(p))]
    for i in players["adp"].sort_values().index:
        position = players.at[i, "position"]
        if i in taken or have.count(position) >= MOST_AT_POSITION[position]:
            continue
        if len(needed) >= picks_left and position not in needed:
            continue
        return i
    raise RuntimeError("Nobody left to pick")


@dataclass
class Advice:
    pick: int  # row number in the simulator's players
    by_adp: int
    # One row per position, best first: its top player, and how many more (or
    # fewer) season points than the ADP pick the simulator expects from him.
    options: pd.DataFrame


def advise(
    simulator: DraftSimulator,
    taken: set[int],
    mine: list[int],
    pick: int,
    my_picks: list[int],
) -> Advice:
    """Advice for overall pick number `pick`, which is ours."""
    left = [p for p in my_picks if p >= pick]
    by_adp = best_by_adp(simulator.players, taken, mine, len(left))
    adp_position = simulator.players.at[by_adp, "position"]

    simulator.start(sorted(taken), mine, pick)
    options = simulator.compare_positions(left)
    options["player"] = [
        by_adp if position == adp_position else simulator.best_left(position, taken)
        for position in options["position"]
    ]
    adp_score = options.loc[options["position"] == adp_position, "score"].iloc[0]
    options["gain"] = options["score"] - adp_score
    top = options.iloc[0]
    choice = int(top["player"]) if top["gain"] >= ENOUGH_GAIN else by_adp
    return Advice(choice, by_adp, options)
