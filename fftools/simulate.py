"""Trying out a pick: finish the draft and play the season many times.

Each run is one version of the rest of the draft. The other teams pick as in
`draft.fill_mock`, and you pick by your plan, then by the rules of
`draft.suggestions`. Your finished team then plays seasons in which every player
has the real weeks of a past player who cost about the same. Every pick being
compared faces the same rooms and seasons, so only the pick itself differs.

Tested on our 2022-2026 drafts from every slot, taking the top one of the first five
suggestions scored about the same as taking the first suggestion, or drafting by
ADP. So it's a second opinion, and doesn't set the order.

It all works on arrays with a row per run, so hundreds of drafts take a moment.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import isotonic_regression
from scipy.stats import norm

from fftools.board import NEAR_SHARE, NEAR_SPOTS
from fftools.draft import (
    ADP_ROUNDS,
    KICKER_DEFENSE,
    POSITIONS,
    SMALL_COST,
    chance_left,
    pick_to_wait_for,
    plan_entry,
    team_picks,
    turns,
    usual_pick,
    usual_spread,
)
from fftools.lineup import FLEX_POSITIONS, STARTERS, TEAMS

RUNS = 200  # versions of the rest of the draft
SEASONS = 10  # seasons each finished team plays
WEEKS = 17
CLOSE = SMALL_COST / WEEKS  # fewer points a week than this is close to nothing
NEXT = 3  # later picks of yours to describe
ORDER = [*POSITIONS, *KICKER_DEFENSE]  # a position's number is its place here
SKILL = len(POSITIONS)
NEED = np.array([STARTERS[p] for p in ORDER])
FLEX = np.array([p in FLEX_POSITIONS for p in ORDER])
QB, TE = ORDER.index("QB"), ORDER.index("TE")


@dataclass
class Pool:
    """Past players' weeks to draw seasons from, and who each player resembles."""

    points: np.ndarray  # past player x week
    projected: np.ndarray
    similar: np.ndarray  # player x place in his list: a row of the two above
    count: np.ndarray  # how many are in his list; 0 for a kicker or defense
    scale: np.ndarray  # evens out lucky lists, so a dearer player isn't worse
    free_points: np.ndarray  # a free pickup's week, by position
    free_projected: np.ndarray


def season_pool(
    players: pd.DataFrame, board: pd.DataFrame, weekly: pd.DataFrame, drafts
) -> Pool:
    """Who each of `players` resembles, from every other finished season.

    `board` is step 7's, `weekly` step 1's points by week and `drafts` step 1's
    league drafts. `players` are one season's, and that season is never used.
    """
    season = players["season"].iloc[0]
    past = board[
        board["season_over"].astype(bool)
        & (board["season"] != season)
        & board["position"].isin(POSITIONS)
        & board["player_id"].notna()
    ]
    weekly = weekly[(weekly["week"] <= WEEKS) & (weekly["season"] != season)]
    weekly = weekly[weekly["season"].isin(past["season"])]
    tables = {
        name: weekly.pivot_table(
            index=["season", "player_id"], columns="week", values=name
        ).reindex(columns=range(1, WEEKS + 1), fill_value=0)
        for name in ("points", "projected")
    }
    seen = past[past["season"].isin(weekly["season"])].reset_index(drop=True)
    keys = list(zip(seen["season"], seen["player_id"].astype(int)))
    points, projected = (
        tables[name].reindex(keys).fillna(0).to_numpy("float32")
        for name in ("points", "projected")
    )
    lists, scale = [np.array([], int)] * len(players), np.ones(len(players))
    totals = points.sum(axis=1)
    for position in POSITIONS:
        mine = np.flatnonzero(players["position"] == position)
        mine = mine[np.argsort(players["adp_pos_rank"].to_numpy()[mine])]
        everyone = past[past["position"] == position]
        rows = np.flatnonzero(seen["position"] == position)
        ranks = seen["adp_pos_rank"].to_numpy()[rows]
        usual = []
        for index in mine:
            rank = players["adp_pos_rank"].iloc[index]
            near = max(NEAR_SPOTS, NEAR_SHARE * rank)
            lists[index] = rows[np.abs(ranks - rank) <= near]
            if not len(lists[index]):  # dearer or cheaper than anyone before
                lists[index] = rows[np.argsort(np.abs(ranks - rank))[:NEAR_SPOTS]]
            close = everyone[(everyone["adp_pos_rank"] - rank).abs() <= near]
            usual.append((close if len(close) else everyone)["actual_points"].mean())
        if len(mine):
            usual = isotonic_regression(usual, increasing=False).x
            drawn = [totals[lists[index]].mean() for index in mine]
            scale[mine] = np.clip(usual / np.maximum(drawn, 1), 0.5, 2)
    count = np.array([len(rows) for rows in lists])
    similar = np.zeros((len(players), max(count.max(), 1)), int)
    for index, rows in enumerate(lists):
        similar[index, : len(rows)] = rows
    free = _free_pickups(weekly, drafts)
    return Pool(points, projected, similar, count, scale.astype("float32"), *free)


