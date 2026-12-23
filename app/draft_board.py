"""Draft board: who to take now, and who can wait until your next pick.

Reads step 7's board. Plan a pick ahead of time, or turn on Live draft and mark
players as they go. Your slot and the marked players are saved to data/, so a
refresh or a visit to another page doesn't lose them.
"""

import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from fftools import paths
from fftools.board import TIER_GAP
from fftools.busts import POSITIONS
from fftools.draft import (
    ROUNDS,
    best_left,
    chance_left,
    pick_to_wait_for,
    snake_picks,
)
from fftools.lineup import TEAMS

FIRST_LEAGUE_SEASON = 2022
SYMBOLS = {"RB": "circle", "WR": "square", "QB": "triangle-up", "TE": "diamond"}


def palette() -> dict[str, str]:
    """Chart colors for the current light or dark theme."""
    if st.context.theme.type == "dark":
        return {
            "RB": "#338ced",
            "WR": "#e76624",
            "QB": "#00a888",
            "TE": "#d28e05",
            "line": "#9c9c9c",
        }
    return {
        "RB": "#257de0",
        "WR": "#f47230",
        "QB": "#00b894",
        "TE": "#f2a600",
        "line": "#666666",
    }


@st.cache_data
def load(stamp: float) -> pd.DataFrame:
    """The QBs, RBs, WRs and TEs on step 7's board. `stamp` reloads a new one."""
    board = pd.read_csv(paths.DRAFT_BOARD_CSV)
    board = board[
        board["position"].isin(POSITIONS)
        & board["value_avg"].notna()
        & (board["season"] >= FIRST_LEAGUE_SEASON)
    ].copy()
    board["label"] = board["player"] + " (" + board["position"] + ")"
    return board


def saved() -> dict:
    """Your slot, whether the draft is live, and players taken by season."""
    if not paths.TAKEN_JSON.exists():
        return {}
    return json.loads(paths.TAKEN_JSON.read_text())


def save(**changes: object) -> None:
    paths.TAKEN_JSON.write_text(json.dumps({**saved(), **changes}, indent=1))


def save_setting(name: str) -> None:
    save(**{name: st.session_state[name]})


def save_marks(season: int) -> None:
    """Keep this season's marks on disk."""
    marks = {
        "taken": st.session_state[f"taken_{season}"],
        "other": st.session_state[f"other_{season}"],
    }
    save(**{str(season): marks})


def tick(season: int, table_key: str, labels: list[str]) -> None:
    """Move the rows just ticked in the board to the taken list."""
    edits = st.session_state[table_key]["edited_rows"]
    ticked = [labels[int(row)] for row, edit in edits.items() if edit.get("Taken")]
    st.session_state[f"taken_{season}"] = st.session_state[f"taken_{season}"] + ticked
    save_marks(season)


def clear(season: int) -> None:
    st.session_state[f"taken_{season}"] = []
    st.session_state[f"other_{season}"] = 0
    save_marks(season)


def drop_off_chart(left: pd.DataFrame, picks: list[int], c: dict) -> go.Figure:
    """Average value of the players left at each position, by ADP rank."""
    fig = go.Figure()
    left = left[left["adp_rank"] <= ROUNDS * TEAMS].sort_values("adp_rank")
    for position, symbol in SYMBOLS.items():
        rows = left[left["position"] == position]
        fig.add_scatter(
            x=rows["adp_rank"],
            y=rows["value_avg"],
            mode="lines+markers",
            name=position,
            line={"color": c[position], "width": 2},
            marker={"symbol": symbol, "size": 8},
            customdata=rows[["player", "tier"]],
            hovertemplate=(
                f"<b>%{{customdata[0]}}</b> ({position}, tier %{{customdata[1]}})<br>"
                "ADP rank %{x:.0f}, average value %{y:.0f}<extra></extra>"
            ),
        )
    for pick in picks:
        fig.add_vline(
            pick, line_width=1, line_dash="dot", line_color=c["line"], layer="below"
        )
    fig.update_layout(
        height=380,
        margin={"t": 40, "b": 10, "l": 10, "r": 10},
        legend={"orientation": "h", "y": 1.1, "x": 0},
        xaxis={"title": "ADP rank", "showgrid": False},
        yaxis={"title": "Average value", "rangemode": "tozero"},
    )
    return fig


if not paths.DRAFT_BOARD_CSV.exists():
    st.error(
        f"Run step 7 first. Missing: {paths.DRAFT_BOARD_CSV.name}",
        icon=":material/error:",
    )
    st.stop()

board = load(paths.DRAFT_BOARD_CSV.stat().st_mtime)
c = palette()

for name, default in [("slot", 1), ("live", False)]:
    if name not in st.session_state:
        st.session_state[name] = saved().get(name, default)
with st.sidebar:
    season = st.selectbox("Season", sorted(board["season"].unique(), reverse=True))
    slot = st.selectbox(
        "Your draft slot",
        range(1, TEAMS + 1),
        key="slot",
        on_change=save_setting,
        args=("slot",),
    )
    live = st.toggle(
        "Live draft",
        key="live",
        on_change=save_setting,
        args=("live",),
        help="Mark players as taken as the draft goes on.",
    )

st.title("Draft board")
players = board[board["season"] == season].sort_values(["adp_rank", "player"])
picks = snake_picks(slot)

