"""Draft board: plan your draft, then use it live on draft day.

Plan mode shows who is likely to be there at each of your picks, and keeps a list of
who you want at each. Live mode shows who on that list is left, and names up to ten
players to take, from the players really left and the spots you still need.
Both ask one question: which position do you lose the most on by waiting?

Reads step 7's board and step 1's league drafts. Your slot and the picks are saved
to data/, so a refresh or a visit to another page doesn't lose them.
"""

import html
import random
import re
import time
from datetime import date

import pandas as pd
import play_out
import plotly.graph_objects as go
import requests
import streamlit as st
from shared import (
    BADGES,
    COLORS,
    GLOSSARY,
    LIVE,
    PLAN,
    POSITION_COLORS,
    face,
    fit,
    image,
    logo,
    me,
    page_title,
    photo,
    position_color,
    position_tag,
    record,
    save,
    saved,
    section,
)
from shared import owners as everyone_ever

from fftools import paths
from fftools.board import TIER_GAP
from fftools.busts import POSITIONS, SHORT, projections
from fftools.draft import (
    ADP_ROUNDS,
    KICKER_DEFENSE,
    ROUNDS,
    SMALL_COST,
    SUGGESTIONS,
    TOP,
    best_left,
    chance_left,
    empty_spots,
    fill_mock,
    fill_picks,
    filled,
    lineup_spots,
    pick_to_wait_for,
    plan_entry,
    same_bye,
    snake_picks,
    still_wanted,
    suggestions,
    turns,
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
from fftools.mock_drafts import (
    lineup_values,
    mock_row,
    plan_row,
    save_mock,
    season_columns,
)
from fftools.mock_drafts import save_plan as export_plan
from fftools.replay import Season, fair_wins, mock_rosters, play

FIRST_LEAGUE_SEASON = 2022
NAMES = {
    "RB": "Running back",
    "WR": "Wide receiver",
    "QB": "Quarterback",
    "TE": "Tight end",
}
ALL_NAMES = {**NAMES, "K": "Kicker", "D/ST": "Defense"}
SYMBOLS = {"RB": "circle", "WR": "square", "QB": "triangle-up", "TE": "diamond"}
NEW_MANAGER = "New manager"
CHECK_ESPN = 10  # seconds between looks at ESPN's picks
UNDO_STEPS = 20
OLD_NOT_LISTED = "Kicker, defense or not listed"  # in picks saved before
WANTED = 6  # planned players to show at a pick
MATCHES = 6  # players to choose from when a search fits several
LAST_ROUNDS = 2  # when most teams take a kicker and a defense
STILL_THERE = 0.05  # the plan's list hides players less likely than this to last
COMPARED = 4  # players side by side at most
RISKY = 4  # warning signs from which more than half busted
# What the player list can show, besides who he is and when he goes.
VIEWS = {
    "Value": ["Projected", "Extra points", "Best case", "Tier", "Warning signs"],
    "Last season": [
        *["Games", "Points", "Points a game", "Finish"],
        *["Touches a game", "Targets a game", "Target share"],
    ],
    "Risk": ["Busts", "Helps", "Signs", "Age", "Games", "Bye", "Warning signs"],
}
WHOLE, PERCENT = "%.0f", "%.0f%%"
# What the columns about a player mean.
PLAYER_COLUMNS = {
    "Pos": st.column_config.TextColumn(help="Position."),
    "Tier": st.column_config.NumberColumn(
        format="%d",
        help=f"Players within {TIER_GAP} points of the best in the tier. In past "
        "seasons, two players in a tier were close to a coin flip.",
    ),
    "Usual pick": st.column_config.NumberColumn(
        format="%.1f", help="ADP: where he goes in an average draft."
    ),
    "Projected": st.column_config.NumberColumn(
        format=WHOLE, help="Points he's projected to score over the season."
    ),
    "Bye": st.column_config.NumberColumn(
        format="%d", help="The week his team doesn't play."
    ),
    "Team": st.column_config.TextColumn(width=55, help="His NFL team."),
    "Age": st.column_config.NumberColumn(
        format=WHOLE, help="On September 1 of the season."
    ),
    "Games": st.column_config.NumberColumn(
        format="%d", help="Games he played the season before. Blank for a rookie."
    ),
    "Points": st.column_config.NumberColumn(
        format=WHOLE, help="PPR points he scored the season before."
    ),
    "Points a game": st.column_config.NumberColumn(
        format="%.1f", help="The season before, for each game he played."
    ),
    "Finish": st.column_config.NumberColumn(
        format="%d", help="His place at his position by points the season before."
    ),
    "Touches a game": st.column_config.NumberColumn(
        format="%.1f", help="Carries and catches the season before."
    ),
    "Targets a game": st.column_config.NumberColumn(
        format="%.1f", help="Passes thrown his way the season before."
    ),
    "Target share": st.column_config.NumberColumn(
        format=PERCENT, help="His share of his team's passes the season before."
    ),
    "Signs": st.column_config.NumberColumn(
        format="%d",
        help="How many warning signs he has. In rounds 1-12 since 2018, players with "
        "none busted 25% of the time, and those with four or more 57%.",
    ),
    "Extra points": st.column_config.NumberColumn(
        format=WHOLE,
        help="Points above a free pickup over the season, on average, from players "
        "drafted around the same spot at his position.",
    ),
    "Best case": st.column_config.NumberColumn(
        format=WHOLE, help="Extra points the top tenth of those players reached."
    ),
    "Helps": st.column_config.NumberColumn(
        format=PERCENT, help="Share of those players who beat a free pickup."
    ),
    "Busts": st.column_config.NumberColumn(
        format=PERCENT,
        help="Share of those players who finished 12 or more places below their cost "
        "at their position.",
    ),
    "Warning signs": st.column_config.TextColumn(
        width="medium",
        help="Things known before the season that can go with busts: his age, games "
        "missed, a new team, a heavy workload, or a price well above how he finished "
        "last season.",
    ),
}
FAIR_WINS = st.column_config.NumberColumn(
    format="%.1f",
    help="Wins to expect from an average schedule: each week, the share of the league "
    "this team outscored. Compare drafts on this and on points, as the record also "
    "depends on who you happened to play.",
)


@st.cache_data
def load(stamps: tuple[float, ...]) -> pd.DataFrame:
    """Everyone on step 7's board, then every other player step 1 has, and how each
    did the season before.

    The others have no ADP, but somebody may still draft them. `stamps` reloads new
    files.
    """
    board = pd.read_csv(paths.DRAFT_BOARD_CSV)
    others = pd.read_csv(paths.ADP_CSV).merge(
        board[["season", "player_id"]].dropna(), how="left", indicator=True
    )
    others = others[(others["_merge"] == "left_only") & others["adp"].isna()]
    columns = others.columns.intersection(board.columns)
    board = pd.concat([board, others[columns]], ignore_index=True)
    board = board[board["season"] >= FIRST_LEAGUE_SEASON]
    board["label"] = board["player"] + " (" + board["position"] + ")"
    board["projection"] = projections(board)
    board = board.sort_values(
        ["season", "adp_rank", "projection", "player"],
        ascending=[True, True, False, True],
    )
    board = board.drop_duplicates(["season", "label"])
    seasons = nfl_seasons(stamps[-1])
    before = seasons[["season", "player_id", *LAST_SEASON]]
    board = board.merge(
        before.assign(season=before["season"] + 1),
        how="left",
        on=["season", "player_id"],
    )
    # The team he started the season with, or step 1's before it's been played.
    team = seasons[["season", "player_id", "first_team"]]
    board = board.merge(team, how="left", on=["season", "player_id"])
    listed = pd.read_csv(paths.ADP_CSV).dropna(subset=["player_id"])
    listed = listed.drop_duplicates(["season", "player_id"])
    board = board.merge(
        listed[["season", "player_id", "nfl_team"]].rename(
            columns={"nfl_team": "_team"}
        ),
        how="left",
        on=["season", "player_id"],
    )
    board["team"] = board["first_team"].fillna(board["_team"])
    return board


LAST_SEASON = ["games", "ppg", "place", "touches", "targets_game", "target_share"]


@st.cache_data
def nfl_seasons(stamp: float) -> pd.DataFrame:
    """Each NFL player's seasons from step 6, with his numbers per game."""
    seasons = pd.read_csv(paths.NFL_SEASONS_CSV).dropna(subset=["espn_id"])
    seasons = seasons.sort_values("ppr_points", ascending=False)
    seasons["place"] = seasons.groupby(["season", "position"])["ppr_points"].rank(
        ascending=False, method="first"
    )
    seasons = seasons.drop_duplicates(["season", "espn_id"])
    touches = seasons["carries"] + seasons["receptions"]
    return seasons.assign(
        player_id=seasons["espn_id"],
        touches=touches / seasons["games"],
        targets_game=seasons["targets"] / seasons["games"],
    )


@st.cache_data
def league_drafts(stamp: float) -> pd.DataFrame:
    """Every pick of our real drafts, from step 1. `stamp` reloads a new file."""
    return pd.read_csv(paths.LEAGUE_DRAFTS_CSV)


def save_settings() -> None:
    save(
        slot=st.session_state["slot"],
        slots={
            **saved().get("slots", {}),
            str(st.session_state["season"]): st.session_state["slot"],
        },
        live=st.session_state["mode"] == LIVE,
        # Blank for the newest, so next year's board opens on next year.
        season=None
        if st.session_state["season"] == seasons[0]
        else int(st.session_state["season"]),
    )


def slot_for(season: int) -> int:
    """Your slot that season: the one you chose, or the one you really had."""
    chosen = saved().get("slots", {}).get(str(season))
    if chosen or not paths.LEAGUE_DRAFTS_CSV.exists():
        return chosen or saved().get("slot", 1)
    ours = league_drafts(paths.LEAGUE_DRAFTS_CSV.stat().st_mtime)
    first = ours[(ours["season"] == season) & (ours["round"] == 1)]
    mine = first.loc[first["owner"] == me(), "overall_pick"]
    return int(mine.iloc[0]) if len(mine) else saved().get("slot", 1)


def change_slot() -> None:
    st.session_state["slot_unlocked"] = False
    save_settings()


def change_season() -> None:
    st.session_state["slot_unlocked"] = False
    st.session_state["slot"] = slot_for(st.session_state["season"])
    save_settings()


def save_espn() -> None:
    save(follow=st.session_state["follow"], league=st.session_state["league"])


def plan_for(season: int) -> dict[str, dict]:
    """Your plan by round number: the positions you want, and players in order."""
    key = f"plan_{season}"
    if key not in st.session_state:
        st.session_state[key] = saved().get("plan", {}).get(str(season), {})
    return st.session_state[key]


def save_plan(season: int, plan: dict[str, dict]) -> None:
    st.session_state[f"plan_{season}"] = plan
    save(plan={**saved().get("plan", {}), str(season): plan})


def set_turn(
    season: int, rounds: list[int], positions: list[str], players: list[str]
) -> None:
    """Keep what you want at one turn, saved under its first round."""
    plan = {n: e for n, e in plan_for(season).items() if int(n) not in rounds}
    plan[str(rounds[0])] = {"positions": positions, "players": players}
    save_plan(season, plan)


def set_positions(season: int, rounds: list[int], key: str) -> None:
    players = plan_entry(plan_for(season), rounds)[1]
    set_turn(season, rounds, st.session_state[key], players)


def add_wanted(season: int, rounds: list[int], label: str) -> None:
    positions, players = plan_entry(plan_for(season), rounds)
    set_turn(season, rounds, positions, list(dict.fromkeys([*players, label])))
    st.session_state["plan_search"] = ""


def drop_wanted(season: int, rounds: list[int], label: str) -> None:
    positions, players = plan_entry(plan_for(season), rounds)
    set_turn(season, rounds, positions, [p for p in players if p != label])


def move_up(season: int, rounds: list[int], label: str) -> None:
    positions, players = plan_entry(plan_for(season), rounds)
    at = players.index(label)
    players[at - 1], players[at] = players[at], players[at - 1]
    set_turn(season, rounds, positions, players)


def search_wanted(season: int, rounds: list[int], free: pd.DataFrame) -> None:
    """Add the player searched for to the plan, if only one fits."""
    found = find_players(st.session_state["plan_search"], free[free["adp"].notna()])
    if len(found) == 1:
        add_wanted(season, rounds, found["label"].iloc[0])


def want(season: int, rounds: list[int], table_key: str, labels: list[str]) -> None:
    """Add or drop the player just ticked in the plan's player list."""
    for row, edit in st.session_state[table_key]["edited_rows"].items():
        if "Want" in edit:
            change = add_wanted if edit["Want"] else drop_wanted
            change(season, rounds, labels[int(row)])


def clear_plan(season: int) -> None:
    save_plan(season, {})


def go_to(turn_key: str, place: int) -> None:
    st.session_state[turn_key] = place


def open_row(turn_key: str, table_key: str, groups: list[list[int]]) -> None:
    """Open the turn of the round just clicked in the whole plan."""
    if rows := st.session_state[table_key]["selection"]["rows"]:
        number = rows[0] + 1
        go_to(turn_key, next(i for i, g in enumerate(groups) if number in g))


def go_live() -> None:
    st.session_state["mode"] = LIVE
    save_settings()


def set_picks(season: int, picks: list[str]) -> None:
    """Save who went at each pick, and keep the old picks for Undo."""
    while picks and not picks[-1]:
        picks = picks[:-1]
    steps = [*saved_steps(season), st.session_state[f"picks_{season}"]]
    keep_picks(season, picks, steps[-UNDO_STEPS:])
    if picks:  # Undo needs the slot if you start over from another one.
        made = {**saved().get("made_from", {}), str(season): st.session_state["slot"]}
        save(made_from=made)
    st.session_state["search"] = ""


def saved_steps(season: int) -> list[list[str]]:
    """The picks before each of your last changes, for Undo."""
    return saved().get("undo", {}).get(str(season), [])


def keep_picks(season: int, picks: list[str], steps: list[list[str]]) -> None:
    st.session_state[f"picks_{season}"] = picks
    save(
        **{
            str(season): picks,
            "undo": {**saved().get("undo", {}), str(season): steps},
        }
    )


def undo(season: int) -> None:
    if steps := saved_steps(season):
        restarted = not st.session_state[f"picks_{season}"]
        keep_picks(season, steps[-1], steps[:-1])
        made_from = saved().get("made_from", {}).get(str(season))
        if restarted and made_from:
            st.session_state["slot"] = made_from
            save_settings()


def start_over(season: int) -> None:
    """Clear every pick, for a fresh draft."""
    set_picks(season, [])
    # The other teams draft differently next time, if there's no real draft to copy.
    seeds = saved().get("seeds", {})
    save(seeds={**seeds, str(season): seeds.get(str(season), 0) + 1})
    st.session_state.pop("unknown", None)


def fill(
    season: int,
    drafted: list[str],
    real: dict[int, str],
    players: pd.DataFrame,
    until: int,
) -> list[str]:
    """Fill the empty picks: from our real draft, or a made-up one before there is."""
    if real:
        return fill_picks(drafted, real, players, until)
    seed = saved().get("seeds", {}).get(str(season), 0)
    return fill_mock(drafted, players, until, len(picks), season * 1000 + seed)


def order_for(season: int, last: list[str]) -> list[str]:
    """Who has each draft slot in a season we haven't drafted: the order you set, or
    our last draft's. You always have the slot you chose."""
    order = list(saved().get("orders", {}).get(str(season), last))
    slot = st.session_state.get("next_slot", st.session_state["slot"])
    if me() in order:
        order[order.index(me())] = order[slot - 1]
    order[slot - 1] = me()
    return order


def save_order(season: int, order: list[str]) -> None:
    save(orders={**saved().get("orders", {}), str(season): order})
    # Set in the dialog itself, the browser would put the old slot back.
    st.session_state["next_slot"] = order.index(me()) + 1


def set_manager(season: int, order: list[str], place: int, key: str) -> None:
    """Give a slot to a manager, who swaps with whoever had it."""
    order, chosen = list(order), st.session_state[key]
    if chosen in order:
        order[order.index(chosen)] = order[place]
    order[place] = chosen
    if me() in order:  # your own slot changes hands only by a swap
        save_order(season, order)


@st.dialog("Draft order", on_dismiss="rerun")
def draft_order(season: int, last: list[str]) -> None:
    """Who picks where, for a season we haven't drafted."""
    order = order_for(season, last)
    st.caption("Choosing a manager swaps the two. Your slot moves with your name.")
    # In columns of six, read top to bottom.
    for start, col in zip(range(0, TEAMS, 6), st.columns(2)):
        for place in range(start, min(start + 6, TEAMS)):
            taken = order[place]
            key = f"order_{season}_{place}_{hash(tuple(order))}"
            options = list(dict.fromkeys([*order, *everyone_ever(), NEW_MANAGER]))
            col.selectbox(
                f"Slot {place + 1}",
                options,
                index=options.index(taken),
                key=key,
                on_change=set_manager,
                args=(season, order, place, key),
            )
    shuffled = random.sample(order, len(order))
    with st.container(horizontal=True):
        st.button(
            "Shuffle",
            icon=":material/shuffle:",
            on_click=save_order,
            args=(season, shuffled),
        )
        if st.button("Done", type="primary"):
            st.rerun()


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


def tick(
    season: int, number: int, table_key: str, labels: list[str], yours: bool
) -> None:
    """Put the player just ticked in the list at the pick that's up."""
    for row, edit in st.session_state[table_key]["edited_rows"].items():
        if edit.get("Drafted"):
            label = labels[int(row)]
            put(season, number, label)
            if not yours:
                st.toast(
                    f"{label} went to another team at pick {number}. Not what you "
                    "meant? Press Undo.",
                    icon=":material/info:",
                )


def search_pick(season: int, number: int, left: pd.DataFrame) -> None:
    """Put the player searched for at the pick that's up, if only one fits."""
    found = find_players(st.session_state["search"], left[left["adp"].notna()])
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
            best_left(group, chance_left(group, current, pick)) for pick in (now, later)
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


def why(player: pd.Series, mine: pd.DataFrame, later: int | None) -> str:
    """One line on why a player is suggested."""
    if player["position"] in KICKER_DEFENSE:
        return f"The usual next {ALL_NAMES[player['position']].lower()} to go."
    if not empty_spots(mine)[0]:
        have = (mine["position"] == player["position"]).sum()
        return (
            f"Bench depth: you have {have} at {player['position']}. Upside of "
            f"{points(player['value_high'])} extra points."
        )
    cost = points(player["gain"])
    if later is None:
        reason = "Your last pick."
    elif cost >= SMALL_COST:
        reason = f"**{cost} points lost** if you wait until {later}."
    else:
        reason = f"Little lost by waiting until {later}."
    if player["spot"]:
        reason += f" Fills {player['spot']}."
    return reason


def facts(player: pd.Series) -> str:
    """A player's numbers in one line."""
    parts = []
    if pd.notna(player["team"]):
        parts.append(player["team"])
    if pd.notna(player["projection"]):
        parts.append(f"{points(player['projection'])} projected")
    if pd.notna(player["value_avg"]):
        parts.append(f"tier {player['tier']:.0f}")
    if pd.notna(player["adp"]):
        parts.append(f"usual pick {player['adp']:.0f}")
    else:
        parts.append("rarely drafted")
    if pd.notna(player["bye"]):
        parts.append(f"bye {player['bye']:.0f}")
    return " · ".join(parts)


def badge(position: str, text: str | None = None) -> str:
    """A position's name, or `text`, in its color."""
    return f":{BADGES.get(position, 'gray')}-badge[{text or position}]"


def bold(text: str) -> str:
    """Text as HTML, with its **bold** parts bold."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(text))


def player_face(label: str) -> str:
    """The photo of anyone on this season's board, by his label."""
    name, position = split_label(label)
    return face(*photos.get(label, (None, None)), position or name)


def tag(text: str, kind: str = "") -> str:
    return f'<span class="tag {kind}">{html.escape(text)}</span>'


def player_row(player: pd.Series, lines: list[str], place: int | None = None) -> str:
    """A player in a row, as HTML: his photo, his name, and lines of HTML about him."""
    number = f"{place}. " if place else ""
    return (
        f'<div class="prow">{player_face(player["label"])}<div class="grow">'
        f'<b class="name">{number}{html.escape(player["player"])}</b>'
        f"{position_tag(player['position'])}{''.join(lines)}</div></div>"
    )


def about(text: str) -> str:
    return f'<div class="meta">{bold(text)}</div>'


def odds_text(player: pd.Series, current: int, pick: int) -> str:
    """How likely he is to last until a pick."""
    if pd.isna(player["adp_rank"]):
        return "Likely there"
    odds = chance_left(player.to_frame().T, current, pick)
    return f"{odds.iloc[0]:.0%} to be there"


def round_name(rounds: list[int]) -> str:
    return (
        "Round " + str(rounds[0])
        if len(rounds) == 1
        else ("Rounds " + " and ".join(map(str, rounds)))
    )


def plan_cards(
    plan: dict[str, dict],
    left: pd.DataFrame,
    mine: pd.DataFrame,
    drafted: list[str],
    season: int,
    rounds: list[int],
    current: int,
    now: int,
) -> None:
    """Who on your plan is still there for this turn, with a button on your turn."""
    if not any(any(plan_entry(plan, [int(n)])) for n in plan):
        return
    positions, players = plan_entry(plan, rounds)
    done = filled(mine)
    title = f"Your plan for {round_name(rounds).lower()}"
    if positions:
        title += f": {' and '.join(ALL_NAMES[p].lower() for p in positions)}"
    st.markdown(f"**{title}**")
    by_label = left.set_index("label", drop=False)
    needed = set(left.loc[~left["position"].isin(done), "label"])
    cards = still_wanted(plan, rounds, needed)[:WANTED]
    gone = [p for p in players if p in drafted and p not in set(mine["label"])]
    if gone:
        st.caption(f"Already gone: {', '.join(gone)}")
    open_positions = [p for p in positions if p not in done]
    if positions and not open_positions:
        st.markdown(f"You already have a {ALL_NAMES[positions[0]].lower()}.")
    elif positions and not any(n == rounds[0] for n, _ in cards):
        if players:
            st.markdown("Nobody on this list is left. The best ones who are:")
        best = left[
            left["position"].isin(open_positions)
            & left["adp"].notna()
            & ~left["label"].isin([p for _, p in cards])
        ]
        best = best.sort_values(["value_avg", "adp"], ascending=[False, True]).head(3)
        cards = [(rounds[0], label) for label in best["label"]] + cards
    elif not cards:
        st.markdown("Nobody on your list for this turn.")
    for start in range(0, len(cards), 3):
        for col, (wanted_in, label) in zip(st.columns(3), cards[start : start + 3]):
            player = by_label.loc[label]
            key = f"card_plan_{start}_{label}"
            with col.container(key=key, height="stretch", gap="small"):
                lines = [about(facts(player))]
                if wanted_in < rounds[0]:
                    lines.append(tag(f"Still there from round {wanted_in}", "good"))
                st.html(player_row(player, lines))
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
                    st.html(about(f"{odds_text(player, current, now)} at pick {now}"))


def numbers(player: pd.Series, current: int, later: int | None) -> list[tuple]:
    """What the draft tools put beside a pick: value, upside, risk, and the odds he
    lasts. Empty for kickers and defenses, which have no value."""
    if pd.isna(player["value_avg"]):
        return []
    shown = [
        ("Extra points", points(player["value_avg"])),
        ("Best case", points(player["value_high"])),
        ("Busts", f"{player['bust_rate']:.0%}"),
    ]
    if later is not None:
        odds = chance_left(player.to_frame().T, current, later).iloc[0]
        shown.append((f"There at {later}", f"{odds:.0%}"))
    return shown


def caution(player: pd.Series, mine: pd.DataFrame) -> str:
    """What to watch with a player, or that there's nothing, as HTML tags."""
    tags = []
    if clash := same_bye(player, mine):
        tags.append(tag(f"Same bye as {', '.join(clash)}", "risk"))
    if pd.notna(player["warning_signs"]):
        tags += [tag(sign, "risk") for sign in player["warning_signs"].split(", ")]
        if player["red_flags"] >= RISKY:
            tags.append(tag("More than half with this many busted", "risk"))
    elif pd.notna(player["value_avg"]):
        tags.append(tag("No warning signs", "good"))
    return "".join(tags)


def player_card(
    player: pd.Series, place: int, reason: str, shown: list[tuple], tags: str
) -> str:
    """A suggestion as HTML: his photo on his position's color, then why and numbers."""
    color = POSITION_COLORS.get(player["position"], COLORS["rest"])
    badge_behind = image(logo(player["team"])) if player["player_id"] > 0 else ""
    stats = "".join(
        f"<div><small>{name}</small><b>{value}</b></div>" for name, value in shown
    )
    return (
        f'<div class="pcard" style="--c:{color}"><div class="top">{badge_behind}'
        f"{image(photo(player['player_id'], player['team'], width=340), 'shot')}"
        f'<span class="rank">{place}</span>{position_tag(player["position"])}</div>'
        f'<div class="body"><h4>{html.escape(player["player"])}</h4>'
        f'{about(facts(player))}<p class="why">{bold(reason)}</p>'
        + (f'<div class="stats">{stats}</div>' if stats else "")
        + (f'<div class="tags">{tags}</div>' if tags else "")
        + "</div></div>"
    )


def draft_button(player: pd.Series, season: int, now: int, first: bool) -> None:
    st.button(
        "Draft him",
        key=f"draft_{player['label']}",
        type="primary" if first else "secondary",
        on_click=put,
        args=(season, now, player["label"]),
        width="stretch",
    )


def suggestion_cards(
    picks: pd.DataFrame,
    mine: pd.DataFrame,
    season: int,
    current: int,
    now: int,
    later: int | None,
    planned: dict[str, int],
) -> None:
    """The players to take, best first: three cards and, on your turn, a list of more."""
    up = now == current

    def tags(player: pd.Series) -> str:
        number = planned.get(player["label"])
        plan = tag(f"On your plan, round {number}", "plan") if number else ""
        return plan + caution(player, mine)

    for place, (col, (_, player)) in enumerate(
        zip(st.columns(TOP), picks.head(TOP).iterrows()), start=1
    ):
        with col.container(key=f"pick_{place}", height="stretch"):
            shown = numbers(player, current, later)
            reason = why(player, mine, later)
            st.html(player_card(player, place, reason, shown, tags(player)))
            if up:
                draft_button(player, season, now, first=place == 1)
    if picks["value_avg"].notna().any():
        unchecked = (
            f" There are no {season} projections, so **{SHORT['proj_lower']}** "
            "can't be checked."
            if picks["projection"].isna().all()
            else ""
        )
        by_adp = (
            f"In rounds 1-{ADP_ROUNDS}, suggestions go in the order players usually "
            "go. "
            if now <= ADP_ROUNDS * TEAMS
            else ""
        )
        st.caption(
            by_adp
            + "**Extra points**, **Best case** and **Busts** are how players at his cost "
            "have done. Warning signs don't change the order, so weigh them yourself."
            + unchecked
        )
    more = picks.iloc[TOP:]
    if not up or more.empty:
        return
    with st.expander(f"{len(more)} more to consider", icon=":material/expand_more:"):
        for place, (_, player) in enumerate(more.iterrows(), start=TOP + 1):
            words, button = st.columns([5, 1], vertical_alignment="center")
            shown = [f"{name} {value}" for name, value in numbers(player, now, later)]
            lines = [
                about(facts(player)),
                about(" · ".join([why(player, mine, later).rstrip("."), *shown])),
                f'<div class="tags">{tags(player)}</div>',
            ]
            words.html(player_row(player, lines, place))
            with button:
                draft_button(player, season, now, first=False)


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
        "Skip: he isn't found",
        on_click=put,
        args=(season, current, NOT_LISTED),
        help="Press when the search doesn't find who went. It only moves the draft on "
        "a pick.",
        width="stretch",
    )
    with st.container():
        choose_match(typed, players, left, put, (season, current))