def _free_pickups(weekly: pd.DataFrame, drafts) -> tuple[np.ndarray, np.ndarray]:
    """What the undrafted player projected highest usually scored, by position."""
    taken = pd.MultiIndex.from_frame(drafts[["season", "player_id"]])
    free = weekly[
        ~pd.MultiIndex.from_frame(weekly[["season", "player_id"]]).isin(taken)
    ]
    best = free.loc[free.groupby(["season", "week", "position"])["projected"].idxmax()]
    usual = best.groupby("position")[["points", "projected"]].mean().reindex(POSITIONS)
    return usual["points"].to_numpy("f4"), usual["projected"].to_numpy("f4")


def _empty(counts: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Open starting spots by position, whether the flex is open, and how many of
    the spots from RB to FLEX are open. `counts` is run x position."""
    spots = np.maximum(NEED - counts, 0)
    flex = np.maximum(counts - NEED, 0)[:, FLEX].sum(axis=1) == 0
    return spots, flex, spots[:, :SKILL].sum(axis=1) + flex


def _allowed(counts: np.ndarray, turns_left: int) -> np.ndarray:
    """Run x position: what another team would take, as in `draft.fill_mock`."""
    spots, flex, empty = _empty(counts)
    allowed = np.ones(counts.shape, bool)
    allowed[:, SKILL:] = counts[:, SKILL:] == 0
    for position in (QB, TE):
        have = counts[:, position]
        allowed[:, position] = (have < 2) & ((have == 0) | (empty == 0))
    needed = (spots > 0) | (flex[:, None] & FLEX)
    must = turns_left <= empty + spots[:, SKILL:].sum(axis=1)
    return allowed & (needed | ~must[:, None])


class Draft:
    """A draft in progress, ready to be finished many times over.

    `players` is everyone with ADP and needs label, position, adp_rank, value_avg
    and value_high. `picks` has a label for each pick made so far, and `slot` is
    yours.
    """

    def __init__(
        self,
        players: pd.DataFrame,
        picks: list[str],
        slot: int,
        rounds: int,
        plan: dict[str, dict] | None = None,
    ):
        self.players = players = players.reset_index(drop=True)
        self.rounds, self.current = rounds, len(picks) + 1
        self.position = players["position"].map(ORDER.index).to_numpy()
        self.value = players["value_avg"].fillna(-1).to_numpy(float)
        self.high = players["value_high"].fillna(-1).to_numpy(float)
        self.number = {label: n for n, label in enumerate(players["label"])}
        self.slots = team_picks(rounds)
        self.team_of = {n: t for t, theirs in enumerate(self.slots) for n in theirs}
        self.slot = slot - 1
        self.counts = np.zeros((TEAMS, len(ORDER)), int)
        self.taken = np.zeros(len(players), bool)
        self.mine = []
        for pick, label in enumerate(picks, start=1):
            index = self.number.get(label)
            if index is not None:
                self.taken[index] = True
            # The label ends in his position, for someone without ADP too.
            position = label[label.rfind("(") + 1 : -1]
            if position in ORDER:
                self.counts[self.team_of[pick], ORDER.index(position)] += 1
            if index is not None and self.team_of[pick] == self.slot:
                self.mine.append(index)
        # Best first at each position, for the odds of the best one lasting.
        self.ranked = [
            np.array(
                sorted(
                    np.flatnonzero((self.position == p) & (self.value >= 0)),
                    key=lambda i: (-self.value[i], players["adp_rank"][i]),
                ),
                int,
            )
            for p in range(SKILL)
        ]
        self.wanted = self._wanted(plan or {})

    def _wanted(self, plan: dict[str, dict]) -> dict[int, tuple[list[int], list[int]]]:
        """(positions, players) on your plan, by pick number."""
        wanted = {}
        for rounds in turns(self.slots[self.slot]):
            positions, names = plan_entry(plan, rounds)
            entry = (
                [ORDER.index(p) for p in positions if p in ORDER],
                [self.number[n] for n in names if n in self.number],
            )
            wanted |= {self.slots[self.slot][n - 1]: entry for n in rounds}
        return wanted

    def rooms(self, runs: int, rng: np.random.Generator) -> np.ndarray:
        """Run x player: when each one left goes, given he has lasted until now."""
        rank = self.players["adp_rank"].to_numpy(float)
        usual, spread = usual_pick(rank, self.players["position"]), usual_spread(rank)
        lasted = norm.sf(np.minimum((self.current - 0.5 - usual) / spread, 8))
        draws = rng.uniform(1e-9, 1, (runs, len(rank)))
        return usual + spread * norm.isf(draws * lasted)

    def finish(self, first: np.ndarray, rooms: np.ndarray) -> np.ndarray:
        """Finish the draft once per row, with `first` as your pick now.

        Gives your players, in the order drafted (-1 = nobody).
        """
        runs = len(first)
        rows = np.arange(runs)
        taken = np.tile(self.taken, (runs, 1))
        counts = np.tile(self.counts, (runs, 1, 1))
        team = [np.full(runs, index) for index in self.mine]
        coming = [n for n in self.slots[self.slot] if n >= self.current]
        made = {t: sum(n < self.current for n in self.slots[t]) for t in range(TEAMS)}
        for pick in range(self.current, coming[-1] + 1):
            owner = self.team_of[pick]
            left = self.rounds - made[owner]
            made[owner] += 1
            if pick == self.current:
                chosen = first
            elif owner == self.slot:
                chosen = self._my_pick(taken, counts[:, owner], pick, coming)
            else:
                allowed = _allowed(counts[:, owner], left)[:, self.position]
                when = np.where(taken, np.inf, rooms)
                best = np.where(allowed, when, np.inf)
                chosen = best.argmin(axis=1)
                # Nobody he needs is left: the next player up, whoever he is.
                none = np.isinf(best[rows, chosen])
                chosen = np.where(none, when.argmin(axis=1), chosen)
            some = chosen >= 0
            taken[rows[some], chosen[some]] = True
            counts[rows[some], owner, self.position[chosen[some]]] += 1
            if owner == self.slot:
                team.append(chosen)
        return np.stack(team, axis=1)

    def _my_pick(
        self, taken: np.ndarray, counts: np.ndarray, pick: int, coming: list[int]
    ) -> np.ndarray:
        """Your pick in every run: your plan's, or the top suggestion."""
        runs = len(taken)
        rows = np.arange(runs)
        after = [n for n in coming if n >= pick]
        spots, flex, empty = _empty(counts)
        late = spots[:, SKILL:]
        # Kicker and defense go last, whoever's best by ADP.
        kicking = len(after) <= late.sum(axis=1)
        options = np.where(taken, np.inf, self.players["adp_rank"].to_numpy(float))
        open_late = np.zeros((runs, len(ORDER)), bool)
        open_late[:, SKILL:] = late > 0
        options = np.where(open_late[:, self.position], options, np.inf)
        last = options.argmin(axis=1)
        last = np.where(np.isinf(options[rows, last]), -1, last)
        if kicking.all():
            return last

        later = pick_to_wait_for(after, pick) or self.rounds * TEAMS + 1
        odds = chance_left(self.players, pick, later).to_numpy()
        value = np.full((runs, SKILL), -np.inf)
        gain, best = value.copy(), np.full((runs, SKILL), -1)
        for position, ranked in enumerate(self.ranked):
            if not len(ranked):
                continue
            free = ~taken[:, ranked]
            some = free.any(axis=1)
            top = ranked[free.argmax(axis=1)]
            lasts = free * odds[ranked]
            gone = np.cumprod(1 - lasts, axis=1)
            before = np.hstack([np.ones((runs, 1)), gone[:, :-1]])
            expected = (before * lasts * self.value[ranked]).sum(axis=1)
            full = position in (QB, TE) and counts[:, position] >= NEED[position]
            use = some & ~np.asarray(full)
            best[use, position] = top[use]
            value[use, position] = self.value[top[use]]
            gain[use, position] = (self.value[top] - expected)[use]
        positions, names = self.wanted.get(pick, ([], []))
        if positions:
            other = np.ones(SKILL, bool)
            other[[p for p in positions if p < SKILL]] = False
            hold = ~np.isinf(np.where(other, -np.inf, value)).all(axis=1)
            for table in (value, gain):
                table[np.ix_(hold, other)] = -np.inf

        fills = (spots[:, :SKILL] > 0) | (flex[:, None] & FLEX[:SKILL])
        rb, wr = ORDER.index("RB"), ORDER.index("WR")
        thin = np.where(counts[:, rb] <= counts[:, wr], rb, wr)
        upside = np.where(best >= 0, self.high[best], -np.inf)
        upside[rows, thin] += 1e6
        by_need = value + np.where(fills, 1e6, 0)
        score = np.where(
            (gain.max(axis=1) >= SMALL_COST)[:, None],
            gain,
            np.where((empty > 0)[:, None], by_need, upside),
        )
        if pick <= ADP_ROUNDS * TEAMS:
            rank = self.players["adp_rank"].to_numpy(float)
            score = np.where(np.isinf(value), -np.inf, -rank[best])
        chosen = best[rows, score.argmax(axis=1)]
        for index in reversed(names):
            chosen = np.where(taken[:, index], chosen, index)
        return np.where(kicking, last, chosen)


def lineup_points(
    points: np.ndarray, projected: np.ndarray, position: np.ndarray, pool: Pool
) -> np.ndarray:
    """Each team's points a week, starting whoever was projected highest.

    `points` and `projected` are team x player x week and `position` is team x
    player (-1 = nobody). A hole goes to a free pickup. Kickers and defenses, and
    so their points, are left out.
    """
    teams, _, weeks = points.shape
    total = np.zeros((teams, weeks), "float32")
    spare_points, spare_projected = [], []
    row, week = np.ogrid[:teams, :weeks]
    for number in range(SKILL):
        shown = np.where((position == number)[:, :, None], projected, -1.0)
        for place in range(NEED[number] + FLEX[number]):
            best = shown.argmax(axis=1)
            hopes = shown[row, best, week]
            scored = points[row, best, week]
            shown[row, best, week] = -1
            # Someone projected for nothing is hurt, off, or not there at all.
            out = hopes <= 0
            scored = np.where(out, pool.free_points[number], scored)
            hopes = np.where(out, pool.free_projected[number], hopes)
            if place < NEED[number]:
                total += scored
            else:
                spare_points.append(scored)
                spare_projected.append(hopes)
    best = np.argmax(spare_projected, axis=0)
    return total + np.take_along_axis(np.stack(spare_points), best[None], axis=0)[0]


def play_out(
    teams: np.ndarray, draws: np.ndarray, position: np.ndarray, pool: Pool
) -> np.ndarray:
    """Team x season: points a week. `draws` is team x season x player, 0 to 1."""
    runs, seasons, _ = draws.shape
    known = (teams >= 0) & (pool.count[teams] > 0)
    result = np.empty((runs, seasons), "float32")
    held = np.where(known, position[teams], -1)
    for season in range(seasons):
        draw = np.take_along_axis(draws[:, season], np.maximum(teams, 0), axis=1)
        past = pool.similar[teams, (draw * pool.count[teams]).astype(int)]
        scale = pool.scale[teams][:, :, None]
        points = pool.points[past] * scale
        projected = pool.projected[past] * scale
        result[:, season] = lineup_points(points, projected, held, pool).mean(axis=1)
    return result


def try_picks(
    draft: Draft,
    labels: list[str],
    pool: Pool,
    runs: int = RUNS,
    seasons: int = SEASONS,
    seed: int = 0,
) -> pd.DataFrame:
    """Finish the draft with each of `labels` as your pick now, and compare.

    A row per label, best first: `points` a week, how far `behind` the best he is,
    whether that's too `close` to call, and `then`: for each of your next picks, the
    round, the position you most often take, how often, and who that most often is.
    """
    rng = np.random.default_rng(seed)
    rooms = draft.rooms(runs, rng)
    draws = rng.random((runs, seasons, len(draft.players)), dtype="float32")
    count = len(labels)
    first = np.repeat([draft.number[label] for label in labels], runs)
    teams = draft.finish(first, np.tile(rooms, (count, 1)))
    scores = play_out(teams, np.tile(draws, (count, 1, 1)), draft.position, pool)
    scores = scores.reshape(count, -1)
    points = scores.mean(axis=1)
    after = teams.reshape(count, runs, -1)[:, :, len(draft.mine) + 1 :][:, :, :NEXT]
    table = pd.DataFrame(
        {
            "points": points,
            "behind": points.max() - points,
            "then": [_likely(draft, picks) for picks in after],
        },
        index=labels,
    )
    table["close"] = table["behind"] <= CLOSE
    return table.sort_values("points", ascending=False, kind="stable")


def _likely(draft: Draft, picks: np.ndarray) -> list[tuple[int, str, float, str]]:
    """(round, position, share of runs, label) for each later pick of yours.

    `picks` is run x pick. The player is the usual one at the usual position.
    """
    mine = draft.slots[draft.slot]
    rounds = [n for n, pick in enumerate(mine, start=1) if pick > draft.current]
    likely = []
    for number, column in zip(rounds, picks.T):
        column = column[column >= 0]
        if not len(column):
            continue
        usual = np.bincount(draft.position[column]).argmax()
        who = np.bincount(column[draft.position[column] == usual])
        label = draft.players["label"][who.argmax()]
        likely.append((number, ORDER[usual], who.sum() / len(picks), label))
    return likely
