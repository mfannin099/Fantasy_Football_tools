"""Draft board: plan your draft, then use it live on draft day.

Plan mode shows who is likely to be there at each of your picks. Live mode names
three players to take, from the players really left and the spots you still need.
Both ask one question: which position do you lose the most on by waiting?

Reads step 7's board. Your slot and the marked players are saved to data/, so a
refresh or a visit to another page doesn't lose them.
"""

import json
import time

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

from fftools import paths
from fftools.board import TIER_GAP
from fftools.busts import POSITIONS
from fftools.draft import (
    ROUNDS,
    SMALL_COST,
    best_left,
    chance_left,
    filled,
    lineup_spots,
    pick_to_wait_for,
    same_bye,
    snake_picks,
    suggestions,
)
from fftools.lineup import TEAMS
from fftools.live_draft import (
    espn_picks,
    find_players,
    marks_from_espn,
    marks_from_list,
)

FIRST_LEAGUE_SEASON = 2022
NAMES = {
    "RB": "Running back",
    "WR": "Wide receiver",
    "QB": "Quarterback",
    "TE": "Tight end",
}
SYMBOLS = {"RB": "circle", "WR": "square", "QB": "triangle-up", "TE": "diamond"}
PLAN, LIVE = "Plan my draft", "Live draft"
CHECK_ESPN = 10  # seconds between looks at ESPN's picks
MATCHES = 6  # players to choose from when a search fits several
LAST_PICKS = 2  # yours, for a kicker and a defense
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
    """The page's settings, and players taken by season."""
    if not paths.TAKEN_JSON.exists():
        return {}
    return json.loads(paths.TAKEN_JSON.read_text())


def save(**changes: object) -> None:
    paths.TAKEN_JSON.write_text(json.dumps({**saved(), **changes}, indent=1))


def save_settings() -> None:
    save(
        slot=st.session_state["slot"],
        live=st.session_state["mode"] == LIVE,
        # Blank for the newest, so next year's board opens on next year.
        season=None
        if st.session_state["season"] == seasons[0]
        else int(st.session_state["season"]),
    )


def save_espn() -> None:
    save(follow=st.session_state["follow"], league=st.session_state["league"])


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


def mark(season: int, name: str, label: str) -> None:
    """Add a player to your team or the taken players, and say so."""
    key = f"{name}_{season}"
    st.session_state[key] = [*st.session_state[key], label]
    st.session_state["search"] = ""
    save_marks(season)
    st.toast(f"{label} {'is on your team' if name == 'mine' else 'is taken'}.")


def search_pick(season: int, name: str, left: pd.DataFrame) -> None:
    """Mark the player searched for, if only one fits."""
    found = find_players(st.session_state["search"], left)
    if len(found) == 1:
        mark(season, name, found["label"].iloc[0])


def count_unlisted(season: int) -> None:
    """Move on a pick for a player this page doesn't list."""
    st.session_state[f"other_{season}"] += 1
    st.session_state["search"] = ""
    save_marks(season)


def set_marks(season: int, marks: dict) -> None:
    """Replace all of a season's marks."""
    for name, value in marks.items():
        st.session_state[f"{name}_{season}"] = value
    save_marks(season)


def clear(season: int) -> None:
    set_marks(season, {"mine": [], "taken": [], "other": 0})


def use_list(season: int, players: pd.DataFrame, slot: int) -> None:
    """Replace the marks with the pasted list."""
    marks, unknown = marks_from_list(st.session_state["pasted"], players, slot)
    set_marks(season, marks)
    st.session_state["unknown"] = unknown


def check_espn(season: int) -> bool:
    """Get ESPN's picks, unless we just did. True if they changed."""
    old = st.session_state.get("espn", {})
    league = st.session_state["league"].strip()
    same = old.get("draft") == (season, league)
    if same and time.monotonic() - old["checked"] < CHECK_ESPN - 1:
        return False
    try:
        picks, failed = espn_picks(season, league), False
    except (requests.RequestException, ValueError):
        picks, failed = old["picks"] if same else [], True
    st.session_state["espn"] = {
        "draft": (season, league),
        "picks": picks,
        "failed": failed,
        "checked": time.monotonic(),
    }
    return not same or picks != old["picks"]


