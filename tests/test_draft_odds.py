"""What the draft board must get right: the odds, projections and dated copies."""

import importlib

import numpy as np
import pandas as pd

from fftools.busts import projection_ranks, projections, signs
from fftools.draft import chance_left, pick_to_wait_for, snake_picks


def ranked(*players: tuple[float, str]) -> pd.DataFrame:
    return pd.DataFrame(players, columns=["adp_rank", "position"])


def adp_table(season: int, espn: list[float], rotowire: list[float]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "season": season,
            "position": "RB",
            "projected_points": espn,
            "rotowire_points": rotowire,
        }
    )


def test_snake_picks_turn_around():
    assert snake_picks(1)[:3] == [1, 24, 25]
    assert snake_picks(12)[:3] == [12, 13, 36]


def test_second_pick_of_a_pair_is_not_waited_for():
    assert pick_to_wait_for([1, 24, 25, 48], 24) == 48


def test_odds_fall_as_the_pick_gets_later():
    player = ranked((60, "WR"))
    odds = [chance_left(player, 40, pick).iloc[0] for pick in (40, 50, 60, 80)]
    assert odds[0] == 1
    assert odds == sorted(odds, reverse=True)
    assert odds[-1] > 0


def test_later_on_quarterbacks_last_longer_and_tight_ends_shorter():
    late = chance_left(ranked((100, "QB"), (100, "WR"), (100, "TE")), 85, 105)
    assert late[0] > late[1] > late[2]


def test_position_makes_no_difference_early():
    early = chance_left(ranked((30, "QB"), (30, "WR"), (30, "TE")), 20, 32)
    assert early.nunique() == 1


def test_no_adp_gives_no_odds_and_one_player_works():
    assert chance_left(ranked((np.nan, "QB")), 1, 20).isna().all()
    one = ranked((50, "TE")).iloc[0].to_frame().T  # mixed types, as the app passes
    assert 0 < chance_left(one, 30, 50).iloc[0] < 1


def test_rotowire_fills_in_only_for_a_season_without_espn():
    both = adp_table(2025, [200, np.nan], [100, 150])
    only_rotowire = adp_table(2026, [np.nan, np.nan], [100, 150])
    table = pd.concat([both, only_rotowire], ignore_index=True)
    assert projections(table).fillna(-1).tolist() == [200, -1, 100, 150]
    assert projection_ranks(table).fillna(-1).tolist() == [1, -1, 2, 1]


def test_projected_below_cost_is_blank_without_a_projection():
    nfl = pd.DataFrame(
        {
            "season": 2025,
            "espn_id": [1.0, 2.0, 3.0],
            "position": "RB",
            "ppg": 10.0,
            "games": 17,
            "season_games": 17,
            "birth_date": "2000-01-01",
            "rookie_season": 2022,
            "team": "DET",
            "first_team": "DET",
            "carries": 100,
            "receptions": 10,
        }
    )
    players = pd.DataFrame(
        {
            "season": 2026,
            "player_id": [1, 2, 3],
            "position": "RB",
            "adp_pos_rank": 5.0,
            "proj_rank": [11.0, 10.0, np.nan],
        }
    )
    flags = signs(players, nfl)["proj_lower"]
    assert flags.fillna(-1).tolist() == [1, 0, -1]


def test_dated_copy_keeps_rotowire_and_earlier_copies(tmp_path, monkeypatch):
    step1 = importlib.import_module("scripts.1_get_data")
    file = tmp_path / "copies.csv"
    monkeypatch.setattr(step1, "BOARD_SNAPSHOTS_CSV", file)
    # An earlier copy, from before RotoWire's were kept.
    old = {"season": 2027, "player_id": 1, "snapshot_date": "2026-12-01"}
    pd.DataFrame([old]).to_csv(file, index=False)
    season = pd.DataFrame(
        {
            "season": [2027],
            "player_id": [1],
            "player": ["A Player"],
            "position": ["RB"],
            "adp": [1.2],
            "adp_rank": [1.0],
            "projected_points": [np.nan],
            "rotowire_points": [310.5],
            "actual_points": [0.0],
        }
    )
    step1.snapshot(season)
    step1.snapshot(season)  # the same day again replaces its copy
    copies = pd.read_csv(file)
    assert len(copies) == 2
    assert copies["rotowire_points"].fillna(-1).tolist() == [-1, 310.5]
