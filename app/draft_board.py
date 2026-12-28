"""Draft board: plan your draft, then use it live on draft day.

Plan mode shows who is likely to be there at each of your picks, and keeps a list of
who you want at each. Live mode shows who on that list is left, and names three
players to take, from the players really left and the spots you still need.
Both ask one question: which position do you lose the most on by waiting?

Reads step 7's board and step 1's league drafts. Your slot and the picks are saved
to data/, so a refresh or a visit to another page doesn't lose them.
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
    fill_picks,
    filled,
    lineup_spots,
    pick_to_wait_for,
    same_bye,
    snake_picks,
    still_wanted,
    suggestions,
)
from fftools.lineup import TEAMS
from fftools.live_draft import (
    NOT_LISTED,
    espn_picks,
    find_players,
    picks_from_espn,
    picks_from_league,
    picks_from_list,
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
ANY = "Any"
WANTED = 6  # planned players to show at a pick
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
    # One source for a whole season, so players compare: ESPN's if we have it.
    has_espn = board.groupby("season")["projected_points"].transform("count") > 0
    board["projection"] = board["projected_points"].where(
        has_espn, board["rotowire_points"]
    )
    return board


@st.cache_data
def league_drafts(stamp: float) -> pd.DataFrame:
    """Every pick of our real drafts, from step 1. `stamp` reloads a new file."""
    return pd.read_csv(paths.LEAGUE_DRAFTS_CSV)


def saved() -> dict:
    """The page's settings, and each season's picks."""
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


def plan_for(season: int) -> dict[str, dict]:
    """Your plan by round number: the position you want, and players in order."""
    key = f"plan_{season}"
    if key not in st.session_state:
        st.session_state[key] = saved().get("plan", {}).get(str(season), {})
    return st.session_state[key]


def save_plan(season: int, plan: dict[str, dict]) -> None:
    st.session_state[f"plan_{season}"] = plan
    save(plan={**saved().get("plan", {}), str(season): plan})


def plan_round(season: int, number: int) -> None:
    """Keep what was chosen for one round of the plan."""
    save_plan(
        season,
        {
            **plan_for(season),
            str(number): {
                "position": st.session_state[f"want_position_{season}_{number}"],
                "players": st.session_state[f"want_players_{season}_{number}"],
            },
        },
    )


def want(season: int, number: int, table_key: str, labels: list[str]) -> None:
    """Add or drop the player just ticked in the plan's player list."""
    key = f"want_players_{season}_{number}"
    chosen = list(st.session_state[key])
    for row, edit in st.session_state[table_key]["edited_rows"].items():
        label = labels[int(row)]
        if edit.get("Want") and label not in chosen:
            chosen.append(label)
        elif not edit.get("Want") and label in chosen:
            chosen.remove(label)
    st.session_state[key] = chosen
    plan_round(season, number)


def clear_plan(season: int) -> None:
    for key in [
        k
        for k in st.session_state
        if str(k).startswith(f"want_players_{season}_")
        or str(k).startswith(f"want_position_{season}_")
    ]:
        del st.session_state[key]
    save_plan(season, {})


def go_live() -> None:
    st.session_state["mode"] = LIVE
    save_settings()


def set_picks(season: int, picks: list[str]) -> None:
    """Save who went at each pick, and keep the old picks for Undo."""
    while picks and not picks[-1]:
        picks = picks[:-1]
    key = f"picks_{season}"
    st.session_state.setdefault(f"undo_{season}", []).append(st.session_state[key])
    st.session_state[key] = picks
    st.session_state["search"] = ""
    save(**{str(season): picks})


def undo(season: int) -> None:
    old = st.session_state[f"undo_{season}"].pop()
    st.session_state[f"picks_{season}"] = old
    save(**{str(season): old})


