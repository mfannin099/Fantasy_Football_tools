"""What every page shares: colors, the words we use, who is using the app, and
what it saves.

Each idea has one name everywhere, defined once here.
"""

import json
import re

import pandas as pd
import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from fftools import paths
from fftools.draft import ME

# Chart colors, checked against the background for color-blind readers. The
# theme in .streamlit/config.toml uses the same ones.
COLORS = {
    "you": "#ffc845",
    "rest": "#7385a8",
    "surface": "#161f33",
    "line": "#93a3c4",
    "expected": "#eef2fa",
    "shade": "rgba(255,255,255,0.05)",
}
POSITION_COLORS = {"RB": "#3987e5", "WR": "#c98500", "QB": "#c14fc4", "TE": "#1aa37a"}
BADGES = {"RB": "blue", "WR": "orange", "QB": "violet", "TE": "green"}
GOOD, BAD = "#6fd3a4", "#ff9a8b"  # text for gains and losses

PLAN, LIVE = "Plan my draft", "Live draft"

GLOSSARY = {
    "Extra points": "How many more points a player scores over a season than a free "
    "pickup at his position: the best player nobody in the league is starting. It "
    "makes positions comparable. Quarterbacks score the most, but so do the free ones.",
    "Expected": "The extra points a pick at that spot has usually returned since "
    "2018. The first pick is expected to return far more than the 100th.",
    "Beat expected by": "A player's extra points minus what his pick was expected to "
    "return. Above 0 means the pick paid off.",
    "ADP, or usual pick": "Average draft position: where a player goes in a typical "
    "draft.",
    "Reach": "Taking a player before his usual pick. Waiting past it is a bargain.",
    "Tier": "Players at a position worth about the same. Inside a tier, take "
    "whichever you like.",
    "Waiting costs": "The extra points you'd lose at a position by leaving it until "
    "your next turn. The higher it is, the sooner to take one.",
    "Bust": "A player who finished 12 or more places below his cost at his position.",
    "Draft slot": "Your place in the draft order. The order reverses every round, so "
    "slot 12 picks 12th, then 13th.",
    "Flex": "A starting spot that a running back, wide receiver or tight end can fill.",
    "Bye": "The week a player's team doesn't play.",
}

PANEL = "#161f33"  # what sections sit on
STYLE = f"""
<style>
.stMainBlockContainer {{ padding: 3.5rem clamp(1rem, 3vw, 2.5rem) 4rem; max-width: 1500px; }}
/* The title: a broadcast caption with a gold slash. */
.st-key-page_title h1 {{
  text-transform: uppercase; letter-spacing: 0.02em; padding: 0 0 0 1rem;
  border-left: 8px solid {COLORS["you"]};
}}
/* Each section is a raised panel. */
[class*="st-key-panel_"] {{
  background: {PANEL}; border: 1px solid #2c3957; border-radius: 12px;
  padding: 1.1rem 1.25rem 1.25rem;
}}
[class*="st-key-panel_"] h3 {{ padding: 0 0 0.5rem; }}
/* Charts take their panel's color. */
.stPlotlyChart .main-svg {{ background: transparent !important; }}
.stPlotlyChart .bg {{ fill: transparent !important; }}
/* Dark text on gold: Streamlit's white is hard to read. */
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primary"] * {{
  color: #0b1120; font-weight: 600;
}}
[data-testid="stMetricValue"] {{ font-family: Oswald, sans-serif; }}
/* The scoreboard strip. */
.bug {{
  display: flex; flex-wrap: wrap; border-radius: 12px; overflow: hidden;
  border: 1px solid #2c3957; background: {PANEL};
}}
.bug div {{ flex: 1 1 130px; padding: 0.55rem 1rem; border-right: 1px solid #2c3957; }}
.bug div:last-child {{ border-right: 0; }}
.bug small {{ display: block; color: #a9b6d0; font-size: 0.8rem; }}
.bug b {{ font: 600 1.3rem Oswald, sans-serif; }}
.bug .hot {{ background: {COLORS["you"]}; color: #0b1120; }}
.bug .hot small {{ color: #0b1120; }}
/* A suggestion's numbers. */
.stats {{ display: grid; grid-template-columns: 1fr 1fr; gap: 0.35rem; }}
.stats div {{ background: #202b44; border-radius: 6px; padding: 0.25rem 0.55rem; }}
.stats small {{ display: block; color: #a9b6d0; font-size: 0.76rem; }}
.stats b {{ font: 600 1.05rem Oswald, sans-serif; }}
/* Picks: a running list, and the whole board. */
.feed {{ max-height: 520px; overflow-y: auto; }}
.pick {{
  border-left: 5px solid var(--c); background: #202b44; border-radius: 6px;
  padding: 0.3rem 0.6rem; margin-bottom: 0.35rem; line-height: 1.3; font-size: 0.92rem;
}}
.pick small {{ display: block; color: #a9b6d0; font-size: 0.78rem; }}
.pick.mine, .cell.mine {{ outline: 2px solid {COLORS["you"]}; outline-offset: -2px; }}
.board {{ display: grid; gap: 4px; overflow-x: auto; font-size: 0.76rem; }}
.board .head {{ color: #a9b6d0; text-align: center; overflow-wrap: anywhere; }}
.cell {{
  border-top: 4px solid var(--c); background: #202b44; border-radius: 5px;
  padding: 0.25rem 0.35rem; min-height: 3.4rem; line-height: 1.25;
}}
.cell small {{ display: block; color: #a9b6d0; }}
</style>
"""


