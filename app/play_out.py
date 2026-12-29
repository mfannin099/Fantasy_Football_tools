"""Play it out: what each pick leads to, on the live draft screen.

The numbers come from fftools/simulate.py.
"""

import json

import pandas as pd
import streamlit as st
from shared import fit

from fftools import paths
from fftools.simulate import RUNS, SEASONS, Draft, Pool, season_pool, try_picks

LAST_ROUND = 8  # later picks rarely start, so they hardly change the points
PLAYERS = 5  # to compare


@st.cache_resource(max_entries=3)
def _pool(season: int, stamps: tuple[float, ...]) -> tuple[pd.DataFrame, Pool]:
    """A season's players with ADP, and the past seasons theirs are drawn from."""
    board = pd.read_csv(paths.DRAFT_BOARD_CSV)
    players = board[board["season"] == season].sort_values("adp_rank")
    label = players["player"] + " (" + players["position"] + ")"
    players = players.assign(label=label).drop_duplicates("label")
    weekly = pd.read_csv(paths.WEEKLY_POINTS_CSV)
    drafts = pd.read_csv(paths.LEAGUE_DRAFTS_CSV)
    return players, season_pool(players, board, weekly, drafts)


@st.cache_data(max_entries=200, show_spinner="Playing it out...")
def _results(
    season: int,
    drafted: list[str],
    labels: list[str],
    slot: int,
    rounds: int,
    plan: str,
    stamps: tuple[float, ...],
) -> pd.DataFrame:
    players, pool = _pool(season, stamps)
    draft = Draft(players, drafted, slot, rounds, json.loads(plan))
    return try_picks(draft, labels, pool)


def _names(names: list[str]) -> str:
    return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]]))


def show(
    season: int,
    drafted: list[str],
    labels: list[str],
    slot: int,
    rounds: int,
    plan: dict[str, dict],
) -> None:
    """Compare taking each of `labels` now. `drafted` is every pick before this one."""
    files = (paths.DRAFT_BOARD_CSV, paths.WEEKLY_POINTS_CSV, paths.LEAGUE_DRAFTS_CSV)
    if len(labels) < 2 or not all(file.exists() for file in files):
        return
    stamps = tuple(file.stat().st_mtime for file in files)
    table = _results(
        season, drafted, labels[:PLAYERS], slot, rounds, json.dumps(plan), stamps
    )
    names = [label.rsplit(" (", 1)[0] for label in table.index]
    close = [name for name, near in zip(names, table["close"]) if near]
    st.markdown("**Play it out**")
    if len(close) > 1:
        st.markdown(f"Too close to call: **{_names(close)}**. Take who you like best.")
    else:
        ahead = table["behind"].iloc[1]
        st.markdown(
            f"**{names[0]}** leaves you with the best team, by {ahead:.1f} points a week."
        )
    st.dataframe(
        pd.DataFrame(
            {
                "Take now": table.index,
                "Points": table["points"],
                "Then usually": table["then"].map(", ".join),
                "Range": [
                    f"{low:.0f} to {high:.0f}"
                    for low, high in zip(table["low"], table["high"])
                ],
            }
        ),
        hide_index=True,
        height=fit(len(table)),
        column_config={
            "Points": st.column_config.NumberColumn(
                format="%.1f",
                help="What your starters average a week, without the kicker and defense.",
            ),
            "Then usually": st.column_config.TextColumn(
                help="The position you most often take with each of your next picks: "
                "your plan's, or the top suggestion's."
            ),
            "Range": st.column_config.TextColumn(
                help="Points a week in a bad and a great season: one in ten is worse, "
                "and one in ten better."
            ),
        },
    )
    st.caption(
        f"The rest of the draft, {RUNS} times for each player, and {SEASONS} seasons "
        "with each team. A second opinion: on our 2022-2026 drafts it did about a point "
        "a week better than the top suggestion, but no better than drafting by ADP."
    )