def choose_match(
    typed: str, players: pd.DataFrame, left: pd.DataFrame, use, args: tuple
) -> None:
    """A button for each player a search fits, when it doesn't fit just one.

    Someone rarely drafted always needs the button: with Justin Jefferson gone,
    "jefferson" shouldn't mark a namesake.
    """
    if not typed.strip():
        return
    usual = left["adp"].notna()
    found = find_players(typed, left[usual])
    if found.empty:
        gone = find_players(typed, players[players["adp"].notna()])["player"]
        if len(gone):
            st.markdown(f"Already taken: {', '.join(gone)}.")
        found = find_players(typed, left[~usual])
        if found.empty:
            if not len(gone):
                st.markdown("Nobody by that name. Check the spelling.")
            return
        st.markdown("Rarely drafted, so press his name if you mean him:")
    else:
        st.markdown("Which one?")
    with st.container(horizontal=True):
        for label in found["label"].head(MATCHES):
            st.button(label, key=f"found_{label}", on_click=use, args=(*args, label))


def pick_name(number: int) -> str:
    """Round and place in it: pick 14 of a 12-team draft is 2.02."""
    return f"{(number - 1) // TEAMS + 1}.{(number - 1) % TEAMS + 1:02d}"


def team_at(number: int, yours: list[int], owners: dict[int, str]) -> str:
    """Whose pick it is. The order turns around every round."""
    if number in yours:
        return "You"
    turn, place = divmod(number - 1, TEAMS)
    slot = place + 1 if turn % 2 == 0 else TEAMS - place
    return owners.get(slot, f"Slot {slot}")