@st.fragment(run_every=CHECK_ESPN)
def follow_espn(season: int) -> None:
    """Look for new picks every few seconds, and redraw the page if there are any."""
    if check_espn(season):
        st.rerun()
    espn = st.session_state["espn"]
    if espn["failed"]:
        st.warning("Can't read that draft from ESPN. Mark picks by hand for now.")
    elif espn["picks"]:
        st.caption(f"ESPN shows {len(espn['picks'])} picks so far.")
    else:
        st.caption(
            "ESPN shows no picks yet. If the draft has started, mark picks by hand "
            "or paste the list."
        )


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


def advice(costs: pd.DataFrame, later: int, skip: list[str], live: bool) -> str:
    """The comparison in one or two plain sentences."""
    open_costs = costs[~costs["position"].isin(skip)]
    if open_costs.empty:
        return "You already have a starter at every position left."
    top = open_costs.iloc[0]
    if top["cost"] < SMALL_COST:
        text = "**No rush at any position.** Waiting costs little everywhere, so " + (
            "the players above are chosen for the spots you still need."
            if live
            else "take the player you like best."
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


def why(player: pd.Series, mine: pd.DataFrame, later: int) -> str:
    """One line on why a player is suggested."""
    if all(name for _, name in lineup_spots(mine)):
        have = (mine["position"] == player["position"]).sum()
        return (
            f"Bench depth: you have {have} at {player['position']}. Upside of "
            f"{points(player['value_high'])} extra points."
        )
    cost = points(player["gain"])
    if cost >= SMALL_COST:
        reason = f"Passing costs about {cost} points by pick {later}."
    else:
        reason = f"Little lost by waiting until pick {later}."
    if player["spot"]:
        reason += f" Fills your {player['spot']} spot."
    return reason


def suggestion_cards(
    picks: pd.DataFrame, mine: pd.DataFrame, season: int, later: int, up: bool
) -> None:
    """The players to take, best first, with a button once it's your turn."""
    for place, (col, (_, player)) in enumerate(zip(st.columns(3), picks.iterrows())):
        with col.container(border=True, height="stretch"):
            st.markdown(f"**{place + 1}. {player['player']}**")
            st.caption(
                f"{player['position']}, tier {player['tier']:.0f}, usual pick "
                f"{player['adp']:.0f}, {points(player['value_avg'])} extra points"
                + (f", bye week {player['bye']:.0f}" if pd.notna(player["bye"]) else "")
            )
            st.markdown(why(player, mine, later))
            if clash := same_bye(player, mine):
                st.markdown(
                    f":orange[:material/event_busy: Same bye as {', '.join(clash)}]"
                )
            if pd.notna(player["warning_signs"]):
                st.markdown(f":orange[:material/warning: {player['warning_signs']}]")
            if up:
                st.button(
                    "Draft him",
                    key=f"draft_{player['label']}",
                    type="primary" if place == 0 else "secondary",
                    on_click=mark,
                    args=(season, "mine", player["label"]),
                    width="stretch",
                )


def pick_search(
    players: pd.DataFrame, left: pd.DataFrame, season: int, current: int, yours: bool
) -> None:
    """A search box that marks this pick, as yours or taken by whose turn it is."""
    name = "mine" if yours else "taken"
    box, unlisted = st.columns([2, 1], vertical_alignment="bottom")
    typed = box.text_input(
        "Who did you take?" if yours else f"Who went at pick {current}?",
        key="search",
        placeholder="Type part of his name and press Enter",
        icon=":material/search:",
        on_change=search_pick,
        args=(season, name, left),
    )
    unlisted.button(
        "Kicker, defense or not listed",
        on_click=count_unlisted,
        args=(season,),
        help="Press when this pick was someone the search doesn't find. It only moves "
        "the draft on a pick.",
        width="stretch",
    )
    with st.container():
        if not typed.strip():
            return
        found = find_players(typed, left)
        if found.empty:
            gone = find_players(typed, players)["player"]
            st.markdown(
                f"Already marked: {', '.join(gone)}."
                if len(gone)
                else "Nobody by that name. Check the spelling, or if he's a kicker, a "
                "defense or not listed, press the button on the right."
            )
            return
        st.markdown("Which one?")
        with st.container(horizontal=True):
            for label in found["label"].head(MATCHES):
                st.button(
                    label,
                    key=f"found_{label}",
                    on_click=mark,
                    args=(season, name, label),
                )


def choose_positions(done: list[str]) -> list[str]:
    """The positions to show. A live draft drops the ones you're done with."""
    chosen = st.pills(
        "Show positions",
        list(NAMES),
        format_func=NAMES.get,
        selection_mode="multi",
        help="Choose one or more, or none for all four. A live draft leaves out "
        "quarterback and tight end once you have one.",
    )
    return [p for p in NAMES if p in chosen] or [p for p in NAMES if p not in done]


def team_line(mine: pd.DataFrame) -> str:
    """Your spots as badges: blue once filled, grey while empty."""
    return " ".join(
        f":blue-badge[{spot}: {player}]" if player else f":gray-badge[{spot}: empty]"
        for spot, player in lineup_spots(mine)
    )


def summary(mine: pd.DataFrame) -> None:
    """Your finished team: who starts, what to expect, and what to watch."""
    team = mine.set_index("player")
    rows = [
        {
            "Spot": spot,
            "Player": player or "empty",
            **(
                {
                    "Usual pick": team.at[player, "adp"],
                    "Bye": team.at[player, "bye"],
                    "Extra points": team.at[player, "value_avg"],
                    "Best case": team.at[player, "value_high"],
                    "Really scored": team.at[player, "value"],
                    "Warning signs": team.at[player, "warning_signs"],
                }
                if player
                else {}
            ),
        }
        for spot, player in lineup_spots(mine)
    ]
    table = pd.DataFrame(rows)
    if not mine["season_over"].all():
        table = table.drop(columns="Really scored")
    st.subheader("Your team")
    st.dataframe(
        table.fillna({"Warning signs": ""}),
        hide_index=True,
        height=35 * (len(table) + 1) + 3,
        column_config={
            "Usual pick": st.column_config.NumberColumn(format="%.1f"),
            "Extra points": st.column_config.NumberColumn(format="%.0f"),
            "Best case": st.column_config.NumberColumn(format="%.0f"),
            "Really scored": st.column_config.NumberColumn(format="%.0f"),
        },
    )
    st.caption(
        "Starters are filled in the order you drafted. Extra points and Best case are "
        "points above a free player that picks like these returned. Really scored is "
        "the same for him, once a season is over. Your kicker and defense aren't "
        "listed."
    )
    shared = mine[
        mine.duplicated(["position", "bye"], keep=False) & mine["bye"].notna()
    ]
    for (position, bye), group in shared.groupby(["position", "bye"], sort=False):
        st.markdown(
            f"- **Week {bye:.0f}:** {' and '.join(group['player'])} are off "
            f"({NAMES[position].lower()}s)."
        )


def whole_plan(
    players: pd.DataFrame, positions: list[str], picks: list[int]
) -> pd.DataFrame:
    """One row per pick of yours: who to expect, and what to be quick on."""
    rows = []
    for number, pick in enumerate(picks, start=1):
        row = {"Round": number, "Pick": pick}
        if number > len(picks) - LAST_PICKS:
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
seasons = sorted(board["season"].unique(), reverse=True)
if "season" not in st.session_state:
    last = saved().get("season")
    st.session_state["season"] = last if last in seasons else seasons[0]
if "mode" not in st.session_state:
    st.session_state["mode"] = LIVE if saved().get("live") else PLAN
with st.sidebar:
    mode = st.radio("Mode", [PLAN, LIVE], key="mode", on_change=save_settings)
    season = st.selectbox("Season", seasons, key="season", on_change=save_settings)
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
if season < 2024:  # drafts were a round shorter
    picks = picks[:-1]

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
2. After each pick, type part of the player's name in the search box at the top and
   press Enter. If several fit, press the right one. He goes to your team if it was
   your pick, and to the taken players if not. Or turn on **Follow ESPN's picks** to have picks marked for you, if ESPN
   shares them live.
3. When someone takes a kicker, a defense or a player the search doesn't find, press
   **Kicker, defense or not listed**. That keeps the pick number right.
4. When it's your turn, choose one of the three players named at the top. The
   first is the one it costs most to pass on. Once your starters are set, they're
   for your bench: the thinner of running back and receiver first, by **upside**,
   the extra points the best tenth of players like him reached.
5. Use your last two picks on a kicker and a defense.

Marked the wrong player? Remove him under **Fix a pick** on the left.

**How far to trust it.** It's a guide. On our 2022-2025 drafts, always taking the
position that cost most to wait on did about as well as taking the next player by
ADP. Practice in *{LIVE}* with an old season first, then use **Clear all**.
"""
    )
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
    for name, default in [("follow", False), ("league", "")]:
        if name not in st.session_state:
            st.session_state[name] = saved().get(name, default)
    if st.session_state["follow"]:
        check_espn(int(season))
        espn = st.session_state["espn"]
        used = (slot, espn["draft"], espn["picks"])
        # Only new picks replace the marks, so a fix by hand stays until then.
        if used != st.session_state.get("used_espn"):
            marked = sum(
                len(st.session_state[keys[name]]) for name in ("mine", "taken")
            )
            if len(espn["picks"]) >= marked + st.session_state[keys["other"]]:
                set_marks(season, marks_from_espn(espn["picks"], players, slot))
            st.session_state["used_espn"] = used
    with st.sidebar:
        st.toggle(
            "Follow ESPN's picks",
            key="follow",
            on_change=save_espn,
            help=f"Looks every {CHECK_ESPN} seconds and marks new picks for you. "
            "Try it in a mock draft first: ESPN may not share picks until a draft "
            "is over.",
        )
        if st.session_state["follow"]:
            follow_espn(int(season))
        with st.expander("Mock draft or pasted list"):
            st.text_input(
                "ESPN league ID",
                key="league",
                on_change=save_espn,
                help="Blank for your own league. For a mock draft, the number after "
                "leagueId= in the draft room's address.",
            )
            st.text_area(
                "Every pick so far, one per line",
                key="pasted",
                help="From pick 1, in order. Replaces the marks below. Your own picks "
                "come from your draft slot.",
            )
            st.button("Use this list", on_click=use_list, args=(season, players, slot))
            if unknown := st.session_state.get("unknown"):
                st.caption(f"Counted as other picks: {', '.join(unknown)}")
        with st.expander("Fix a pick"):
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
                    help="Press the x on a player to undo him, or type a name to add one.",
                )
            st.number_input(
                "Kickers, defenses and players not listed",
                min_value=0,
                max_value=ROUNDS * TEAMS,
                key=keys["other"],
                on_change=save_marks,
                args=(season,),
                help="How many have been drafted, by you or anyone. They're only "
                "counted, to keep the pick number right.",
            )
        with st.popover("Clear all"):
            st.markdown(f"Remove every {season} pick you've marked?")
            st.button("Yes, clear them", on_click=clear, args=(season,))
    # In the order you drafted them, which decides who starts and who's on the bench.
    mine = players.set_index("label", drop=False).loc[st.session_state[keys["mine"]]]
    left = players[
        ~labels.isin(st.session_state[keys["mine"]] + st.session_state[keys["taken"]])
    ]
    current = len(players) - len(left) + st.session_state[keys["other"]] + 1

done = filled(mine)
coming = [pick for pick in picks if pick >= current]
if not coming or left.empty:
    st.info("Your draft is over: you have no picks left.")
    if len(mine):
        summary(mine)
    st.stop()

if live:
    now = coming[0]
    st.subheader(
        f"Your pick: {now}"
        if now == current
        else f"Pick {current} is up. Yours is {now}, {now - current} away"
    )
    yours = now == current
    pick_search(players, left, season, current, yours)
    # In a box of its own: the number of lines in it changes from pick to pick, and
    # Streamlit would redraw everything below, making the page jump.
    with st.container():
        st.markdown(team_line(mine))
        later = pick_to_wait_for(coming, now)
        if len(coming) > LAST_PICKS and later is not None:
            if now != current:
                st.markdown(f"**Likely to be there at pick {now}:**")
            elif now + 1 in coming:
                st.markdown(f"You also pick at {now + 1}, right after, so choose two.")
            named = suggestions(left, mine, current, now, later)
            suggestion_cards(named, mine, season, later, up=yours)
    positions = choose_positions(done)
else:
    # --- The whole draft at a glance ----------------------------------------
    positions = choose_positions(done)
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
with st.container():
    if len(coming) <= LAST_PICKS:
        st.info("Your last two picks are for a kicker and a defense, not on this page.")
    elif later is not None:
        if live:
            st.subheader("What waiting costs")
        elif now + 1 in coming:
            st.markdown(f"You also pick at {now + 1}, right after, so choose two.")
        costs = waiting(left, current, now, later)
        st.markdown(advice(costs, later, done, live))
        st.dataframe(
            pd.DataFrame(
                {
                    "Position": costs["position"].map(NAMES),
                    "Waiting costs": costs["cost"],
                    f"Best at pick {now}": costs["now"],
                    "Points now": costs["now_points"],
                    f"Best at pick {later}": costs["later"],
                    "Points later": costs["later_points"],
                }
            )[costs["position"].isin(positions)],
            hide_index=True,
        )
        st.caption(
            "Waiting costs: extra points now minus extra points at the later pick. The "
            "names are who's most likely to be the best one left. The points average "
            "over everyone who might be."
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
        "Bye": shown["bye"],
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
