"""Where a draft stands: your picks, who is likely to last, and what waiting costs.

Our league follows ADP closely early on and loosely later, so the odds of a
player lasting come from his ADP rank and how far the league usually strays
from it.
"""

import numpy as np
import pandas as pd
from scipy.stats import norm

from fftools.lineup import TEAMS

ROUNDS = 14  # since 2024


def snake_picks(slot: int) -> list[int]:
    """Overall pick numbers for a draft slot: slot 1 has 1, 24, 25, 48..."""
    return [
        r * TEAMS + (slot if r % 2 == 0 else TEAMS + 1 - slot) for r in range(ROUNDS)
    ]


def pick_to_wait_for(picks: list[int], now: int) -> int | None:
    """Your next pick after `now` that's worth waiting for, if there is one.

    Skips the second of two picks in a row, at the turn: nobody goes between
    them, so the real choice is that pair or the pick after it.
    """
    return next((pick for pick in picks if pick > now + 1), None)


def chance_left(adp_rank: pd.Series, now: int, later: int) -> pd.Series:
    """Chance each player still there at pick `now` is there at pick `later`.

    When a player goes is spread around his ADP rank by about 1 pick at the
    top of the draft and 20 from pick 95 on, measured on our 2022-2026 drafts.
    """
    spread = np.minimum(1 + 0.2 * adp_rank, 20)
    # Logs, because a player who has fallen a long way has tiny odds at both.
    gone_by = [norm.logsf((pick - 0.5 - adp_rank) / spread) for pick in (now, later)]
    return pd.Series(np.exp(gone_by[1] - gone_by[0]), index=adp_rank.index)


def best_left(players: pd.DataFrame, chance: pd.Series) -> tuple[float, str]:
    """The value to expect from the best player left, and who he likely is.

    `players` needs value_avg and player. The likely player is the first, best
    to worst, with a better than even chance that he or someone above him lasts.
    """
    expected, all_gone, likely = 0.0, 1.0, "nobody"
    ranked = players.sort_values("value_avg", ascending=False)
    for index, value, name in zip(ranked.index, ranked["value_avg"], ranked["player"]):
        expected += all_gone * chance[index] * value
        all_gone *= 1 - chance[index]
        if likely == "nobody" and all_gone < 0.5:
            likely = name
    return expected, likely