def put(season: int, number: int, label: str) -> None:
    """Put a player at a pick. If he's already at another, the two picks swap."""
    picks = list(st.session_state[f"picks_{season}"])
    picks += [""] * (number - len(picks))
    if label and label != NOT_LISTED and label in picks:
        picks[picks.index(label)] = picks[number - 1]
    picks[number - 1] = label
    set_picks(season, picks)


def edit_round(season: int, table_key: str, numbers: list[int]) -> None:
    """Take over the players just chosen in the pick-by-pick table."""
    for row, edit in st.session_state[table_key]["edited_rows"].items():
        if "Player" in edit:
            put(season, numbers[int(row)], edit["Player"] or "")


def tick(season: int, number: int, table_key: str, labels: list[str]) -> None:
    """Put the player just ticked in the list at the pick that's up."""
    for row, edit in st.session_state[table_key]["edited_rows"].items():
        if edit.get("Drafted"):
            put(season, number, labels[int(row)])


def search_pick(season: int, number: int, left: pd.DataFrame) -> None:
    """Put the player searched for at the pick that's up, if only one fits."""
    found = find_players(st.session_state["search"], left)
    if len(found) == 1:
        label = found["label"].iloc[0]
        put(season, number, label)
        st.toast(f"Pick {number}: {label}")


def use_list(season: int, players: pd.DataFrame) -> None:
    """Replace the picks with the pasted list."""
    picks, unknown = picks_from_list(st.session_state["pasted"], players)
    set_picks(season, picks)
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


def facts(player: pd.Series) -> str:
    """A player's numbers in one line."""
    parts = [player["position"]]
    if pd.notna(player["projection"]):
        parts.append(f"{points(player['projection'])} projected points")
    parts += [
        f"{points(player['value_avg'])} extra",
        f"tier {player['tier']:.0f}",
        f"usual pick {player['adp']:.0f}",
    ]
    if pd.notna(player["bye"]):
        parts.append(f"bye week {player['bye']:.0f}")
    return ", ".join(parts)


def plan_cards(
    plan: dict[str, dict],
    left: pd.DataFrame,
    mine: pd.DataFrame,
    drafted: list[str],
    season: int,
    number: int,
    current: int,
    now: int,
) -> None:
    """Who on your plan is still there for this round, with a button on your turn."""
    if not any(entry["players"] or entry["position"] != ANY for entry in plan.values()):
        return
    entry = plan.get(str(number), {"position": ANY, "players": []})
    position, done = entry["position"], filled(mine)
    title = f"Your plan for round {number}"
    if position != ANY:
        title += f": {NAMES[position].lower()}"
    st.markdown(f"#### {title}")
    by_label = left.set_index("label", drop=False)
    needed = set(left.loc[~left["position"].isin(done), "label"])
    cards = still_wanted(plan, number, needed)[:WANTED]
    gone = [p for p in entry["players"] if p in drafted and p not in set(mine["label"])]
    if gone:
        st.caption(f"Already gone: {', '.join(gone)}")
    if position in done:
        st.markdown(f"You already have a {NAMES[position].lower()}.")
    elif position != ANY and not any(n == number for n, _ in cards):
        if entry["players"]:
            st.markdown(
                "Nobody you listed for this round is left. The best ones who are:"
            )
        best = left[
            (left["position"] == position) & ~left["label"].isin([p for _, p in cards])
        ]
        best = best.sort_values("value_avg", ascending=False, kind="stable").head(3)
        cards = [(number, label) for label in best["label"]] + cards
    elif not cards:
        st.markdown("Nobody on your list for this round.")
    for start in range(0, len(cards), 3):
        for col, (wanted_in, label) in zip(st.columns(3), cards[start : start + 3]):
            player = by_label.loc[label]
            with col.container(border=True, height="stretch"):
                st.markdown(f"**{player['player']}**")
                st.caption(facts(player))
                if wanted_in < number:
                    st.markdown(f":green[Still there from round {wanted_in}]")
                if now == current:
                    st.button(
                        "Draft him",
                        key=f"plan_draft_{label}",
                        type="primary",
                        on_click=put,
                        args=(season, now, label),
                        width="stretch",
                    )
                else:
                    odds = chance_left(pd.Series([player["adp_rank"]]), current, now)
                    st.markdown(f"{odds[0]:.0%} to be there at pick {now}")


