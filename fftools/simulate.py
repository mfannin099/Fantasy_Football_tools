"""Simulate the rest of a draft to find the best pick right now.

One simulation is a draft that could happen: the other 11 teams pick roughly
by ADP, and each player gets a season drawn from what similar players did.
A plan is the position to take at each of our remaining picks ("RB, WR, WR,
QB..."), always taking the best player left there. The planner scores plans
across the same few hundred simulations and improves them one round at a time.

Score = points from the best starting lineup our picks allow. A player who
does worse than a free waiver pickup counts as that pickup.

Kickers and defenses are ignored because the plan is always to take them with
the last two picks.
"""

import numpy as np
import pandas as pd

from fftools.forecast import POSITIONS
from fftools.value import STARTERS, TEAMS

ROUNDS = 14
LATE_PICKS = 2  # ours, for the kicker and defense
FIRST_KICKER_PICK = 109  # when the other teams start taking theirs
# More than these never help a lineup that starts 1 QB and 1 TE.
MOST_AT_POSITION = {"QB": 2, "RB": 7, "WR": 7, "TE": 2}


def snake_picks(slot: int, rounds: int) -> list[int]:
    """Overall pick numbers for a draft slot, e.g. slot 1 has 1, 24, 25..."""
    return [
        r * TEAMS + (slot if r % 2 == 0 else TEAMS + 1 - slot) for r in range(rounds)
    ]


def pick_spread(adp: np.ndarray) -> np.ndarray:
    """How far (in picks) our league usually strays from ADP: little early on,
    about 20 picks late. Measured on its 2022-2026 drafts."""
    return np.minimum(1 + 0.2 * adp, 20)


def kickers_gone(overall_pick: int, rounds: int) -> int:
    """Kickers and defenses the other teams have taken before this pick."""
    total = (TEAMS - 1) * LATE_PICKS
    share = (overall_pick - FIRST_KICKER_PICK) / (rounds * TEAMS - FIRST_KICKER_PICK)
    return round(total * min(max(share, 0), 1))


def lineup_points(points: dict[str, np.ndarray], waivers: dict[str, float]):
    """Best QB, 2 RB, 2 WR, TE and FLEX in each simulation.

    `points` maps position to an array with a row per simulation.
    """
    total, flex = 0.0, None
    for position in POSITIONS:
        starters = STARTERS[position]
        group = points[position]
        free = np.full((len(group), starters + 1), waivers[position])
        best = -np.sort(-np.hstack([group, free]), axis=1)
        total = total + best[:, :starters].sum(axis=1)
        if position != "QB":
            extra = best[:, starters]
            flex = extra if flex is None else np.maximum(flex, extra)
    return total + flex