def page_title(title: str, about: str) -> None:
    """The top of every page: its name, and what it's for in a sentence."""
    st.html(STYLE)
    with st.container(key="page_title", gap="small"):
        st.title(title, anchor=False)
        st.markdown(about)


def section(
    title: str, about: str | None = None, key: str | None = None
) -> DeltaGenerator:
    """A panel for one part of a page. Use it with `with`.

    Give a `key` if the title changes as you go, so the panel isn't redrawn.
    """
    panel = st.container(key="panel_" + (key or re.sub(r"\W+", "_", title.lower())))
    panel.subheader(title, anchor=False)
    if about:
        panel.caption(about)
    return panel


def fit(rows: int) -> int:
    """A table height that shows every row without scrolling."""
    return 35 * (rows + 1) + 3


def record(row: pd.Series) -> str:
    """Wins and losses, such as "9-5"."""
    ties = f"-{row['ties']:.0f}" if row["ties"] else ""
    return f"{row['wins']:.0f}-{row['losses']:.0f}{ties}"


def gain_color(value: object) -> str:
    """Green for a gain and red for a loss. The sign says the same without color."""
    if not isinstance(value, (int, float)) or pd.isna(value) or round(value) == 0:
        return ""
    return f"color: {GOOD if value > 0 else BAD}"


def position_color(position: str) -> str:
    color = POSITION_COLORS.get(position)
    return f"color: {color}; font-weight: 600" if color else ""


@st.cache_data
def _owners(stamp: float) -> list[str]:
    names = pd.read_csv(paths.LEAGUE_DRAFTS_CSV)["owner"].dropna().unique()
    return sorted(names, key=str.lower)


def owners() -> list[str]:
    """Everyone who has drafted in our league."""
    if not paths.LEAGUE_DRAFTS_CSV.exists():
        return [ME]
    return _owners(paths.LEAGUE_DRAFTS_CSV.stat().st_mtime)


def data_status() -> int:
    """Says what the files hold now. Returns the season to draft next."""
    today = pd.Timestamp.today()
    coming = today.year + 1
    if paths.DRAFT_BOARD_CSV.exists() and paths.MATCHUPS_CSV.exists():
        board = pd.read_csv(paths.DRAFT_BOARD_CSV)
        games = pd.read_csv(paths.MATCHUPS_CSV)
        season, played = int(board["season"].max()), int(games["season"].max())
        week = games.loc[games["season"] == played, "week"].max()
        coming = season if season > played else played + 1
        early = "adp_source" in board and (
            board.loc[board["season"] == season, "adp_source"].eq("Sleeper").any()
        )
        updated = pd.Timestamp(paths.DRAFT_BOARD_CSV.stat().st_mtime, unit="s")
        st.markdown(
            f"**You have now:** the {season} draft board{' (early ADP)' if early else ''}"
            f", updated {updated:%B} {updated.day}, and our league's games through week "
            f"{week} of {played}."
        )
        if season <= played and (today.month == 12 or today.year > played):
            st.info(
                f"**There's no {coming} board yet.** Run the draft board scripts to mock it.",
                icon=":material/download:",
            )
    else:
        st.info(
            "**Some of the app's files are missing.** Run every script once to make them.",
            icon=":material/download:",
        )
    return coming


def _file() -> dict:
    if not paths.TAKEN_JSON.exists():
        return {}
    return json.loads(paths.TAKEN_JSON.read_text())


def me() -> str:
    """Who is using the app, as ESPN has the name."""
    return st.session_state.get("me", ME)


def saved() -> dict:
    """This person's settings, plan and picks.

    ME's sit at the top of the file, where they were before anyone else could use
    the app. Everyone else's are under "people".
    """
    file = _file()
    return file if me() == ME else file.get("people", {}).get(me(), {})


def save(**changes: object) -> None:
    file = _file()
    if me() == ME:
        file.update(changes)
    else:
        file.setdefault("people", {}).setdefault(me(), {}).update(changes)
    paths.TAKEN_JSON.write_text(json.dumps(file, indent=1))


def _change_person() -> None:
    """Forget what the last person had open. Theirs is saved."""
    for key in list(st.session_state):
        if key != "me":
            del st.session_state[key]
    file = _file()
    file["me"] = st.session_state["me"]
    paths.TAKEN_JSON.write_text(json.dumps(file, indent=1))


def choose_person() -> None:
    """The "Who are you?" box, on every page."""
    names = owners()
    if st.session_state.get("me") not in names:
        last = _file().get("me", ME)
        st.session_state["me"] = last if last in names else names[0]
    st.sidebar.selectbox(
        "Who are you?",
        names,
        key="me",
        on_change=_change_person,
        help="Shows your drafts, and keeps your plan and picks apart from everyone "
        "else's.",
    )