def suggestion_cards(
    picks: pd.DataFrame,
    mine: pd.DataFrame,
    season: int,
    now: int,
    later: int,
    up: bool,
    planned: dict[str, int],
) -> None:
    """The players to take, best first, with a button once it's your turn."""
    for place, (col, (_, player)) in enumerate(zip(st.columns(3), picks.iterrows())):
        with col.container(border=True, height="stretch"):
            st.markdown(f"**{place + 1}. {player['player']}**")
            st.caption(facts(player))
            if player["label"] in planned:
                st.markdown(
                    f":green[:material/bookmark: On your plan, round "
                    f"{planned[player['label']]}]"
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
                    on_click=put,
                    args=(season, now, player["label"]),
                    width="stretch",
                )


def pick_search(
    players: pd.DataFrame, left: pd.DataFrame, season: int, current: int, yours: bool
) -> None:
    """A search box that puts a player at the pick that's up."""
    box, unlisted = st.columns([2, 1], vertical_alignment="bottom")
    typed = box.text_input(
        "Who did you take?" if yours else f"Who went at pick {current}?",
        key="search",
        placeholder="Type part of his name and press Enter",
        icon=":material/search:",
        on_change=search_pick,
        args=(season, current, left),
    )
    unlisted.button(
        NOT_LISTED,
        on_click=put,
        args=(season, current, NOT_LISTED),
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
                f"Already drafted: {', '.join(gone)}."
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
                    on_click=put,
                    args=(season, current, label),
                )


def pick_name(number: int) -> str:
    """Round and place in it: pick 14 of a 12-team draft is 2.02."""
    return f"{(number - 1) // TEAMS + 1}.{(number - 1) % TEAMS + 1:02d}"


def fill_buttons(
    season: int,
    drafted: list[str],
    real: dict[int, str],
    players: pd.DataFrame,
    span: tuple[int, int],
) -> None:
    """Fill the other teams' picks up to your next one, and undo."""
    first, last = span
    which = f"pick {first}" if first == last else f"picks {first} to {last}"
    source = f"our {season} draft" if real else "the usual order (ADP)"
    with st.container(horizontal=True):
        if first <= last:
            st.button(
                f"Fill in {which} from {source}",
                icon=":material/fast_forward:",
                type="primary",
                on_click=lambda: set_picks(
                    season, fill_picks(drafted, real, players, last + 1)
                ),
                help="Marks everyone up to your next pick. If you already have the "
                "player a team really took, it gets the best one left by ADP.",
            )
        st.button(
            "Undo",
            icon=":material/undo:",
            on_click=undo,
            args=(season,),
            disabled=not st.session_state.get(f"undo_{season}"),
            help="Takes back your last change, whether one pick or a whole fill-in.",
        )


