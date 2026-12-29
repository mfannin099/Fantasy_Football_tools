"""What playing out a pick must get right: legal drafts, fair comparisons, lineups."""

import numpy as np
import pandas as pd
import pytest

from fftools.draft import (
    empty_spots,
    fill_mock,
    pick_to_wait_for,
    snake_picks,
    suggestions,
)
from fftools.simulate import ORDER, Draft, Pool, lineup_points, play_out, try_picks

SLOT, ROUNDS = 6, 14
SHARE = {"RB": 60, "WR": 70, "QB": 26, "TE": 24, "K": 14, "D/ST": 14}


@pytest.fixture
def players() -> pd.DataFrame:
    """A made-up board: positions mixed through the ADP, worth less as it goes on."""
    rng = np.random.default_rng(3)
    skill = [p for p in ("RB", "WR", "QB", "TE") for _ in range(SHARE[p])]
    order = [*rng.permutation(skill), *["K", "D/ST"] * 14]
    table = pd.DataFrame({"position": order})
    table["adp_rank"] = np.arange(1.0, len(table) + 1)
    table["player"] = [f"Player {n}" for n in range(len(table))]
    table["label"] = table["player"] + " (" + table["position"] + ")"
    table["value_avg"] = (120 * np.exp(-table["adp_rank"] / 50)).where(
        ~table["position"].isin(["K", "D/ST"])
    )
    table["value_high"] = table["value_avg"] * 2
    return table


def even_pool(players: pd.DataFrame) -> Pool:
    """One past player each: worth his value every week."""
    weeks = np.repeat(players["value_avg"].fillna(0).to_numpy("f4")[:, None], 17, 1)
    count = players["value_avg"].notna().to_numpy(int)
    places = np.arange(len(players))[:, None]
    free = np.ones(4, "f4")
    return Pool(weeks, weeks, places, count, np.ones(len(players), "f4"), free, free)


def test_finished_drafts_are_legal(players):
    picks = fill_mock([], players, 19, ROUNDS, 1)
    draft = Draft(players, picks, SLOT, ROUNDS)
    first = np.full(20, np.flatnonzero(~draft.taken)[0])
    teams = draft.finish(first, draft.rooms(20, np.random.default_rng(0)))
    assert teams.shape == (20, ROUNDS)
    already = {draft.number[label] for label in picks}
    for team in teams:
        assert len(set(team)) == ROUNDS  # nobody twice
        assert not already & set(team[1:])  # nobody another team already had
        have = players.iloc[team]
        assert empty_spots(have) == ([], [])
        assert (have["position"] == "QB").sum() == 1


@pytest.mark.parametrize("number", [1, 2, 4, 7, 10])
def test_autopilot_takes_the_top_suggestion(players, number):
    now = snake_picks(SLOT)[number - 1]
    picks = fill_mock([], players, now, ROUNDS, number)
    draft = Draft(players, picks, SLOT, ROUNDS)
    coming = [n for n in snake_picks(SLOT) if n >= now]
    chosen = draft._my_pick(
        draft.taken[None], draft.counts[draft.slot][None], now, coming
    )
    left = players[~players["label"].isin(picks) & players["value_avg"].notna()]
    later = pick_to_wait_for(coming, now)
    top = suggestions(left, players.iloc[draft.mine], now, now, later).iloc[0]
    assert players["label"][chosen[0]] == top["label"]


def test_early_suggestions_go_in_adp_order(players):
    left = players[players["value_avg"].notna()].copy()
    mine = players.iloc[0:0]
    early = suggestions(left, mine, 13, 13, 36)
    assert early["adp_rank"].iloc[0] == left["adp_rank"].min()
    assert early["adp_rank"].head(3).is_monotonic_increasing
    # From round 3 what waiting costs decides, so somebody else can be first.
    left.loc[left["position"] == "TE", "value_avg"] *= 5
    assert suggestions(left, mine, 25, 25, 48)["position"].iloc[0] == "TE"
    assert suggestions(left, mine, 13, 13, 36)["adp_rank"].iloc[0] == 1


def test_autopilot_follows_the_plan(players):
    wanted = players[players["position"] == "TE"]["label"].iloc[8]
    plan = {"2": {"positions": [], "players": [wanted]}}
    draft = Draft(players, [], SLOT, ROUNDS, plan)
    second = snake_picks(SLOT)[1]
    coming = snake_picks(SLOT)[1:]
    counts = draft.counts[draft.slot][None]
    chosen = draft._my_pick(draft.taken[None], counts, second, coming)
    assert players["label"][chosen[0]] == wanted
    gone = draft.taken.copy()
    gone[draft.number[wanted]] = True
    assert draft._my_pick(gone[None], counts, second, coming)[0] != chosen[0]


def test_better_player_comes_out_ahead_and_order_does_not_matter(players):
    draft = Draft(players, [], 1, ROUNDS)
    same = players[players["position"] == "WR"]["label"]
    labels = [same.iloc[0], same.iloc[25]]
    table = try_picks(draft, labels, even_pool(players), runs=30, seasons=2)
    assert table.index[0] == labels[0]
    turned = try_picks(draft, labels[::-1], even_pool(players), runs=30, seasons=2)
    pd.testing.assert_frame_equal(table, turned)


def test_likely_later_picks(players):
    wanted = players[players["position"] == "TE"]["label"].iloc[8]
    plan = {"2": {"positions": [], "players": [wanted]}}
    draft = Draft(players, [], 1, ROUNDS, plan)
    labels = players["label"].head(2).tolist()
    table = try_picks(draft, labels, even_pool(players), runs=30, seasons=1)
    for then in table["then"]:
        assert [number for number, *_ in then] == [2, 3, 4]
        assert (then[0][1], then[0][3]) == ("TE", wanted)
        assert all(0 < share <= 1 for _, _, share, _ in then)


def test_player_without_adp_still_fills_his_spot(players):
    draft = Draft(players, ["Somebody New (QB)"], 1, ROUNDS)
    assert draft.counts[0, ORDER.index("QB")] == 1
    assert draft.mine == []


def test_lineup_starts_the_highest_projected_and_fills_holes():
    names = ["QB", "RB", "RB", "RB", "WR", "TE"]
    position = np.array([[ORDER.index(name) for name in names]])
    projected = np.array([20, 15, 12, 10, 14, 0], "f4")[None, :, None]
    points = np.array([10, 1, 2, 4, 8, 99], "f4")[None, :, None]
    free_points = np.array([3, 5, 7, 6], "f4")  # RB, WR, QB, TE
    free_projected = np.array([8, 9, 7, 6], "f4")
    none = np.zeros((1, 1))
    pool = Pool(none, none, none, none, none, free_points, free_projected)
    # The tight end is out, so a pickup starts. So does one at receiver. The third
    # RB is projected above any other flex.
    total = lineup_points(points, projected, position, pool)
    assert total[0, 0] == 10 + 1 + 2 + 8 + 5 + 6 + 4


def test_nobody_scores_like_free_pickups(players):
    pool = even_pool(players)
    draws = np.zeros((1, 1, len(players)), "f4")
    empty = np.array([[-1, -1]])
    draft = Draft(players, [], 1, ROUNDS)
    assert play_out(empty, draws, draft.position, pool)[0, 0] == 7