# --- Where the draft stands -------------------------------------------------
if live:
    taken_key, other_key = f"taken_{season}", f"other_{season}"
    if taken_key not in st.session_state or other_key not in st.session_state:
        marks = saved().get(str(season), {"taken": [], "other": 0})
        known = set(players["label"])
        st.session_state[taken_key] = [p for p in marks["taken"] if p in known]
        st.session_state[other_key] = marks["other"]
    with st.sidebar:
        st.multiselect(
            "Players taken",
            players["label"],
            key=taken_key,
            on_change=save_marks,
            args=(season,),
            help="Type a name, or tick players in the board. Remove one to undo.",
        )
        st.number_input(
            "Other picks made",
            min_value=0,
            max_value=ROUNDS * TEAMS,
            key=other_key,
            on_change=save_marks,
            args=(season,),
            help="Kickers, defenses and anyone not on the board, so the pick "
            "number stays right.",
        )
        st.button("Clear all", on_click=clear, args=(season,))
    left = players[~players["label"].isin(st.session_state[taken_key])]
    current = len(st.session_state[taken_key]) + st.session_state[other_key] + 1
else:
    with st.sidebar:
        current = st.selectbox(
            "Plan for pick",
            picks,
            format_func=lambda pick: f"{pick} (round {picks.index(pick) + 1})",
        )
    left = players[players["adp_rank"] >= current]

coming = [pick for pick in picks if pick >= current]
if not coming or left.empty:
    st.info("Your draft is over: you have no picks left.")
    st.stop()
now = coming[0]
later = pick_to_wait_for(coming, now)

if live:
    turn = "You're on the clock" if now == current else f"Your next pick is {now}"
    st.markdown(f"**Pick {current}.** {turn}.")
else:
    st.markdown(
        f"**Planning pick {now}.** Assumes everyone with an earlier ADP is gone."
    )

# --- Take now or wait -------------------------------------------------------
if later is None:
    st.info("You have no later pick to wait for.")
else:
    st.subheader(f"Take now or wait until pick {later}?")
    if now + 1 in coming:
        st.markdown(
            f"You also pick at {now + 1}, right after this one, so take two of these."
        )
    rows = []
    for position in POSITIONS:
        group = left[left["position"] == position]
        if group.empty:
            continue
        value, name = best_left(group, chance_left(group["adp_rank"], current, now))
        wait_value, wait_name = best_left(
            group, chance_left(group["adp_rank"], current, later)
        )
        rows.append((value - wait_value, position, name, wait_name))
    # Halves round up, as they do in the board below.
    values = (left.set_index("player")["value_avg"] + 0.5).astype(int)
    for col, (cost, position, name, wait_name) in zip(
        st.columns(len(rows)), sorted(rows, reverse=True)
    ):
        with col.container(border=True):
            st.metric(f"{position}: waiting costs", f"{cost:.0f}")
            for when, who in [(now, name), (later, wait_name)]:
                worth = f", {values[who]}" if who in values.index else ""
                st.caption(f"Best at {when}: {who}{worth}")
    st.caption(
        "Waiting costs: average value lost by leaving the position until pick "
        f"{later}, over everyone who might still be there. The names are the most "
        "likely best player at each pick. Use it as a guide: in our 2022-2025 "
        "drafts, always taking the position with the highest cost did about as well "
        "as drafting straight by ADP. Plan on a kicker and defense with your last "
        "two picks; they aren't on this board."
    )

# --- Drop-offs --------------------------------------------------------------
st.subheader("Where each position drops off")
st.plotly_chart(drop_off_chart(left, coming, c), width="stretch")
st.caption("Each mark is a player still on the board. Dotted lines are your picks.")

# --- The board --------------------------------------------------------------
st.subheader("Board")
position = st.segmented_control(
    "Position", ["All", *POSITIONS], default="All", label_visibility="collapsed"
)
shown = left if position in (None, "All") else left[left["position"] == position]
table = pd.DataFrame(
    {
        "Player": shown["player"],
        "Pos": shown["position"],
        "Tier": shown["tier"],
        "ADP": shown["adp"],
        "Average": shown["value_avg"],
        "High end": shown["value_high"],
        "Useful": shown["useful_rate"] * 100,
        "Bust": shown["bust_rate"] * 100,
        "Warning signs": shown["warning_signs"].fillna(""),
    }
).reset_index(drop=True)
percent = st.column_config.NumberColumn(format="%.0f%%")
columns = {
    "ADP": st.column_config.NumberColumn(format="%.1f"),
    "Average": st.column_config.NumberColumn(format="%.0f"),
    "High end": st.column_config.NumberColumn(format="%.0f"),
    "Useful": percent,
    "Bust": percent,
    "Warning signs": st.column_config.TextColumn(width="medium"),
}
if later is not None:
    lasts = f"Lasts to {later}"
    odds = chance_left(shown["adp_rank"], current, later) * 100
    table.insert(4, lasts, odds.to_numpy())
    columns[lasts] = percent
if live:
    table.insert(0, "Taken", False)
    # A new key after every mark, so old ticks don't land on the wrong row.
    key = f"board_{season}_{position}_{current}_{len(shown)}"
    st.data_editor(
        table,
        hide_index=True,
        height=600,
        key=key,
        disabled=[name for name in table.columns if name != "Taken"],
        column_config=columns,
        on_change=tick,
        args=(season, key, shown["label"].tolist()),
    )
else:
    st.dataframe(table, hide_index=True, height=600, column_config=columns)
st.caption(
    "Average, High end, Useful and Bust describe players with a similar ADP at his "
    "position since 2018, not him in particular. Average: their points above a free "
    "pickup. High end: what the top tenth reached. Useful: the share who beat a free "
    "pickup. Bust: the share who finished 12 or more places below their cost. Tier: "
    f"players within {TIER_GAP} points of the best in it, who are close to a coin "
    "flip against each other. Lasts: his odds of being there at that pick, "
    "based on how closely our league follows ADP."
)
if players["projected_points"].isna().all():
    st.caption(
        f"ESPN's {season} preseason projections weren't saved, so the 'ESPN "
        "below cost' warning sign is missing."
    )