def split_label(label: str) -> tuple[str, str]:
    """A label's name and position: "A Player (RB)" gives ("A Player", "RB")."""
    name, _, position = label.removesuffix(")").rpartition(" (")
    return (name, position) if name else (label, "")


def pick_box(
    number: int, label: str, yours: list[int], owners: dict[int, str], kind: str
) -> str:
    """One pick as HTML: a line of the running list, or a cell of the board."""
    name, position = split_label(label)
    color = POSITION_COLORS.get(position, COLORS["rest"])
    mine = " mine" if number in yours else ""
    who = position
    if kind == "pick":
        who = " · ".join(filter(None, [position, team_at(number, yours, owners)]))
    words = f"<b>{html.escape(name)}</b><small>{html.escape(who)}</small>"
    if kind == "pick":
        words = (
            f'{player_face(label)}<div class="grow">{words}</div>'
            f'<span class="no">{pick_name(number)}</span>'
        )
    return f'<div class="{kind}{mine}" style="--c:{color}">{words}</div>'


def scoreboard(
    drafted: list[str], yours: list[int], owners: dict[int, str], current: int, now: int
) -> None:
    """The strip at the top: who's up, when you are, and the last pick."""
    up = now == current
    last = next((n for n in range(current - 1, 0, -1) if drafted[n - 1]), None)
    cells = [
        (f"On the clock, pick {current}", team_at(current, yours, owners), up),
        ("Round", (current - 1) // TEAMS + 1, False),
        ("Your next pick", "Now" if up else f"{now} ({now - current} away)", False),
        ("Last pick", split_label(drafted[last - 1])[0] if last else "None yet", False),
    ]
    # The picks coming up, so you can see your turn getting closer.
    ahead = range(current, min(current + TEAMS, len(yours) * TEAMS + 1))
    rail = "".join(
        f'<div class="{"mine" if n in yours else "now" if n == current else ""}">'
        f"<small>{pick_name(n)}</small> "
        f"{html.escape(team_at(n, yours, owners).split()[0])}</div>"
        for n in ahead
    )
    st.html(
        '<div class="bug"><div class="cells">'
        + "".join(
            f"<div{' class=hot' if hot else ''}><small>{small}</small>"
            f"<b>{html.escape(str(big))}</b></div>"
            for small, big, hot in cells
        )
        + f'</div><div class="rail">{rail}</div></div>'
    )


@st.dialog("The full draft board", width="large")
def full_board(drafted: list[str], yours: list[int], owners: dict[int, str]) -> None:
    """Every pick so far: a column per team, a row per round."""
    cells = [
        f'<div class="head">{html.escape(team_at(n, yours, owners))}</div>'
        for n in range(1, TEAMS + 1)
    ]
    for turn in range(len(yours)):
        numbers = range(turn * TEAMS + 1, (turn + 1) * TEAMS + 1)
        for n in numbers if turn % 2 == 0 else reversed(numbers):
            label = drafted[n - 1] if n <= len(drafted) else ""
            cells.append(
                pick_box(n, label, yours, owners, "cell")
                if label
                else f'<div class="cell open"><small>{pick_name(n)}</small></div>'
            )
    st.html(
        f'<div class="board" style="grid-template-columns:'
        f'repeat({TEAMS},minmax(84px,1fr))">{"".join(cells)}</div>'
    )


def so_far(
    drafted: list[str], yours: list[int], owners: dict[int, str], current: int
) -> None:
    """What's happened: positions gone since your last pick, and every pick, newest
    first."""
    made = [(n, label) for n, label in enumerate(drafted, start=1) if label]
    if not made:
        st.markdown("No picks yet.")
        return
    mine = [n for n, _ in made if n in yours and n < current]
    since = [label for n, label in made if n > max(mine, default=0)]
    counts = pd.Series([split_label(label)[1] for label in since]).value_counts()
    if since:
        st.markdown(
            f"**{len(since)} pick{'s' * (len(since) > 1)} since "
            f"{'your last' if mine else 'the start'}:** "
            + " ".join(
                badge(position, f"{count} {position}")
                for position, count in counts.items()
                if position
            )
        )
    if st.button("Full board", icon=":material/grid_on:", width="stretch"):
        full_board(drafted, yours, owners)
    st.html(
        '<div class="feed">'
        + "".join(pick_box(n, label, yours, owners, "pick") for n, label in made[::-1])
        + "</div>"
    )


def fill_buttons(
    season: int,
    drafted: list[str],
    real: dict[int, str],
    players: pd.DataFrame,
    span: tuple[int, int],
) -> None:
    """Fill the other teams' picks up to your next one, undo, and start over."""
    first, last = span
    which = f"pick {first}" if first == last else f"picks {first} to {last}"
    how = (
        f"from our {season} draft. If you already have the player a team really took, "
        "it gets the best one left by ADP."
        if real
        else "by ADP, give or take as much as our league does. Each team fills its "
        "lineup first. Start over for a different draft."
    )
    with st.container(horizontal=True):
        if first <= last:
            st.button(
                f"Fill in {which}",
                icon=":material/fast_forward:",
                type="primary",
                on_click=lambda: set_picks(
                    season, fill(season, drafted, real, players, last + 1)
                ),
                help=f"Marks everyone up to your next pick, {how}",
            )
        st.button(
            "Undo",
            icon=":material/undo:",
            on_click=undo,
            args=(season,),
            disabled=not saved_steps(season),
            help="Takes back your last change, whether one pick or a whole fill-in. Works "
            f"for the last {UNDO_STEPS}, even after closing the page.",
        )
        with st.popover(
            "Start over", icon=":material/restart_alt:", disabled=not any(drafted)
        ):
            st.markdown(
                f"Clear every {season} pick and go back to pick 1? Your plan stays, and "
                "**Undo** brings the picks back."
            )
            st.button(
                "Yes, start over", type="primary", on_click=start_over, args=(season,)
            )


def changed_picks(
    drafted: list[str], real: dict[int, str], yours: list[int]
) -> tuple[list[str], list[str]]:
    """The other teams' picks that aren't the ones they really made: those marked by
    hand, and those whose player was gone."""
    marked, replaced = [], []
    for number, label in enumerate(drafted, start=1):
        really = real.get(number)
        if number in yours or not label or really is None or label == really:
            continue
        if really in drafted[: number - 1]:
            gone = drafted.index(really) + 1
            by = "you" if gone in yours else "another team"
            replaced.append(
                f"- **Pick {number}: {label}.** They really took {really}, but {by} "
                f"had him at pick {gone}."
            )
        else:
            marked.append(f"- **Pick {number}: {label}.** Really {really}.")
    return marked, replaced


def differences(
    season: int, drafted: list[str], real: dict[int, str], yours: list[int]
) -> None:
    """Which other teams' picks aren't the ones they really made, and why."""
    marked, replaced = changed_picks(drafted, real, yours)
    if not marked and not replaced:
        return
    count = len(marked) + len(replaced)
    with st.expander(
        f"Different from our real {season} draft: {count} "
        f"pick{'s' * (count > 1)} by other teams",
        icon=":material/compare_arrows:",
    ):
        if marked:
            st.markdown(
                "**Marked by hand**, not filled in. To change one, use **Change a "
                "pick**.\n" + "\n".join(marked)
            )
        if replaced:
            st.markdown(
                "**Their player was gone**, so they got the best one left by ADP that "
                "no other team was about to take.\n" + "\n".join(replaced)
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
    table = pd.DataFrame(
        {
            "Pick": [pick_name(n) for n in numbers],
            "Overall": numbers,
            "Team": [team_at(n, yours, owners) for n in numbers],
            "Player": [label or None for label in here],
        }
    )
    key = f"picks_{season}_{chosen}_{hash(tuple(drafted))}"
    st.data_editor(
        table,
        hide_index=True,
        height=fit(TEAMS),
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
    st.caption("Double-click a player to change that pick. Clear the cell to empty it.")


def choose_positions(done: list[str]) -> list[str]:
    """The positions to show. A live draft drops the ones you're done with."""
    chosen = st.pills(
        "Show positions",
        list(ALL_NAMES),
        format_func=ALL_NAMES.get,
        selection_mode="multi",
        help="Choose one or more. With none chosen you see all but kickers and "
        "defenses, and no quarterbacks or tight ends once you have one.",
    )
    return [p for p in ALL_NAMES if p in chosen] or [p for p in NAMES if p not in done]


def team_line(mine: pd.DataFrame) -> str:
    """Your spots as HTML: who fills each, and which are empty."""
    label = dict(zip(mine["player"], mine["label"]))
    return (
        '<div class="roster">'
        + "".join(
            f'<div class="spot">{player_face(label[player])}<div><small>{spot}</small>'
            f"<b>{html.escape(player)}</b></div></div>"
            if player
            else f'<div class="spot open">{spot}</div>'
            for spot, player in lineup_spots(mine)
        )
        + "</div>"
    )


def summary(mine: pd.DataFrame) -> None:
    """Your finished team: who starts, what to expect, and what to watch."""
    team = mine.set_index("player")
    rows = [
        {
            "Photo": photo(*photos[team.at[player, "label"]], width=100)
            if player
            else None,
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
    over = mine["season_over"].eq(True).any()
    if not over:
        table = table.drop(columns="Really scored")
    st.dataframe(
        table,
        hide_index=True,
        height=40 * len(table) + 38,
        row_height=40,
        placeholder="–",
        column_config={
            **PLAYER_COLUMNS,
            "Photo": st.column_config.ImageColumn("", width=48),
            "Really scored": st.column_config.NumberColumn(
                format="%.0f",
                help="The extra points he really had that season: points above a free "
                "pickup at his position.",
            ),
        },
    )
    st.caption("Starters are filled in the order you drafted.")
    shared = mine[
        mine.duplicated(["position", "bye"], keep=False) & mine["bye"].notna()
    ]
    for (position, bye), group in shared.groupby(["position", "bye"], sort=False):
        st.markdown(
            f"- **Week {bye:.0f}:** {' and '.join(group['player'])} are off "
            f"({ALL_NAMES[position].lower()}s)."
        )


@st.cache_data(show_spinner="Playing the season...")
def play_season(
    season: int, rosters: dict[str, list[int]], stamps: tuple[float, float]
) -> Season:
    """The season with these teams. `stamps` replays it when the files change."""
    weekly = pd.read_csv(paths.WEEKLY_POINTS_CSV)
    matchups = pd.read_csv(paths.MATCHUPS_CSV)
    return play(
        rosters,
        weekly[weekly["season"] == season],
        matchups[matchups["season"] == season],
    )


def real_season(season: int) -> dict:
    """How your real season went, trades and pickups included."""
    table = pd.read_csv(paths.STANDINGS_CSV)
    row = table[(table["season"] == season) & (table["owner"] == me())].iloc[0]
    games = row["wins"] + row["losses"] + row["ties"]
    weeks = pd.read_csv(paths.MATCHUPS_CSV)
    weeks = weeks[(weeks["season"] == season) & (weeks["game"] == "regular")]
    scores = weeks.pivot(index="week", columns="owner", values="points")
    return {
        "": "What really happened",
        "Record": record(row),
        "Points a week": row["points_for"] / games,
        "Fair wins": fair_wins(scores)[me()],
        "Place": row["regular_season_place"],
        "Finish": f"{row['final_place']:.0f} of {TEAMS}"
        if pd.notna(row["final_place"])
        else "Not over yet",
    }


def strength(values: dict[int, float], slot: int, owners: dict[int, str]) -> None:
    """How your starters compare with the other teams', by what they cost."""
    table = pd.DataFrame(
        {
            "Team": [
                "You" if s == slot else owners.get(s, f"Slot {s}") for s in values
            ],
            "Extra points": values.values(),
        }
    ).sort_values("Extra points", ascending=False)
    table.insert(0, "Place", range(1, len(table) + 1))
    place = table.loc[table["Team"] == "You", "Place"].iloc[0]
    st.markdown(
        f"**Your starters are worth about {values[slot]:.0f} extra points, number "
        f"{place} of {len(values)}.**"
    )
    st.dataframe(
        table.style.apply(
            lambda row: (
                [f"background-color: {COLORS['you']}22" if row["Team"] == "You" else ""]
                * len(row)
            ),
            axis=1,
        ),
        hide_index=True,
        height=fit(len(table)),
        column_config={
            "Place": st.column_config.NumberColumn(width=50),
            "Team": st.column_config.TextColumn(width=160),
            "Extra points": st.column_config.ProgressColumn(
                format="%.0f",
                min_value=0,
                max_value=max(1.0, *values.values()),
                color=COLORS["rest"],
            ),
        },
    )
    st.caption(
        "Adds up what players at each starter's cost have returned. The "
        "suggestions aim for this same number, so following them usually puts you first. "
        "It doesn't mean you'd win. Kickers and defenses don't count."
    )


def season_result(
    season: int, full: list[str], everyone: pd.DataFrame, ours: pd.DataFrame, slot: int
) -> dict | None:
    """How your drafted team would have done, against your real draft.

    Returns the season's columns for the CSV, or None if there's no season to play.
    """
    needed = [paths.WEEKLY_POINTS_CSV, paths.MATCHUPS_CSV, paths.STANDINGS_CSV]
    if missing := [file.name for file in needed if not file.exists()]:
        st.info(f"Run steps 1 and 2 first. Missing: {', '.join(missing)}")
        return None
    if me() not in set(ours["owner"]):
        st.info(
            f"{me()} wasn't in the league in {season}, so there's no season to play out."
        )
        return None
    if season not in set(pd.read_csv(paths.MATCHUPS_CSV)["season"]):
        st.info("Come back once the season starts, and rerun steps 1 and 2.")
        return None
    stamps = tuple(file.stat().st_mtime for file in needed[:2])
    ids = everyone.dropna(subset=["player_id"]).set_index("label")["player_id"]
    owners = dict(zip(ours["overall_pick"].head(TEAMS), ours["owner"]))
    rosters = mock_rosters(full, ids.astype(int).to_dict(), owners, slot, me())
    mock = play_season(season, rosters, stamps)
    real = play_season(
        season, ours.groupby("owner")["player_id"].apply(list).to_dict(), stamps
    )
    rows = [
        {
            "": name,
            "Record": record(result.table.loc[me()]),
            "Points a week": result.table.at[me(), "points"],
            "Fair wins": result.table.at[me(), "fair_wins"],
            "Place": result.table.at[me(), "place"],
            "Finish": result.table.at[me(), "finish"],
        }
        for name, result in [
            ("This draft", mock),
            ("Your real draft", real),
        ]
    ]
    gain = rows[0]["Points a week"] - rows[1]["Points a week"]
    st.markdown(
        f"**{rows[0]['Record']}, number {rows[0]['Place']} of {TEAMS}. "
        f"{rows[0]['Finish']}.** "
        + (
            "It scored the same as your real draft would have."
            if abs(gain) < 0.05
            else f"It scored {abs(gain):.1f} points a week "
            f"{'more' if gain > 0 else 'less'} than your real draft would have."
        )
    )
    st.dataframe(
        pd.DataFrame([*rows, real_season(season)]),
        hide_index=True,
        column_config={
            "Points a week": st.column_config.NumberColumn(format="%.1f"),
            "Fair wins": FAIR_WINS,
            "Place": st.column_config.NumberColumn(help="In the regular season."),
        },
    )
    st.caption(
        "Your real draft is played the same way as this one. What really happened "
        "includes your trades, pickups and lineup choices."
    )
    weeks, players, league = st.tabs(["Week by week", "Your players", "Standings"])
    games = mock.games[mock.games["owner"] == me()]
    weeks.dataframe(
        games[
            ["week", "stage", "opponent", "points", "opponent_points", "result"]
        ].rename(
            columns={
                "week": "Week",
                "stage": "Stage",
                "opponent": "Opponent",
                "points": "You",
                "opponent_points": "Them",
                "result": "Result",
            }
        ),
        hide_index=True,
        height=fit(len(games)),
        column_config={
            name: st.column_config.NumberColumn(format="%.1f")
            for name in ("You", "Them")
        },
    )
    players.dataframe(
        starts_by_player(mock.starts[mock.starts["owner"] == me()], full, ids),
        hide_index=True,
        column_config={
            "Points for you": st.column_config.NumberColumn(
                format="%.0f", help="Only from the weeks he started for you."
            ),
            "Weeks started": st.column_config.NumberColumn(width="small"),
        },
    )
    league.dataframe(
        pd.DataFrame(
            {
                "Place": mock.table["place"],
                "Team": ["You" if o == me() else o for o in mock.table.index],
                "Record": mock.table.apply(record, axis=1),
                "Points a week": mock.table["points"],
                "Fair wins": mock.table["fair_wins"],
                "Finish": mock.table["finish"],
            }
        ),
        hide_index=True,
        height=fit(TEAMS),
        column_config={
            "Points a week": st.column_config.NumberColumn(format="%.1f"),
            "Fair wins": FAIR_WINS,
        },
    )
    st.caption(
        "Everyone keeps the team they drafted, and picks after your last one are "
        "filled in for the others. Each week every team starts the players ESPN "
        "projected highest before the games, on our real schedule. When nobody on a "
        "team can fill a spot, it borrows the best undrafted player for that week. "
        f"Played through week {mock.starts['week'].max()}."
    )
    return season_columns(me(), mock, real)


def save_panel(row: dict, marked: int) -> None:
    """Adds the finished mock to the CSV."""
    file = paths.MOCK_DRAFTS_CSV.relative_to(paths.ROOT)
    with section(
        "Save this mock", f"Adds a row to {file}, so you can compare your mocks."
    ):
        box, button = st.columns([3, 1], vertical_alignment="bottom")
        note = box.text_input(
            "Note (optional)",
            key="mock_note",
            placeholder="What you tried, like: running backs first, waited on QB",
        )
        if button.button("Save this mock", type="primary", width="stretch"):
            count = save_mock(row, note, marked)
            st.success(
                f"Saved. The file has {count} mock{'s' * (count > 1)}. Saving this team "
                "again updates its row.",
                icon=":material/check:",
            )


def plan_panel(plan: dict[str, dict], season: int, slot: int, count: int) -> None:
    """Adds the plan to the CSV."""
    file = paths.DRAFT_PLANS_CSV.relative_to(paths.ROOT)
    with section(
        "4. Save this plan",
        f"Adds a row to {file}, which opens in Excel, so you can compare your plans.",
    ):
        groups = {
            n: rounds for rounds in turns(snake_picks(slot)[:count]) for n in rounds
        }
        wants = [plan_entry(plan, groups[n]) for n in range(1, count + 1)]
        box, button = st.columns([3, 1], vertical_alignment="bottom")
        note = box.text_input(
            "Note (optional)",
            key="plan_note",
            placeholder="What this plan tries, like: two receivers first",
        )
        empty = not any(any(want) for want in wants)
        if button.button(
            "Save this plan",
            type="primary",
            width="stretch",
            disabled=empty,
            help="Add a player or a position to a round first." if empty else None,
        ):
            saved_plans = export_plan(plan_row(me(), season, slot, wants), note)
            st.success(
                f"Saved. The file has {saved_plans} plan{'s' * (saved_plans > 1)}. "
                "Saving the same plan again updates its row.",
                icon=":material/check:",
            )


def compare(
    everyone: pd.DataFrame, season: int, current: int, now: int, later: int | None
) -> None:
    """Players side by side: what to expect, then their last three seasons."""
    listed = everyone[everyone["adp"].notna()].set_index("label", drop=False)
    chosen = st.multiselect(
        "Players to compare",
        listed["label"],
        max_selections=COMPARED,
        key=f"compare_{season}",
        placeholder=f"Type a name. Choose up to {COMPARED}",
    )
    if not chosen:
        st.markdown("Choose players to see their value, risk and last three seasons.")
        return
    side = {}
    for label in chosen:
        player = listed.loc[label]
        rows = {
            "Team": player["team"],
            "Age": f"{player['age']:.0f}",
            "Usual pick": f"{player['adp']:.0f}",
            "Projected points": f"{player['projection']:.0f}",
            "Tier": f"{player['tier']:.0f}",
            "Bye": f"{player['bye']:.0f}",
        }
        rows |= dict(numbers(player, current, later))
        if now != current:
            odds = chance_left(player.to_frame().T, current, now).iloc[0]
            rows[f"There at {now}"] = f"{odds:.0%}"
        rows["Warning signs"] = player["warning_signs"]
        side[label] = {
            name: "–" if pd.isna(value) or value in ("nan", "<NA>") else str(value)
            for name, value in rows.items()
        }
    st.html(
        '<div class="duo">'
        + "".join(
            player_row(listed.loc[label], [about(facts(listed.loc[label]))])
            for label in chosen
        )
        + "</div>"
    )
    table = pd.DataFrame(side)
    st.dataframe(table, height=fit(len(table)))
    seasons = nfl_seasons(paths.NFL_SEASONS_CSV.stat().st_mtime)
    ids = listed.loc[chosen, ["player_id", "player"]].dropna()
    past = seasons[seasons["season"].between(season - 3, season - 1)].merge(
        ids, on="player_id"
    )
    if past.empty:
        st.caption("None of them has played in the NFL yet.")
        return
    st.markdown("**Their last three seasons**")
    past["order"] = past["player_id"].map(
        {p: n for n, p in enumerate(ids["player_id"])}
    )
    past = past.sort_values(["order", "season"], ascending=[True, False])
    table = pd.DataFrame(
        {
            "Player": past["player"],
            "Season": past["season"],
            "Team": past["team"],
            "Games": past["games"],
            "Points": past["ppr_points"],
            "Points a game": past["ppg"],
            "Finish": past["place"],
            "Touches a game": past["touches"],
            "Targets a game": past["targets_game"],
            "Target share": past["target_share"] * 100,
        }
    )
    plain = {
        name: st.column_config.NumberColumn(format=style)
        for name, style in {
            **dict.fromkeys(["Season", "Games", "Finish"], "%d"),
            **dict.fromkeys(["Points"], WHOLE),
            **dict.fromkeys(
                ["Points a game", "Touches a game", "Targets a game"], "%.1f"
            ),
            "Target share": PERCENT,
        }.items()
    }
    st.dataframe(table, hide_index=True, height=fit(len(table)), column_config=plain)
    st.caption(
        "At the same cost, none of these past numbers reliably told good picks from bad since "
        "2018: the usual pick already counts them. Use them to break a tie."
    )


def starts_by_player(
    starts: pd.DataFrame, full: list[str], ids: pd.Series
) -> pd.DataFrame:
    """What each of your picks gave your lineup, in draft order."""
    labels = {player_id: label for label, player_id in ids.items()}
    mine = starts[~starts["pickup"]].groupby("player_id")["points"]
    drafted = [pick for pick in picks if pick <= len(full)]
    rows = [
        {
            "Round": picks.index(pick) + 1,
            "Player": full[pick - 1],
            "Weeks started": 0,
            "Points for you": 0.0,
        }
        for pick in drafted
    ]
    by_label = {row["Player"]: row for row in rows}
    for player_id, points_for in mine:
        by_label[labels[player_id]].update(
            {"Weeks started": len(points_for), "Points for you": points_for.sum()}
        )
    borrowed = starts.loc[starts["pickup"], "points"]
    rows.append(
        {
            "Round": None,
            "Player": "Borrowed for empty spots",
            "Weeks started": len(borrowed),
            "Points for you": borrowed.sum(),
        }
    )
    return pd.DataFrame(rows)


def whole_plan(
    players: pd.DataFrame, picks: list[int], plan: dict[str, dict]
) -> pd.DataFrame:
    """One row per pick of yours: who to expect, and what to be quick on."""
    rows = []
    groups = {n: rounds for rounds in turns(picks) for n in rounds}
    advised = players[players["value_avg"].notna()]
    for number, pick in enumerate(picks, start=1):
        positions, names = plan_entry(plan, groups[number])
        wanted = players.set_index("label").reindex(names).dropna(how="all")
        odds = chance_left(wanted, 1, pick)
        names = ", ".join(
            f"{n} {o:.0%}" for n, o in zip(wanted["player"], odds.fillna(1))
        )
        position = " or ".join(positions)
        row = {
            "Round": number,
            "Pick": pick,
            "You want": ": ".join(filter(None, [position, names])),
        }
        if number > len(picks) - LAST_ROUNDS:
            rows.append({**row, "Hardest to wait on": "Kicker or defense"})
            continue
        costs = waiting(advised, 1, pick, pick_to_wait_for(picks, pick))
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
    left: pd.DataFrame, positions: list[str], picks: list[int]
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
            line={"color": POSITION_COLORS[position], "width": 2},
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
            pick,
            line_width=1,
            line_dash="dot",
            line_color=COLORS["line"],
            layer="below",
        )
    fig.update_layout(
        height=380,
        margin={"t": 40, "b": 10, "l": 10, "r": 10},
        legend={"orientation": "h", "y": 1.1, "x": 0},
        xaxis={"title": "Pick where the player usually goes", "showgrid": False},
        yaxis={"title": "Extra points over the season", "rangemode": "tozero"},
    )
    return fig


GUIDES = {
    PLAN: """
1. **Set your draft slot** on the left.
2. **Go round by round** and tick **Want** beside players you like.
3. **Take it to the live draft.** Your plan comes with you.
""",
    LIVE: """
1. **After every pick, type the player's name** and press Enter. Can't find him? Press
   **Skip**. Made a mistake? Press **Undo**.
2. **On your turn, press Draft him** on your plan or a suggestion. The first suggestion
   is the next to go by ADP in rounds 1-2, then the one that costs most to pass on.
3. **To practice,** press **Fill in picks**: the other teams draft as they really did,
   up to your turn.
""",
}

UNPLAYED = """
**We haven't drafted {season} yet, so a mock works a little differently:**
- **Order:** press **Draft order** on the left to say who picks where. The names are only
  labels: nobody drafts by their own habits.
- **Other teams** follow ADP, give or take as much as our league does, and fill their
  lineup first. **Start over** gives you a different draft.
- **At the end** there's no season to play, so you see how your starters compare with the
  other teams'. You can still save the mock.
"""

if not paths.DRAFT_BOARD_CSV.exists():
    st.error(
        f"Run scripts 1, 6 and 7 first: see Instructions. Missing: {paths.DRAFT_BOARD_CSV.name}",
        icon=":material/error:",
    )
    st.stop()

board = load(
    tuple(
        file.stat().st_mtime
        for file in (paths.DRAFT_BOARD_CSV, paths.ADP_CSV, paths.NFL_SEASONS_CSV)
    )
)

seasons = sorted(board["season"].unique(), reverse=True)
if "season" not in st.session_state:
    last = saved().get("season")
    st.session_state["season"] = last if last in seasons else seasons[0]
if "slot" not in st.session_state:
    st.session_state["slot"] = slot_for(st.session_state["season"])
if "mode" not in st.session_state:
    st.session_state["mode"] = LIVE if saved().get("live") else PLAN
with st.sidebar:
    mode = st.radio("Mode", [PLAN, LIVE], key="mode", on_change=save_settings)
    season = st.selectbox("Season", seasons, key="season", on_change=change_season)
    if "next_slot" in st.session_state:
        st.session_state["slot"] = st.session_state.pop("next_slot")
        save_settings()
    has_picks = any(
        st.session_state.get(f"picks_{season}", saved().get(str(season), []))
    )
    locked = has_picks and not st.session_state.get("slot_unlocked", False)
    slot = st.pills(
        "Your draft slot",
        range(1, TEAMS + 1),
        key="slot",
        required=True,
        on_change=change_slot,
        disabled=locked,
        help="Your place in the draft order: 1 picks first. Starts on the slot you "
        "really had, if that season's draft is over.",
    )
    if locked:
        with st.popover(f"Change slot {slot}", icon=":material/lock:"):
            st.markdown(
                f"Your {season} draft has picks in it. In another slot, **your team "
                "becomes whoever was picked there.** For a fresh draft, press **Start "
                "over** in the live draft instead."
            )
            st.button(
                "Change it anyway",
                on_click=lambda: st.session_state.update(slot_unlocked=True),
            )
    drafts = pd.DataFrame(columns=["season", "round", "owner"])
    if paths.LEAGUE_DRAFTS_CSV.exists():
        drafts = league_drafts(paths.LEAGUE_DRAFTS_CSV.stat().st_mtime)
    newest = drafts[
        (drafts["season"] == drafts["season"].max()) & (drafts["round"] == 1)
    ]
    last_order = newest["owner"].tolist()
    # Before our real draft, you can say who picks where.
    makes_order = season not in set(drafts["season"]) and len(last_order) == TEAMS
    if makes_order and st.button(
        "Draft order",
        icon=":material/format_list_numbered:",
        disabled=locked,
        help="Who has each slot. Locked once the draft has picks."
        if locked
        else "Who has each slot. Starts as our last draft's order.",
    ):
        draft_order(season, last_order)
live = mode == LIVE
everyone = board[board["season"] == season]
photos = dict(zip(everyone["label"], zip(everyone["player_id"], everyone["team"])))
# The ones the numbers cover: no kickers or defenses, and nobody without ADP.
players = everyone[everyone["position"].isin(POSITIONS) & everyone["value_avg"].notna()]
picks = snake_picks(slot)
if season < 2024:  # drafts were a round shorter
    picks = picks[:-1]

page_title(
    "Live draft" if live else "Plan my draft",
    "Mark each pick as it's made, and see who to take on your turn."
    if live
    else "Decide who you want at each of your picks before draft day.",
)
# Open for someone who hasn't used the page yet, and only when the visit starts.
if "guide_open" not in st.session_state:
    st.session_state["guide_open"] = not (saved().get("plan") or saved().get("undo"))
with st.expander(
    "How to use this page",
    expanded=st.session_state["guide_open"],
    icon=":material/help:",
):
    st.markdown(GUIDES[mode])
    if makes_order:
        st.markdown(UNPLAYED.format(season=season))
if "adp_source" in everyone and everyone["adp_source"].eq("Sleeper").any():
    missing = [
        name
        for name, column in [("projections", "projection"), ("bye weeks", "bye")]
        if players[column].isna().all()
    ]
    st.info(
        f"**This is an early {season} board.** The ADP is Sleeper's so far, and the "
        f"{season} rookies join after the NFL Draft."
        + (f" No {' or '.join(missing)} yet." if missing else "")
        + " **Instructions** says when to update it.",
        icon=":material/schedule:",
    )
today = date.today()
if seasons[0] in set(drafts["season"]) and (
    today.month == 12 or today.year > seasons[0]
):
    st.info(
        f"**Want to mock {seasons[0] + 1}?** Its board isn't here yet. **Instructions** "
        "has the scripts to run.",
        icon=":material/download:",
    )
# --- Where the draft stands -------------------------------------------------
mine = everyone.iloc[0:0]
all_left = everyone
left, current, coming = players, 1, picks
if live:
    key = f"picks_{season}"
    if key not in st.session_state:
        marks = saved().get(str(season), [])
        # Before picks were kept in order they were a dict, which can't be placed.
        st.session_state[key] = [
            NOT_LISTED if label == OLD_NOT_LISTED else label
            for label in (marks if isinstance(marks, list) else [])
        ]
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
                set_picks(season, picks_from_espn(espn["picks"], everyone))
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
            st.button("Use this list", on_click=use_list, args=(season, everyone))
            if unknown := st.session_state.get("unknown"):
                st.caption(f"Not found, so only counted: {', '.join(unknown)}")
    drafted = st.session_state[key]
    empty = [
        n for n in range(1, len(picks) * TEAMS + 1) if not "".join(drafted[n - 1 : n])
    ]
    current = empty[0] if empty else len(picks) * TEAMS + 1
    coming = [pick for pick in picks if pick in empty]
    # In the order you drafted them, which decides who starts and who's on the bench.
    yours = [drafted[pick - 1] for pick in picks if pick not in empty]
    by_label = everyone.set_index("label", drop=False)
    mine = by_label.loc[[label for label in yours if label in by_label.index]]
    left = players[~players["label"].isin(drafted)]
    all_left = everyone[~everyone["label"].isin(drafted)]
    real, owners, ours = {}, {}, pd.DataFrame(columns=["owner"])
    if makes_order:
        owners = dict(enumerate(order_for(season, last_order), start=1))
    elif len(drafts):
        ours = drafts[drafts["season"] == season]
        real = picks_from_league(ours, everyone)
        owners = dict(zip(ours["overall_pick"].head(TEAMS), ours["owner"]))
        # From another slot than your own, you swap places with its owner.
        for place, owner in owners.items():
            if owner == me():
                owners[place] = owners[slot]
                break

done = filled(mine)
usual = everyone[everyone["adp"].notna()]
if not coming or left.empty:
    with section("Your draft is over"):
        fill_buttons(season, drafted, real, usual, (1, 0))
    if len(mine):
        with section("Your team"):
            summary(mine)
        full = fill(season, drafted, real, usual, len(picks) * TEAMS + 1)
        values = lineup_values(full, everyone, len(picks))
        team = [full[pick - 1] for pick in picks if pick <= len(full)]
        row = mock_row(me(), int(season), slot, team, values)
        with section("How your team stacks up"):
            strength(values, slot, owners)
        if real:
            with section(f"Your {season} season, played out"):
                result = season_result(int(season), full, everyone, ours, slot)
            row |= result or {}
        save_panel(row, len(changed_picks(drafted, real, picks)[0]))
    with section("What happened"):
        differences(season, drafted, real, picks)
        if st.button("Full board", icon=":material/grid_on:"):
            full_board(drafted, picks, owners)
        pick_table(
            season, drafted, all_left[all_left["adp"].notna()], picks, current, owners
        )
    st.stop()

if live:
    now = coming[0]
    up = now == current
    scoreboard(drafted, picks, owners, current, now)
    # Panels keep the page from jumping: the lines inside them change every pick.
    decide, history = st.columns([2.2, 1])
    with decide:
        with section("Your pick" if up else "Mark the pick", key="mark"):
            pick_search(everyone, all_left, season, current, up)
            fill_buttons(season, drafted, real, usual, (current, now - 1))
        plan = plan_for(season)
        planned = {p: int(n) for n, entry in plan.items() for p in entry["players"]}
        later = pick_to_wait_for(coming, now)
        number = picks.index(now) + 1
        rounds = next(rounds for rounds in turns(picks) if number in rounds)
        kicker_defense = empty_spots(mine)[1]
        if len(coming) <= len(kicker_defense):
            title = "Time for your kicker and defense"
            named = all_left[
                all_left["position"].isin(kicker_defense) & all_left["adp"].notna()
            ].head(SUGGESTIONS)
        else:
            title = "Who to take" if up else f"Likely to be there at pick {now}"
            end = len(picks) * TEAMS + 1
            named = suggestions(left, mine, current, now, later or end)
        with section(title, key="take"):
            if up and now + 1 in coming:
                st.caption(f"You also pick at {now + 1}, right after, so choose two.")
            plan_cards(plan, all_left, mine, drafted, season, rounds, current, now)
            if plan:
                st.markdown("**What the numbers suggest**")
            suggestion_cards(named, mine, season, current, now, later, planned)
            if up and number <= play_out.LAST_ROUND:
                hoped = plan_entry(plan, rounds)[1]
                hoped = [label for label in hoped if label in set(left["label"])]
                first = [*named["label"].head(TOP), *hoped, *named["label"]]
                play_out.show(
                    int(season),
                    drafted[: current - 1],
                    list(dict.fromkeys(first)),
                    slot,
                    len(picks),
                    plan,
                )
    with history:
        with section("Your team so far"):
            st.html(team_line(mine))
        with section("What's happened"):
            so_far(drafted, picks, owners, current)
            differences(season, drafted, real, picks)
    explore = section("Look deeper")
    with explore:
        positions = choose_positions(done)
        player_list, versus, second, wait = st.tabs(
            ["All players", "Compare players", "Change a pick", "Wait or take?"]
        )
    with second:
        pick_table(
            season, drafted, all_left[all_left["adp"].notna()], picks, current, owners
        )
else:
    # --- Your plan ----------------------------------------------------------
    positions = list(NAMES)
    plan = plan_for(season)
    groups = turns(picks)
    turn_key = f"turn_{season}_{slot}"
    if turn_key not in st.session_state:
        st.session_state[turn_key] = 0
    with section("1. Choose a round"):
        place = st.pills(
            "Round",
            range(len(groups)),
            format_func=lambda i: "–".join(map(str, groups[i])),
            key=turn_key,
            required=True,
            help="Two picks in a row are planned together.",
        )
        rounds = groups[place]
        here = [picks[n - 1] for n in rounds]
        now = here[0]
        title, after = st.columns([3, 1], vertical_alignment="center")
        title.subheader(
            f"{round_name(rounds)}: pick{'s' * (len(here) > 1)} "
            + " and ".join(map(str, here))
        )
        after.button(
            "Next round",
            icon=":material/arrow_forward:",
            icon_position="right",
            on_click=go_to,
            args=(turn_key, place + 1),
            disabled=place + 1 == len(groups),
            width="stretch",
        )
        coming = [pick for pick in picks if pick >= now]
        later = pick_to_wait_for(coming, now)
        if rounds[-1] > len(picks) - LAST_ROUNDS:
            st.markdown(
                "Most teams take their kicker and defense in the last two rounds."
            )
            positions = list(ALL_NAMES)
        if later is not None:
            st.markdown(advice(waiting(left, current, now, later), later, done, live))
    with section("2. Who you want"):
        wanted_positions, chosen = plan_entry(plan, rounds)
        position_key = f"want_positions_{season}_{'-'.join(map(str, rounds))}"
        st.session_state[position_key] = wanted_positions
        st.pills(
            "Positions you want",
            list(ALL_NAMES),
            format_func=ALL_NAMES.get,
            selection_mode="multi",
            key=position_key,
            help="Choose one or more, or none if you don't mind.",
            on_change=set_positions,
            args=(season, rounds, position_key),
        )
        elsewhere = {
            p: int(n)
            for n, e in plan.items()
            if int(n) not in rounds
            for p in e["players"]
        }
        free = everyone[~everyone["label"].isin([*elsewhere, *chosen])]
        typed = st.text_input(
            "Add a player you want",
            key="plan_search",
            placeholder="Type part of his name and press Enter, or tick Want below",
            icon=":material/search:",
            on_change=search_wanted,
            args=(season, rounds, free),
        )
        with st.container():
            choose_match(typed, everyone, free, add_wanted, (season, rounds))
        by_label = everyone.set_index("label", drop=False)
        with st.container(gap="small"):
            for order, label in enumerate(p for p in chosen if p in by_label.index):
                player = by_label.loc[label]
                name, up, drop = st.columns([8, 1, 1], vertical_alignment="center")
                line = about(f"{facts(player)} · {odds_text(player, 1, now)}")
                name.html(player_row(player, [line], order + 1))
                up.button(
                    "",
                    icon=":material/arrow_upward:",
                    key=f"up_{label}",
                    help="Move up",
                    disabled=order == 0,
                    on_click=move_up,
                    args=(season, rounds, label),
                )
                drop.button(
                    "",
                    icon=":material/close:",
                    key=f"drop_{label}",
                    help="Take off your list",
                    on_click=drop_wanted,
                    args=(season, rounds, label),
                )
        with st.container(horizontal=True):
            st.button(
                "Take this plan to the live draft",
                icon=":material/play_arrow:",
                type="primary",
                on_click=go_live,
            )
            with st.popover("Clear plan"):
                st.markdown(f"Remove your whole {season} plan?")
                st.button("Yes, clear it", on_click=clear_plan, args=(season,))
    with section("3. Find players"):
        player_list, versus, whole, wait = st.tabs(
            ["Players", "Compare players", "Your whole plan", "Wait or take?"]
        )
    plan_panel(plan, int(season), slot, len(picks))
    # --- The whole draft at a glance ----------------------------------------
    glance = whole_plan(everyone, picks, plan)
    glance_key = f"glance_{season}_{slot}"
    whole.dataframe(
        glance,
        hide_index=True,
        height=fit(len(glance)),
        key=glance_key,
        on_select=lambda: open_row(turn_key, glance_key, groups),
        selection_mode="single-row",
        column_config={
            "Round": st.column_config.NumberColumn(width=50),
            "Pick": st.column_config.NumberColumn(width=45),
            "You want": st.column_config.TextColumn(
                width=220,
                help="Your plan, with each player's chance of still being there.",
            ),
            "Hardest to wait on": st.column_config.TextColumn(
                width=150,
                help="The position that loses the most extra points by your next turn, "
                "and how many.",
            ),
        },
    )
    whole.caption(
        "Tick a round to open it. Each position shows the best player likely to be "
        "there, with his extra points."
    )

# --- Take now or wait -------------------------------------------------------
later = pick_to_wait_for(coming, now)
with wait:
    if later is not None and set(positions) & set(NAMES):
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
            column_config={
                "Waiting costs": st.column_config.NumberColumn(
                    help=GLOSSARY["Waiting costs"]
                ),
                f"Best at pick {now}": st.column_config.TextColumn(
                    help="Who's most likely to be the best one left."
                ),
                f"Best at pick {later}": st.column_config.TextColumn(
                    help="Who's most likely to be the best one left by then."
                ),
                "Points now": st.column_config.NumberColumn(
                    help="Extra points to expect if you take one now, averaged over "
                    "everyone who might be there."
                ),
                "Points later": st.column_config.NumberColumn(
                    help="Extra points to expect if you wait."
                ),
            },
        )

with versus:
    compare(everyone, int(season), current, now, later)

# --- The players ------------------------------------------------------------
with player_list:
    listed = all_left[all_left["adp"].notna()]
    find, view_box = st.columns([1, 1], vertical_alignment="bottom")
    find = find.text_input(
        "Find a player",
        key="find",
        placeholder="Name or NFL team",
        icon=":material/search:",
    ).strip()
    view = view_box.segmented_control(
        "Numbers to show",
        list(VIEWS),
        key="view",
        default="Value",
        required=True,
        help="**Value:** what he might return. **Last season:** how he was used and "
        "what he scored. **Risk:** how often players like him flop, and why. Press a "
        "column's name to sort by it.",
    )
    if live:
        shown = listed[listed["position"].isin(positions)]
    else:
        st.caption(
            f"Tick **Want** to put a player on your plan for {round_name(rounds).lower()}."
        )
        likely = chance_left(listed, current, now) >= STILL_THERE
        at_position = listed["position"].isin(wanted_positions or positions)
        shown = listed[
            listed["label"].isin(chosen)
            | (likely & at_position & ~listed["label"].isin(elsewhere))
        ]
    if find:
        named_so = listed["player"].str.contains(find, case=False, regex=False)
        shown = listed[named_so | listed["team"].eq(find.upper())]
        if shown.empty:
            st.markdown("Nobody left by that name or team.")
    table = pd.DataFrame(
        {
            "Player": shown["player"],
            "Pos": shown["position"],
            "Team": shown["team"],
            "Usual pick": shown["adp"],
            "Projected": shown["projection"],
            "Extra points": shown["value_avg"],
            "Best case": shown["value_high"],
            "Tier": shown["tier"],
            "Busts": shown["bust_rate"] * 100,
            "Helps": shown["useful_rate"] * 100,
            "Signs": shown["red_flags"],
            "Age": shown["age"],
            "Games": shown["games"],
            "Points": shown["last_year_points"],
            "Points a game": shown["ppg"],
            "Finish": shown["place"],
            "Touches a game": shown["touches"],
            "Targets a game": shown["targets_game"],
            "Target share": shown["target_share"] * 100,
            "Bye": shown["bye"],
            "Warning signs": shown["warning_signs"].fillna(""),
        }
    ).reset_index(drop=True)
    columns = dict(PLAYER_COLUMNS)
    for pick in dict.fromkeys([now, later]):
        if pick is not None and pick != current:
            odds = chance_left(shown, current, pick) * 100
            table.insert(
                table.columns.get_loc("Projected"), f"There at {pick}", odds.values
            )
            columns[f"There at {pick}"] = st.column_config.NumberColumn(
                format=PERCENT, help=f"Chance he's still there at pick {pick}."
            )
    basics = table.columns[: table.columns.get_loc("Projected")]
    if view == "Last season":  # it's the widest
        basics = [name for name in basics if not name.startswith("There at")]
    table = table[[*basics, *VIEWS[view]]]
    table.insert(
        0, "Photo", [photo(*photos[label], width=100) for label in shown["label"]]
    )
    columns["Photo"] = st.column_config.ImageColumn("", width=48)
    if live:
        if planned:
            rounds = shown["label"].map(planned)
            table.insert(table.columns.get_loc("Pos"), "Plan", rounds.values)
            columns["Plan"] = st.column_config.NumberColumn(
                format="%d", help="The round you planned to take him."
            )
        table.insert(0, "Drafted", False)
        columns["Drafted"] = st.column_config.CheckboxColumn(
            "Draft him" if up else f"Went at {current}",
            width=105,
            help="Tick to draft him to your team."
            if up
            else f"Tick if another team took him at pick {current}, the one that's up. "
            "It doesn't put him on your team.",
        )
        # A new key after every pick, so old ticks don't land on the wrong row.
        key = f"list_{season}_{hash((*positions, find, *drafted))}"
        st.data_editor(
            table.style.map(position_color, subset=["Pos"]),
            hide_index=True,
            placeholder="–",
            height=600,
            row_height=40,
            key=key,
            disabled=[name for name in table.columns if name != "Drafted"],
            column_config=columns,
            on_change=tick,
            args=(season, current, key, shown["label"].tolist(), up),
        )
    else:
        table.insert(0, "Want", shown["label"].isin(chosen).values)
        columns["Want"] = st.column_config.CheckboxColumn(width="small")
        key = (
            f"want_{season}_{slot}_{hash((*rounds, *wanted_positions, find, *chosen))}"
        )
        st.data_editor(
            table.style.map(position_color, subset=["Pos"]),
            hide_index=True,
            placeholder="–",
            height=600,
            row_height=40,
            key=key,
            disabled=[name for name in table.columns if name != "Want"],
            column_config=columns,
            on_change=want,
            args=(season, rounds, key, shown["label"].tolist()),
        )
    source = (
        f"aren't out yet, so **{SHORT['proj_lower']}** can't be checked"
        if players["projection"].isna().all() and makes_order
        else f"weren't saved, so **{SHORT['proj_lower']}** can't be checked"
        if players["projection"].isna().all()
        else "are RotoWire's"
        if players["projected_points"].isna().all()
        else "are ESPN's"
    )
    st.caption(
        "Point at a column's name to see what it means. "
        f"{season} preseason projections {source}."
    )

# --- Drop-offs --------------------------------------------------------------
with wait:
    st.subheader("How fast each position runs out")
    charted = [p for p in positions if p in NAMES] or list(NAMES)
    st.plotly_chart(drop_off_chart(left, charted, coming), width="stretch")
    st.caption(
        "Each mark is a player, and dotted lines are your picks. Where a line falls "
        "steeply between two of them, don't wait."
    )
