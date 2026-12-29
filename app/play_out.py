"""Play it out: what each pick leads to, on the live draft screen.

The numbers come from fftools/simulate.py.
"""

import html
import json

import pandas as pd
import streamlit as st
from shared import position_tag

from fftools import paths
from fftools.simulate import (
    RUNS,
    SEASONS,
    WEEKS,
    Draft,
    Pool,
    season_pool,
    try_picks,
)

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


def _name(label: str) -> str:
    return label.rsplit(" (", 1)[0]


def _short(label: str) -> str:
    first, _, rest = _name(label).partition(" ")
    return f"{first[0]}. {rest}" if rest else first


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
    names = [_name(label) for label in table.index]
    close = [name for name, near in zip(names, table["close"]) if near]
    fewer = [round(gap * WEEKS) for gap in table["behind"]]
    st.markdown("**Play it out: the team each pick leads to**")
    if len(close) > 1:
        st.markdown(
            f"Too close to call: **{_names(close)}**. Choose by who you'd get next."
        )
    else:
        st.markdown(
            f"**{names[0]}** leaves you with the best team, by about {fewer[1]} points "
            "over the season."
        )
    rounds = [number for number, *_ in table["then"].iloc[0]]
    heads = ["Take now", "Season points", *(f"Then round {n}" for n in rounds)]
    rows = []
    for label, behind, then in zip(table.index, fewer, table["then"]):
        position = label.rsplit("(", 1)[1].rstrip(")")
        cells = [
            f"{position_tag(position)}<b>{html.escape(_name(label))}</b>",
            f"{behind} fewer" if behind else "Most",
        ]
        for _, usual, share, who in then:
            cells.append(
                f"{position_tag(usual)}{share:.0%}<small>like "
                f"{html.escape(_short(who))}</small>"
            )
        rows.append("".join(f"<td>{cell}</td>" for cell in cells))
    st.html(
        '<table class="ahead"><tr>'
        + "".join(f"<th>{head}</th>" for head in heads)
        + "</tr>"
        + "".join(f"<tr>{row}</tr>" for row in rows)
        + "</table>"
    )
    st.caption(
        "**Season points:** how many fewer your starters score over a season than with "
        "the best choice here. **Then round...:** the position you usually take next, "
        "how often, and the one you most often get. From finishing the draft "
        f"{RUNS} times for each player and playing {SEASONS} seasons with each team. On "
        "our 2022-2026 drafts it did about as well as the top suggestion, no better."
    )