class DraftSimulator:
    """A draft in progress. `players` needs adp, position and expected."""

    def __init__(self, players, forecast, rounds, sims=300, seed=0):
        self.players = players.reset_index(drop=True)
        self.waivers = forecast.waivers
        self.rounds = rounds
        rng = np.random.default_rng(seed)
        self.outcomes = forecast.sample(self.players, sims, rng)
        adp = self.players["adp"].to_numpy(dtype=float)
        self.draft_order = adp + pick_spread(adp) * rng.normal(size=(sims, len(adp)))
        expected = self.players["expected"].to_numpy()
        # Each position's players, best first.
        self.best_first = {
            position: np.array(
                sorted(
                    np.flatnonzero(self.players["position"] == position),
                    key=lambda i: -expected[i],
                ),
                dtype=int,
            )
            for position in POSITIONS
        }

    def start(self, taken: list[int], mine: list[int], next_pick: int) -> None:
        """Set the draft's current state. `taken` includes `mine`."""
        order = self.draft_order.copy()
        order[:, taken] = np.inf
        # Among players still there, who goes 1st, 2nd, 3rd...
        self.place = order.argsort(axis=1).argsort(axis=1).astype(np.int32)
        self.place[:, taken] = -1
        self.mine = mine
        self.next_pick = next_pick

    def best_left(self, position: str, taken: set[int]) -> int:
        return next(int(i) for i in self.best_first[position] if i not in taken)

    def chance_left(self, pick: int, my_picks_before: int):
        """Each player's chance of still being there at a later pick of ours."""
        return (self.place >= self.gone_by(pick, my_picks_before)).mean(axis=0)

    def gone_by(self, pick: int, my_picks_before: int) -> int:
        """Players the other teams take between now and our pick."""
        others = pick - self.next_pick - my_picks_before
        kickers = kickers_gone(pick, self.rounds) - kickers_gone(
            self.next_pick, self.rounds
        )
        return max(others - kickers, 0)

    def play(self, plan: list[str], picks: list[int]) -> np.ndarray:
        """Who we'd get in each simulation: a row each, a column per pick."""
        place = self.place.copy()
        rows = np.arange(len(place))
        chosen = np.zeros((len(place), len(picks)), dtype=int)
        for turn, (position, pick) in enumerate(zip(plan, picks)):
            group = self.best_first[position]
            available = place[:, group] >= self.gone_by(pick, turn)
            got = group[available.argmax(axis=1)]
            # Nobody left at the position: an empty pick, marked -1.
            none_left = ~available.any(axis=1)
            chosen[:, turn] = np.where(none_left, -1, got)
            # Everyone behind him moves up one place, and he's off the board.
            his_place = place[rows, got][:, None]
            place -= (place > his_place) & ~none_left[:, None]
            place[rows[~none_left], got[~none_left]] = -1
        return chosen

    def score(self, plan: list[str], picks: list[int]) -> float:
        """Average lineup points if we follow this plan."""
        chosen = self.play(plan, picks)
        rows = np.arange(len(chosen))[:, None]
        points = np.where(chosen >= 0, self.outcomes[rows, chosen], 0.0)
        plan = np.array(plan)
        mine = self.players.loc[self.mine, "position"].to_numpy()
        roster = {}
        for position in POSITIONS:
            already = [i for i, p in zip(self.mine, mine) if p == position]
            roster[position] = np.hstack(
                [self.outcomes[:, already], points[:, plan == position]]
            )
        return float(lineup_points(roster, self.waivers).mean())

    def allowed(self, plan: list[str]) -> bool:
        mine = self.players.loc[self.mine, "position"].tolist()
        return all(
            (mine + plan).count(p) <= most for p, most in MOST_AT_POSITION.items()
        )

    def best_plan(
        self, picks: list[int], first: str | None = None
    ) -> tuple[float, list[str]]:
        """The best plan found, and its score. `first` forces the next pick."""
        plan = self.starting_plan(len(picks), first)
        if plan is None:
            return -np.inf, []
        best = self.score(plan, picks)
        improved = True
        while improved:
            improved = False
            for turn in range(1 if first else 0, len(plan)):
                for position in POSITIONS:
                    trial = plan[:turn] + [position] + plan[turn + 1 :]
                    if trial == plan or not self.allowed(trial):
                        continue
                    score = self.score(trial, picks)
                    if score > best + 0.01:
                        plan, best, improved = trial, score, True
        return best, plan

    def starting_plan(self, length: int, first: str | None) -> list[str] | None:
        """A sensible plan to improve on: fill the lineup, then RBs and WRs."""
        if first and not self.allowed([first]):
            return None
        plan = [first] if first else []
        wish = ["RB", "WR", "WR", "RB", "RB", "WR", "TE", "QB"] + ["RB", "WR"] * 6
        have = self.players.loc[self.mine, "position"].tolist() + plan
        for position in have:
            if position in wish:
                wish.remove(position)
        for position in wish:
            if len(plan) < length and self.allowed(plan + [position]):
                plan.append(position)
        return plan

    def compare_positions(self, picks: list[int]) -> pd.DataFrame:
        """What each position is worth at our next pick, best first."""
        rows = []
        for position in POSITIONS:
            score, plan = self.best_plan(picks, first=position)
            if plan:
                rows.append({"position": position, "score": score, "plan": plan})
        return pd.DataFrame(rows).sort_values(
            "score", ascending=False, ignore_index=True
        )
