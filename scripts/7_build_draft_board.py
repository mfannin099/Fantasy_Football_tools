"""Step 7 of 8: the draft board for every season, for the app.

  output/7_draft_board.csv   one row per player with ADP, per season: his cost,
                             his projected rank, his tier, what players like him
                             returned and how often they busted, his warning
                             signs, and (once the season is over) how he did

Prints a check of the board on seasons it didn't learn from, and the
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
from fftools.paths import ADP_CSV, BYE_WEEKS_CSV, DRAFT_BOARD_CSV, NFL_SEASONS_CSV
from fftools.progress import step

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
        f"\nValues come from the finished seasons ({learned[0]}-{learned[-1]}), each"
        "\nseason's board leaving itself out."
    )


def by_band(done: pd.DataFrame, expected: str, actual: pd.Series, bins: list) -> None:
    """How often something happened, by how likely the board said it was."""
    bands = pd.cut(done[expected], bins, include_lowest=True)
    table = (
        done.assign(actual=actual.astype(float))
        .groupby(bands, observed=True)
        .agg(
            players=("actual", "size"),
            expected=(expected, "mean"),
            actual=("actual", "mean"),
        )
    )
    table.index = [f"{max(b.left, 0):.0%}-{b.right:.0%}" for b in table.index]
    print(
        table.to_string(
            formatters={"expected": "{:.0%}".format, "actual": "{:.0%}".format}
        )
    )


def check(board: pd.DataFrame) -> None:
    heading("2. DOES THE BOARD HOLD UP? (finished seasons, each left out of its own)")
    done = board[
        board["season_over"]
        & board["position"].isin(POSITIONS)
        & board["value_avg"].notna()
    ]
    groups = {pos: done[done["position"] == pos] for pos in POSITIONS}
    groups["Rounds 1-3"] = done[done["adp_rank"] <= EARLY_PICKS]
    groups["All"] = done
    rows = [
        {
            "": name,
            "players": len(group),
            "average expected": f"{group['value_avg'].mean():.0f}",
            "average actual": f"{group['value'].mean():.0f}",
            "above high end": f"{(group['value'] > group['value_high']).mean():.0%}",
        }
        for name, group in groups.items()
    ]
    print(pd.DataFrame(rows).to_string(index=False))
    print(f"\n'Above high end' should be near {1 - HIGH:.0%}.")
    print("\nBeat a free pickup, by how likely players like him were to:")
    by_band(done, "useful_rate", done["value"] > 0, [0, 0.2, 0.4, 0.6, 0.8, 1])
    print("\nBusted, by how likely players like him were to:")
    by_band(done, "bust_rate", done["bust"], [0, 0.25, 0.4, 1])
    tier_check(done[done["round"] <= 9])


def tier_check(done: pd.DataFrame) -> None:
    """How often the higher player outscored the lower one, by tiers apart."""
    pairs = done.merge(done, on=["season", "position"], suffixes=("", "_low"))
    pairs = pairs[
        (pairs["value_avg"] > pairs["value_avg_low"])
        & (pairs["value"] != pairs["value_low"])
    ]
    apart = (pairs["tier_low"] - pairs["tier"]).clip(upper=2)
    won = (pairs["value"] > pairs["value_low"]).groupby(apart).mean()
    print("\nHow often the higher player of two scored more (rounds 1-9):")
    for tiers, label in enumerate(["same tier", "one tier apart", "two or more"]):
        print(f"  {label:<15} {won.get(tiers, float('nan')):.0%}")


def rookies(board: pd.DataFrame) -> None:
    newest = board[board["season"] == board["season"].max()]
    early = newest[newest["rookie"].eq(True) & (newest["round"] <= 6)]
    season = int(newest["season"].iloc[0])
    heading(f"3. ROOKIES IN ROUNDS 1-6 OF THE {season} BOARD ({len(early)})")
    if early.empty:
        print("None yet.")
        return
    show = early[
        ["player", "position", "adp_rank", "tier", "value_avg", "value_high"]
        + ["useful_rate", "bust_rate"]
    ].rename(
        columns={
            "adp_rank": "ADP rank",
            "value_avg": "average",
            "value_high": "high end",
            "useful_rate": "useful",
            "bust_rate": "bust rate",
        }
    )
    percent = "{:.0%}".format
    print(
        show.to_string(
            index=False, formatters={"useful": percent, "bust rate": percent}
        )
    )
    print(
        "\nAverage and high end: points above a free pickup that players with his ADP"
        "\nand position returned. Useful: the share who beat a free pickup. A rookie is"
        "\njudged from his cost, the same way a veteran is."
    )


@step(7, "Building the draft board")
def main() -> None:
    if not (NFL_SEASONS_CSV.exists() and BYE_WEEKS_CSV.exists()):
        sys.exit("Run step 6 first: it saves the NFL files this needs to data/.")
    board = draft_board(
        pd.read_csv(ADP_CSV), pd.read_csv(NFL_SEASONS_CSV), pd.read_csv(BYE_WEEKS_CSV)
    )
    coverage(board)
    check(board)
    rookies(board)
    DRAFT_BOARD_CSV.parent.mkdir(exist_ok=True)
    board.to_csv(DRAFT_BOARD_CSV, index=False)
    print(
        f"\nSaved {len(board)} rows to output/{DRAFT_BOARD_CSV.name}. "
        "Next: uv run scripts/8_after_the_draft.py"
    )


if __name__ == "__main__":
    main()
