"""Draft board: plan your draft, then use it live on draft day.

Plan mode shows who is likely to be there at each of your picks. Live mode does
the same from the players really taken so far. Both ask one question: which
position do you lose the most on by waiting?

Reads step 7's board. Your slot and the marked players are saved to data/, so a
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
from fftools.lineup import FLEX_POSITIONS, STARTERS, TEAMS

FIRST_LEAGUE_SEASON = 2022
NAMES = {
    "RB": "Running back",
    "WR": "Wide receiver",
    "QB": "Quarterback",
    "TE": "Tight end",
}
SYMBOLS = {"RB": "circle", "WR": "square", "QB": "triangle-up", "TE": "diamond"}
PLAN, LIVE = "Plan my draft", "Live draft"
LAST_PICKS = 2  # yours, for a kicker and a defense
SMALL_COST = 10  # losing fewer points than this by waiting is close to nothing
STILL_THERE = 0.05  # the plan's list hides players less likely than this to last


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


def save_settings() -> None:
    save(slot=st.session_state["slot"], live=st.session_state["mode"] == LIVE)


def save_marks(season: int) -> None:
    """Keep this season's marks on disk."""
    names = ["mine", "taken", "other"]
    save(**{str(season): {n: st.session_state[f"{n}_{season}"] for n in names}})


def tick(season: int, table_key: str, labels: list[str]) -> None:
    """Move the rows just ticked in the list to your team or the taken players."""
    for row, edit in st.session_state[table_key]["edited_rows"].items():
        name = "mine" if edit.get("Mine") else "taken"
        if any(edit.values()):
            key = f"{name}_{season}"
            st.session_state[key] = [*st.session_state[key], labels[int(row)]]
    save_marks(season)


def clear(season: int) -> None:
    st.session_state[f"mine_{season}"] = []
    st.session_state[f"taken_{season}"] = []
    st.session_state[f"other_{season}"] = 0
    save_marks(season)


def points(value: float) -> int:
    """Whole points, halves up, as the player list shows them."""
    return int(value + 0.5)


def waiting(players: pd.DataFrame, current: int, now: int, later: int) -> pd.DataFrame:
    """For each position: the best player to expect now and later, and the cost."""
    rows = []
    for position in NAMES:
        group = players[players["position"] == position]
        if group.empty:
            continue
        (value, name), (wait_value, wait_name) = (
            best_left(group, chance_left(group["adp_rank"], current, pick))
            for pick in (now, later)
        )
        rows.append(
            {
                "position": position,
                "now": name,
                "now_points": points(value),
                "later": wait_name,
                "later_points": points(wait_value),
                "cost": points(value) - points(wait_value),
            }
        )
    return pd.DataFrame(rows).sort_values("cost", ascending=False, kind="stable")


def filled(mine: pd.DataFrame) -> list[str]:
    """QB and TE once you have one: you only start one of each."""
    have = mine["position"].value_counts()
    return [p for p in ("QB", "TE") if have.get(p, 0) >= STARTERS[p]]


def advice(costs: pd.DataFrame, later: int, skip: list[str]) -> str:
    """The comparison in one or two plain sentences."""
    open_costs = costs[~costs["position"].isin(skip)]
    if open_costs.empty:
        return "You already have a starter at every position left."
    top = open_costs.iloc[0]
    if top["cost"] < SMALL_COST:
        text = (
            "**No rush at any position.** Waiting costs little everywhere, so take "
            "the player you like best."
        )
    else:
        text = (
            f"**{NAMES[top['position']]} is the hardest to wait on.** Leave it until "
            f"pick {later} and you'd expect about {top['cost']} fewer points over "
            "the season."
        )
        calm = open_costs[open_costs["cost"] < SMALL_COST]["position"]
        if len(calm):
            text += f" {' and '.join(NAMES[p].lower() for p in calm).capitalize()} can wait."
    if skip:
        text += " You already have a " + " and a ".join(NAMES[p].lower() for p in skip)
        text += ", and you only start one" + (" of each." if len(skip) > 1 else ".")
    return text


