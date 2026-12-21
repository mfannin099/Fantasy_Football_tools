"""Step 7 of 7: the draft board for every season, for the app's planner and mock draft.

  output/7_draft_board.csv   one row per player with ADP, per season: his cost,
                             ESPN's rank, his range of outcomes, the bust rate
                             of players like him, his warning signs, and (once
                             the season is over) how he did

Prints a check of the ranges on seasons they didn't learn from, and the
rookies on the newest board.

Reads step 1's ADP and projections and step 6's NFL player seasons, so run
those first. Run it again whenever step 1 has new ADP: in August, and on draft
morning. docs/data-dictionary.md explains every column.

    uv run scripts/7_build_draft_board.py    # a few seconds
"""

import sys

import pandas as pd

from fftools.board import HIGH, draft_board
from fftools.busts import EARLY_PICKS, POSITIONS
from fftools.paths import ADP_CSV, DRAFT_BOARD_CSV, NFL_SEASONS_CSV

WIDTH = 78


def heading(title: str) -> None:
    print(f"\n{'=' * WIDTH}\n{title}\n{'=' * WIDTH}")


def coverage(board: pd.DataFrame) -> None:
    heading("1. THE BOARD")
    learned = sorted(board.loc[board["season_over"], "season"].unique())
    for season, group in board.groupby("season"):
        state = "finished" if group["season_over"].all() else "not finished"
        print(f"  {season}: {len(group)} players with ADP ({state})")
    print(
        f"\nRanges come from the finished seasons ({learned[0]}-{learned[-1]}), each"
        "\nseason's board leaving itself out."
    )


def check(board: pd.DataFrame) -> None:
    heading("2. DO THE RANGES HOLD UP? (finished seasons, each left out of its own)")
    done = board[
        board["season_over"]
        & board["position"].isin(POSITIONS)
        & board["value_mid"].notna()
    ]
    groups = {pos: done[done["position"] == pos] for pos in POSITIONS}
    groups["Rounds 1-3"] = done[done["adp_rank"] <= EARLY_PICKS]
    groups["All"] = done
    rows = []
    for name, group in groups.items():
        # Where the middle is 0, half or more returned nothing, so "above the
        # middle" can't reach 50%; those players are left out of that column.
        scored = group[group["value_mid"] > 0]
        rows.append(
            {
                "": name,
                "players": len(group),
                "above high": f"{(group['value'] > group['value_high']).mean():.0%}",
                "above middle": f"{(scored['value'] > scored['value_mid']).mean():.0%}",
            }
        )
    print(pd.DataFrame(rows).to_string(index=False))
    print(
        f"\n'Above high' should be near {1 - HIGH:.0%} and 'above middle' near 50%"
        "\n(among players whose middle is above 0)."
    )
    # Overall, expected and actual bust rates match by construction, so the
    # test is whether players expected to bust more did.
    bands = pd.cut(done["bust_rate"], [0, 0.25, 0.4, 1], include_lowest=True)
    by_band = done.groupby(bands, observed=True).agg(
        players=("bust", "size"),
        expected=("bust_rate", "mean"),
        actual=("bust", lambda b: b.astype(float).mean()),
    )
    by_band.index = ["under 25%", "25-40%", "40% or more"][: len(by_band)]
    print("\nBust rate, by how likely players like him were to bust:")
    print(
        by_band.to_string(
            formatters={"expected": "{:.0%}".format, "actual": "{:.0%}".format}
        )
    )


def rookies(board: pd.DataFrame) -> None:
    newest = board[board["season"] == board["season"].max()]
    early = newest[newest["rookie"].eq(True) & (newest["round"] <= 6)]
    season = int(newest["season"].iloc[0])
    heading(f"3. ROOKIES IN ROUNDS 1-6 OF THE {season} BOARD ({len(early)})")
    if early.empty:
        print("None yet.")
        return
    show = early[
        ["player", "position", "adp_rank", "value_low", "value_mid", "value_high"]
        + ["bust_rate"]
    ].rename(
        columns={
            "adp_rank": "ADP rank",
            "value_low": "low",
            "value_mid": "middle",
            "value_high": "high",
            "bust_rate": "bust rate",
        }
    )
    print(show.to_string(index=False, formatters={"bust rate": "{:.0%}".format}))
    print(
        "\nLow, middle and high: points above a free pickup that players with his"
        "\nADP and position returned. A rookie's range comes from his cost, the same"
        "\nway a veteran's does."
    )


def main() -> None:
    if not NFL_SEASONS_CSV.exists():
        sys.exit("Run step 6 first: it saves data/6_nfl_player_seasons.csv.")
    board = draft_board(pd.read_csv(ADP_CSV), pd.read_csv(NFL_SEASONS_CSV))
    coverage(board)
    check(board)
    rookies(board)
    DRAFT_BOARD_CSV.parent.mkdir(exist_ok=True)
    board.to_csv(DRAFT_BOARD_CSV, index=False)
    print(f"\nSaved {len(board)} rows to output/{DRAFT_BOARD_CSV.name}.")


if __name__ == "__main__":
    main()