def pick_table(
    season: int,
    drafted: list[str],
    left: pd.DataFrame,
    yours: list[int],
    current: int,
    owners: dict[int, str],
) -> None:
    """Who went at each pick of a round. Choose a player in it to set or change one."""
    st.subheader("The draft, pick by pick")
    rounds = len(yours)
    now = min((current - 1) // TEAMS + 1, rounds)
    # A new key each round, so it moves on with the draft.
    chosen = st.pills(
        "Round",
        range(1, rounds + 1),
        default=now,
        key=f"round_{season}_{now}",
        required=True,
    )
    numbers = list(range((chosen - 1) * TEAMS + 1, chosen * TEAMS + 1))
    here = [drafted[n - 1] if n <= len(drafted) else "" for n in numbers]
    # Draft slot of each pick: the order turns around every round.
    slots = range(1, TEAMS + 1) if chosen % 2 else range(TEAMS, 0, -1)
    table = pd.DataFrame(
        {
            "Pick": [pick_name(n) for n in numbers],
            "Overall": numbers,
            "Team": [
                "You" if n in yours else owners.get(s, f"Slot {s}")
                for n, s in zip(numbers, slots)
            ],
            "Player": [label or None for label in here],
        }
    )
    key = f"picks_{season}_{chosen}_{hash(tuple(drafted))}"
    st.data_editor(
        table,
        hide_index=True,
        height=35 * (TEAMS + 1) + 3,
        key=key,
        disabled=["Pick", "Overall", "Team"],
        column_config={
            "Pick": st.column_config.TextColumn(width=50),
            "Overall": st.column_config.NumberColumn(width=60),
            "Player": st.column_config.SelectboxColumn(
                "Player (double-click to choose)",
                options=list(
                    dict.fromkeys([*filter(None, here), *left["label"], NOT_LISTED])
                ),
                width=300,
            ),
        },
        on_change=edit_round,
        args=(season, key, numbers),
    )
    st.caption(
        "Double-click a player's cell and type a name to set or change that pick. "
        "Clear the cell to empty it. Choosing someone already drafted this round "
        "swaps the two picks."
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
                    "Projected": team.at[player, "projection"],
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
            "Projected": st.column_config.NumberColumn(format="%.0f"),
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
    players: pd.DataFrame, picks: list[int], plan: dict[str, dict]
) -> pd.DataFrame:
    """One row per pick of yours: who to expect, and what to be quick on."""
    rows = []
    for number, pick in enumerate(picks, start=1):
        entry = plan.get(str(number), {"position": ANY, "players": []})
        wanted = players.set_index("label").reindex(entry["players"]).dropna(how="all")
        odds = chance_left(wanted["adp_rank"], 1, pick)
        names = ", ".join(f"{n} {o:.0%}" for n, o in zip(wanted["player"], odds))
        position = "" if entry["position"] == ANY else entry["position"]
        row = {
            "Round": number,
            "Pick": pick,
            "You want": ": ".join(filter(None, [position, names])),
        }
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
    order = ["Round", "Pick", "You want", "Hardest to wait on", *NAMES.values()]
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

**Plan first.** In *{PLAN}*, choose your season and slot, then for each round pick
the position you want and tick the players you like, favorite first. The list is
saved, and shows up in *{LIVE}* with a button for each player who's still there.

- **Projected:** the points a player is projected to score over the season.

**On draft day**, choose *{LIVE}* on the left, then:
1. Set your draft slot.
2. After each pick, type part of the player's name in the search box at the top and
   press Enter. If several fit, press the right one. The page knows whose pick is
   up from your slot. Or turn on **Follow ESPN's picks** to have picks marked for
   you, if ESPN shares them live.
3. When someone takes a kicker, a defense or a player the search doesn't find, press
   **Kicker, defense or not listed**. That keeps the pick number right.
4. When it's your turn, choose one of the three players named at the top. The
   first is the one it costs most to pass on. Once your starters are set, they're
   for your bench: the thinner of running back and receiver first, by **upside**,
   the extra points the best tenth of players like him reached.
5. Use your last two picks on a kicker and a defense.

Marked the wrong player? Press **Undo**, or change him in **The draft, pick by
pick**.

**To practice**, choose *{LIVE}*, a season and your slot. Press **Fill in picks** to
have the other teams draft as they really did in our league that year, up to your
turn. Make your pick, then press it again.

**How far to trust it.** It's a guide. On our 2022-2025 drafts, always taking the
position that cost most to wait on did about as well as taking the next player by
ADP.
"""
    )
# --- Where the draft stands -------------------------------------------------
mine = players.iloc[0:0]
left, current, coming = players, 1, picks
if live:
    key = f"picks_{season}"
    if key not in st.session_state:
        marks = saved().get(str(season), [])
        # Before picks were kept in order they were a dict, which can't be placed.
        st.session_state[key] = marks if isinstance(marks, list) else []
    for name, default in [("follow", False), ("league", "")]:
        if name not in st.session_state:
            st.session_state[name] = saved().get(name, default)
    if st.session_state["follow"]:
        check_espn(int(season))
        espn = st.session_state["espn"]
        used = (espn["draft"], espn["picks"])
        # Only new picks replace yours, so a fix by hand stays until then.
        if used != st.session_state.get("used_espn"):
            if len(espn["picks"]) >= len(st.session_state[key]):
                set_picks(season, picks_from_espn(espn["picks"], players))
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
                help="From pick 1, in order. Replaces every pick marked so far.",
            )
            st.button("Use this list", on_click=use_list, args=(season, players))
            if unknown := st.session_state.get("unknown"):
                st.caption(f"Not on this page, so only counted: {', '.join(unknown)}")
        with st.popover("Clear all"):
            st.markdown(f"Remove every {season} pick you've marked?")
            st.button("Yes, clear them", on_click=set_picks, args=(season, []))
    drafted = st.session_state[key]
    empty = [
        n for n in range(1, len(picks) * TEAMS + 1) if not "".join(drafted[n - 1 : n])
    ]
    current = empty[0] if empty else len(picks) * TEAMS + 1
    coming = [pick for pick in picks if pick in empty]
    # In the order you drafted them, which decides who starts and who's on the bench.
    yours = [drafted[pick - 1] for pick in picks if pick not in empty]
    by_label = players.set_index("label", drop=False)
    mine = by_label.loc[[label for label in yours if label in by_label.index]]
    left = players[~players["label"].isin(drafted)]
    real, owners = {}, {}
    if paths.LEAGUE_DRAFTS_CSV.exists():
        ours = league_drafts(paths.LEAGUE_DRAFTS_CSV.stat().st_mtime)
        ours = ours[ours["season"] == season]
        real = picks_from_league(ours, players)
        owners = dict(zip(ours["overall_pick"].head(TEAMS), ours["owner"]))

done = filled(mine)
if not coming or left.empty:
    st.info("Your draft is over: you have no picks left.")
    fill_buttons(season, drafted, real, players, (1, 0))
    if len(mine):
        summary(mine)
    pick_table(season, drafted, left, picks, current, owners)
    st.stop()

if live:
    now = coming[0]
    st.subheader(
        f"Your pick: {now}"
        if now == current
        else f"Pick {current} is up. Yours is {now}, {now - current} away"
    )
    up = now == current
    pick_search(players, left, season, current, up)
    fill_buttons(season, drafted, real, players, (current, now - 1))
    # In a box of its own: the number of lines in it changes from pick to pick, and
    # Streamlit would redraw everything below, making the page jump.
    with st.container():
        st.markdown(team_line(mine))
        plan = plan_for(season)
        planned = {p: int(n) for n, entry in plan.items() for p in entry["players"]}
        later = pick_to_wait_for(coming, now)
        if len(coming) > LAST_PICKS:
            number = picks.index(now) + 1
            plan_cards(plan, left, mine, drafted, season, number, current, now)
        if len(coming) > LAST_PICKS and later is not None:
            if now != current:
                st.markdown(f"#### Likely to be there at pick {now}")
            else:
                st.markdown("#### What the numbers suggest")
            if now == current and now + 1 in coming:
                st.markdown(f"You also pick at {now + 1}, right after, so choose two.")
            named = suggestions(left, mine, current, now, later)
            suggestion_cards(named, mine, season, now, later, up, planned)
    pick_table(season, drafted, left, picks, current, owners)
    positions = choose_positions(done)
else:
    # --- Your plan ----------------------------------------------------------
    positions = list(NAMES)
    plan = plan_for(season)
    st.subheader("Plan a round")
    which, where = st.columns([1, 2])
    now = which.selectbox(
        "Round",
        picks[:-LAST_PICKS],
        format_func=lambda pick: f"Round {picks.index(pick) + 1}, pick {pick}",
        help="The last two rounds are for a kicker and a defense.",
    )
    number = picks.index(now) + 1
    entry = plan.get(str(number), {"position": ANY, "players": []})
    position_key = f"want_position_{season}_{number}"
    players_key = f"want_players_{season}_{number}"
    if position_key not in st.session_state:
        st.session_state[position_key] = entry["position"]
    if players_key not in st.session_state:
        listed = set(players["label"])
        st.session_state[players_key] = [p for p in entry["players"] if p in listed]
    position = where.pills(
        "Position you want",
        [ANY, *NAMES],
        format_func=lambda p: NAMES.get(p, p),
        key=position_key,
        required=True,
        on_change=plan_round,
        args=(season, number),
    )
    elsewhere = {p for n, e in plan.items() if n != str(number) for p in e["players"]}
    chosen = st.multiselect(
        "Players you want, favorite first",
        players.loc[~players["label"].isin(elsewhere), "label"],
        key=players_key,
        placeholder="Type a name here, or tick Want in the list below",
        on_change=plan_round,
        args=(season, number),
    )
    with st.container(horizontal=True):
        st.button(
            "Take this plan to the live draft",
            icon=":material/arrow_forward:",
            type="primary",
            on_click=go_live,
        )
        with st.popover("Clear plan"):
            st.markdown(f"Remove your whole {season} plan?")
            st.button("Yes, clear it", on_click=clear_plan, args=(season,))
    coming = [pick for pick in picks if pick >= now]
    later = pick_to_wait_for(coming, now)
    st.markdown(advice(waiting(left, current, now, later), later, done, live))
    player_list = st.container()
    # --- The whole draft at a glance ----------------------------------------
    st.subheader("Your draft, pick by pick")
    glance = whole_plan(players, picks, plan)
    st.dataframe(
        glance,
        hide_index=True,
        height=35 * (len(glance) + 1) + 3,
        column_config={
            "Round": st.column_config.NumberColumn(width=50),
            "Pick": st.column_config.NumberColumn(width=45),
            "You want": st.column_config.TextColumn(width=220),
            "Hardest to wait on": st.column_config.TextColumn(width=150),
        },
    )
    st.caption(
        "You want: your plan from above, with each player's chance of still being "
        "there. The position columns name the best player likely to be there, with the "
        "extra points to expect from that position at that pick. Hardest to wait on: "
        "the position that loses the most by your next turn, and how much."
    )

# --- Take now or wait -------------------------------------------------------
later = pick_to_wait_for(coming, now)
with st.container():
    if len(coming) <= LAST_PICKS:
        st.info("Your last two picks are for a kicker and a defense, not on this page.")
    elif later is not None:
        st.subheader("What waiting costs")
        costs = waiting(left, current, now, later)
        if live:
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

# --- The players ------------------------------------------------------------
with player_list if not live else st.container():
    st.subheader("Players")
    if live:
        shown = left[left["position"].isin(positions)]
    else:
        st.caption(f"Tick **Want** to put a player on your plan for round {number}.")
        likely = chance_left(left["adp_rank"], current, now) >= STILL_THERE
        at_position = left["position"].isin(
            positions if position == ANY else [position]
        )
        shown = left[
            left["label"].isin(chosen)
            | (likely & at_position & ~left["label"].isin(elsewhere))
        ]
    table = pd.DataFrame(
        {
            "Player": shown["player"],
            "Pos": shown["position"],
            "Projected": shown["projection"],
            "Usual pick": shown["adp"],
            "Extra points": shown["value_avg"],
            "Tier": shown["tier"],
            "Bye": shown["bye"],
            "Last year": shown["last_year_points"],
            "Best case": shown["value_high"],
            "Helps": shown["useful_rate"] * 100,
            "Busts": shown["bust_rate"] * 100,
            "Warning signs": shown["warning_signs"].fillna(""),
        }
    ).reset_index(drop=True)
    whole, percent = "%.0f", "%.0f%%"
    columns = {
        "Tier": st.column_config.NumberColumn(
            help=f"Players within {TIER_GAP} points of the best in the tier. In past "
            "seasons, two players in a tier were close to a coin flip."
        ),
        "Usual pick": st.column_config.NumberColumn(
            format="%.1f", help="ADP: where he goes in an average draft."
        ),
        "Projected": st.column_config.NumberColumn(
            format=whole, help="Points he's projected to score over the season."
        ),
        "Last year": st.column_config.NumberColumn(
            format=whole, help="Points he scored the season before. Blank for a rookie."
        ),
        "Extra points": st.column_config.NumberColumn(
            format=whole,
            help="Points above a free player over the season, on average, from players "
            "drafted around the same spot at his position.",
        ),
        "Best case": st.column_config.NumberColumn(
            format=whole, help="Extra points the top tenth of those players reached."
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
            width="medium",
            help="Things known before the season that can go with busts.",
        ),
    }
    for pick in dict.fromkeys([now, later]):
        if pick is not None and pick != current:
            odds = chance_left(shown["adp_rank"], current, pick) * 100
            table.insert(
                table.columns.get_loc("Extra points"), f"At {pick}", odds.values
            )
            columns[f"At {pick}"] = st.column_config.NumberColumn(
                format=percent, help=f"Chance he's still there at pick {pick}."
            )
    if live:
        if planned:
            rounds = shown["label"].map(planned)
            table.insert(table.columns.get_loc("Pos"), "Plan", rounds.values)
            columns["Plan"] = st.column_config.NumberColumn(
                help="The round you planned to take him."
            )
        table.insert(0, "Drafted", False)
        columns["Drafted"] = st.column_config.CheckboxColumn(
            width="small", help=f"Tick to put him at pick {current}, the one that's up."
        )
        # A new key after every pick, so old ticks don't land on the wrong row.
        key = f"list_{season}_{'-'.join(positions)}_{hash(tuple(drafted))}"
        st.data_editor(
            table,
            hide_index=True,
            height=600,
            key=key,
            disabled=[name for name in table.columns if name != "Drafted"],
            column_config=columns,
            on_change=tick,
            args=(season, current, key, shown["label"].tolist()),
        )
    else:
        table.insert(0, "Want", shown["label"].isin(chosen).values)
        columns["Want"] = st.column_config.CheckboxColumn(width="small")
        key = f"want_{season}_{slot}_{number}_{position}_{hash(tuple(chosen))}"
        st.data_editor(
            table,
            hide_index=True,
            height=600,
            key=key,
            disabled=[name for name in table.columns if name != "Want"],
            column_config=columns,
            on_change=want,
            args=(season, number, key, shown["label"].tolist()),
        )
    st.caption(
        "Point at a column's name to see what it means. Extra points, Best case, Helps and "
        "Busts describe players drafted around the same spot, not him in particular."
    )
    if players["projection"].isna().all():
        st.caption(f"Nobody's {season} preseason projections were saved.")
    elif players["projected_points"].isna().all():
        st.caption(
            f"ESPN's {season} preseason projections weren't saved, so Projected is "
            "RotoWire's, and the 'ESPN below cost' warning sign is missing."
        )
    else:
        st.caption("Projected is ESPN's, from before the season.")

# --- Drop-offs --------------------------------------------------------------
st.subheader("How fast each position runs out")
st.plotly_chart(drop_off_chart(left, positions, coming, c), width="stretch")
st.caption(
    "Each mark is a player. Higher is better: extra points is how much more than a "
    "free player you'd expect from a pick like him over the season. Dotted lines are "
    "your picks. Where a line falls steeply between two of them, don't wait. Where "
    "it's flat, you can."
)