def whole_plan(
    players: pd.DataFrame, positions: list[str], picks: list[int]
) -> pd.DataFrame:
    """One row per pick of yours: who to expect, and what to be quick on."""
    rows = []
    for number, pick in enumerate(picks, start=1):
        row = {"Round": number, "Pick": pick}
        if number > ROUNDS - LAST_PICKS:
            rows.append({**row, "Hardest to wait on": "Kicker or defense"})
            continue
        costs = waiting(players, 1, pick, pick_to_wait_for(picks, pick))
        top = costs.iloc[0]
        row["Hardest to wait on"] = (
            f"{NAMES[top['position']]} (-{top['cost']})"
            if top["cost"] >= SMALL_COST
            else "No rush"
        )
        for position, name, value in zip(
            costs["position"], costs["now"], costs["now_points"]
        ):
            row[NAMES[position]] = f"{name} ({value})"
        rows.append(row)
    order = ["Round", "Pick", "Hardest to wait on", *(NAMES[p] for p in positions)]
    return pd.DataFrame(rows).reindex(columns=order).fillna("")


def drop_off_chart(
    left: pd.DataFrame, positions: list[str], picks: list[int], c: dict
) -> go.Figure:
    """Extra points of the players left at each position, by when they usually go."""
    fig = go.Figure()
    left = left[left["adp_rank"] <= ROUNDS * TEAMS].sort_values("adp_rank")
    for position in positions:
        rows = left[left["position"] == position]
        fig.add_scatter(
            x=rows["adp_rank"],
            y=rows["value_avg"],
            mode="lines+markers",
            name=NAMES[position],
            showlegend=True,
            line={"color": c[position], "width": 2},
            marker={"symbol": SYMBOLS[position], "size": 8},
            customdata=rows[["player", "tier"]],
            hovertemplate=(
                f"<b>%{{customdata[0]}}</b> ({position}, tier %{{customdata[1]}})<br>"
                "Usually goes around pick %{x:.0f}<br>"
                "About %{y:.0f} extra points<extra></extra>"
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
        xaxis={"title": "Pick where the player usually goes", "showgrid": False},
        yaxis={"title": "Extra points over the season", "rangemode": "tozero"},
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

if "slot" not in st.session_state:
    st.session_state["slot"] = saved().get("slot", 1)
if "mode" not in st.session_state:
    st.session_state["mode"] = LIVE if saved().get("live") else PLAN
with st.sidebar:
    mode = st.radio("Mode", [PLAN, LIVE], key="mode", on_change=save_settings)
    season = st.selectbox("Season", sorted(board["season"].unique(), reverse=True))
    slot = st.selectbox(
        "Your draft slot",
        range(1, TEAMS + 1),
        key="slot",
        on_change=save_settings,
        help="Your place in the draft order: 1 picks first.",
    )
live = mode == LIVE
players = board[board["season"] == season].sort_values(["adp_rank", "player"])
picks = snake_picks(slot)

st.title("Draft board")
with st.expander("New here? How to read this page"):
    st.markdown(
        f"""
**The idea.** Good players run out faster at some positions than others. At each
pick, take the position that will be much worse by your next turn, and wait on the
ones that won't.

- **Extra points:** how many more points than a free player a pick like this gives
  you over a season. A free player is the best one nobody in the league is starting.
  It's the average for players taken around the same spot at that position since
  2018, not a forecast for that one player. It lets you compare positions fairly:
  quarterbacks score the most, but so do the free ones.
- **Waiting costs:** the extra points you'd expect now, minus what you'd expect at
  your later pick. 45 means waiting loses you about 45 points over the season, or
  2 to 3 a week.
- **Usual pick (ADP):** where he goes in an average draft.
- **Tier:** players at a position worth about the same. Inside a tier, either one
  is fine, so take the one you like.

**Your team starts** 1 quarterback, 2 running backs, 2 wide receivers, 1 tight end,
1 flex (a running back, receiver or tight end), 1 kicker and 1 defense.

**On draft day**, choose *{LIVE}* on the left, then:
1. Set your draft slot.
2. After every pick, tick **Taken**, or **Mine** if it was you. You can also
   type names on the left, which is quicker.
3. When a kicker, a defense or someone not listed goes, add 1 to **Other picks
   made**. That keeps the pick number right.
4. When it's your turn, read the sentence under *Your pick*, then choose a player
   from the top tier left at that position.
5. Use your last two picks on a kicker and a defense.

**How far to trust it.** It's a guide. On our 2022-2025 drafts, always taking the
position that cost most to wait on did about as well as taking the next player by
ADP. Practice in *{LIVE}* with an old season first, then use **Clear all**.
"""
    )
chosen = st.pills(
    "Show positions",
    list(NAMES),
    format_func=NAMES.get,
    selection_mode="multi",
    help="Choose one or more, or none for all four. The advice always compares "
    "all four.",
)
positions = [p for p in NAMES if p in chosen] or list(NAMES)

# --- Where the draft stands -------------------------------------------------
mine = players.iloc[0:0]
left, current = players, 1
if live:
    keys = {name: f"{name}_{season}" for name in ("mine", "taken", "other")}
    if any(key not in st.session_state for key in keys.values()):
        marks = saved().get(str(season), {})
        known = set(players["label"])
        for name in ("mine", "taken"):
            st.session_state[keys[name]] = [
                p for p in marks.get(name, []) if p in known
            ]
        st.session_state[keys["other"]] = marks.get("other", 0)
    labels = players["label"]
    with st.sidebar:
        for name, title, others in [
            ("mine", "My team", "taken"),
            ("taken", "Taken by others", "mine"),
        ]:
            st.multiselect(
                title,
                labels[~labels.isin(st.session_state[keys[others]])],
                key=keys[name],
                on_change=save_marks,
                args=(season,),
                help="Type a name, or tick players in the list. Remove one to undo.",
            )
        st.number_input(
            "Other picks made",
            min_value=0,
            max_value=ROUNDS * TEAMS,
            key=keys["other"],
            on_change=save_marks,
            args=(season,),
            help="Every kicker, defense or unlisted player taken, by you or anyone.",
        )
        st.button("Clear all", on_click=clear, args=(season,))
    mine = players[labels.isin(st.session_state[keys["mine"]])]
    left = players[
        ~labels.isin(st.session_state[keys["mine"]] + st.session_state[keys["taken"]])
    ]
    current = len(players) - len(left) + st.session_state[keys["other"]] + 1

coming = [pick for pick in picks if pick >= current]
if not coming or left.empty:
    st.info("Your draft is over: you have no picks left.")
    st.stop()

if live:
    now = coming[0]
    st.subheader(
        f"Your pick: {now}"
        if now == current
        else f"Pick {current} is up. Yours is {now}, {now - current} away"
    )
    have = mine["position"].value_counts()
    need = [
        f"{NAMES[p]} {min(have.get(p, 0), STARTERS[p])} of {STARTERS[p]}" for p in NAMES
    ]
    spare = sum(max(have.get(p, 0) - STARTERS[p], 0) for p in FLEX_POSITIONS)
    need.append(f"Flex {min(spare, 1)} of 1")
    st.caption("Your starters so far: " + ", ".join(need) + ".")
else:
    # --- The whole draft at a glance ----------------------------------------
    st.subheader("Your draft, pick by pick")
    plan = whole_plan(players, positions, picks)
    st.dataframe(
        plan,
        hide_index=True,
        height=35 * (len(plan) + 1) + 3,
        column_config={
            "Round": st.column_config.NumberColumn(width=50),
            "Pick": st.column_config.NumberColumn(width=45),
            "Hardest to wait on": st.column_config.TextColumn(width=150),
        },
    )
    st.caption(
        "Each name is the best player likely to be there, with the extra points to "
        "expect from that position at that pick. Hardest to wait on: the position "
        "that loses the most by your next turn, and how much. It doesn't know who "
        "you've already taken, so once you have a quarterback or tight end, go with "
        "the next position."
    )
    st.subheader("Look closer at one pick")
    now = st.selectbox(
        "Pick",
        picks,
        format_func=lambda pick: f"Round {picks.index(pick) + 1}, pick {pick}",
    )
    coming = [pick for pick in picks if pick >= now]

# --- Take now or wait -------------------------------------------------------
later = pick_to_wait_for(coming, now)
if len(coming) <= LAST_PICKS:
    st.info("Your last two picks are for a kicker and a defense, not on this page.")
elif later is not None:
    costs = waiting(left, current, now, later)
    st.markdown(advice(costs, later, filled(mine)))
    cards = costs[costs["position"].isin(positions)]
    if now + 1 in coming:
        st.markdown(f"You also pick at {now + 1}, right after, so choose two.")
    for col, row in zip(st.columns(max(len(cards), 1)), cards.itertuples()):
        with col.container(border=True):
            st.metric(
                NAMES[row.position],
                f"-{row.cost}" if row.cost else "0",
                help=f"Points you'd expect to lose by waiting until pick {later}.",
            )
            st.markdown(
                f"**Pick {now}:** {row.now}  \nabout {row.now_points} extra points"
                f"\n\n**Pick {later}:** {row.later}  \nabout {row.later_points} extra points"
            )
    st.caption(
        "The big number is what waiting costs: extra points at this pick minus extra "
        "points at the later one. The names are who's most likely to be the best one "
        "left. The points average over everyone who might be."
    )

# --- Drop-offs --------------------------------------------------------------
st.subheader("How fast each position runs out")
st.plotly_chart(drop_off_chart(left, positions, coming, c), width="stretch")
st.caption(
    "Each mark is a player. Higher is better: extra points is how much more than a "
    "free player you'd expect from a pick like him over the season. Dotted lines are "
    "your picks. Where a line falls steeply between two of them, don't wait. Where "
    "it's flat, you can."
)

# --- The players ------------------------------------------------------------
st.subheader("Players")
shown = left[left["position"].isin(positions)]
at_now = chance_left(shown["adp_rank"], current, now)
shown = shown[at_now >= STILL_THERE] if not live else shown
table = pd.DataFrame(
    {
        "Player": shown["player"],
        "Pos": shown["position"],
        "Tier": shown["tier"],
        "Usual pick": shown["adp"],
        "Extra points": shown["value_avg"],
        "Best case": shown["value_high"],
        "Helps": shown["useful_rate"] * 100,
        "Busts": shown["bust_rate"] * 100,
        "Warning signs": shown["warning_signs"].fillna(""),
    }
).reset_index(drop=True)
number, percent = "%.0f", "%.0f%%"
columns = {
    "Tier": st.column_config.NumberColumn(
        help=f"Players within {TIER_GAP} points of the best in the tier. In past "
        "seasons, two players in a tier were close to a coin flip."
    ),
    "Usual pick": st.column_config.NumberColumn(
        format="%.1f", help="ADP: where he goes in an average draft."
    ),
    "Extra points": st.column_config.NumberColumn(
        format=number,
        help="Points above a free player over the season, on average, from players "
        "drafted around the same spot at his position.",
    ),
    "Best case": st.column_config.NumberColumn(
        format=number, help="Extra points the top tenth of those players reached."
    ),
    "Helps": st.column_config.NumberColumn(
        format=percent, help="Share of those players who beat a free player."
    ),
    "Busts": st.column_config.NumberColumn(
        format=percent,
        help="Share of those players who finished 12 or more places below their cost "
        "at their position.",
    ),
    "Warning signs": st.column_config.TextColumn(
        width="medium", help="Things known before the season that can go with busts."
    ),
}
for pick in dict.fromkeys([now, later]):
    if pick is not None and pick != current:
        odds = chance_left(shown["adp_rank"], current, pick) * 100
        table.insert(table.columns.get_loc("Extra points"), f"At {pick}", odds.values)
        columns[f"At {pick}"] = st.column_config.NumberColumn(
            format=percent, help=f"Chance he's still there at pick {pick}."
        )
if live:
    ticks = ["Taken", "Mine"]
    for place, name in enumerate(ticks):
        table.insert(place, name, False)
        columns[name] = st.column_config.CheckboxColumn(width="small")
    # A new key after every mark, so old ticks don't land on the wrong row.
    key = f"list_{season}_{'-'.join(positions)}_{current}_{len(shown)}"
    st.data_editor(
        table,
        hide_index=True,
        height=600,
        key=key,
        disabled=[name for name in table.columns if name not in ticks],
        column_config=columns,
        on_change=tick,
        args=(season, key, shown["label"].tolist()),
    )
else:
    st.dataframe(table, hide_index=True, height=600, column_config=columns)
st.caption(
    "Point at a column's name to see what it means. Extra points, Best case, Helps and "
    "Busts describe players drafted around the same spot, not him in particular."
)
if players["projected_points"].isna().all():
    st.caption(
        f"ESPN's {season} preseason projections weren't saved, so the 'ESPN below "
        "cost' warning sign is missing."
    )
