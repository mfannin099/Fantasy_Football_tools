"""What every page shares: colors, the words we use, who is using the app, and
what it saves.

Each idea has one name everywhere, defined once here.
"""

import html
import json
import re
from pathlib import Path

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
    "surface": "#141b2b",
    "line": "#93a3c4",
    "expected": "#eef1f8",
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

# The stylesheet's colors: the page, what sits on it, what sits on that, and words.
SHADES = {
    "canvas": "#0b0f19",
    "surface": COLORS["surface"],
    "raised": "#1e2840",
    "line": "rgba(255,255,255,0.09)",
    "text": COLORS["expected"],
    "muted": "#9dabc8",
    "gold": COLORS["you"],
}
STYLE = Path(__file__).parent / "style.css"
ESPN_IMAGES = "https://a.espncdn.com/combiner/i?img=/i/"


def logo(team: object) -> str | None:
    """The address of an NFL team's logo on ESPN."""
    if pd.isna(team) or team == "FA":
        return None
    return f"{ESPN_IMAGES}teamlogos/nfl/500/{str(team).lower()}.png&w=160&h=160"


def photo(player_id: object, team: object, width: int = 200) -> str | None:
    """The address of a player's photo on ESPN, or his team's logo for a defense."""
    if pd.isna(player_id) or player_id <= 0:
        return logo(team)
    path = f"headshots/nfl/players/full/{int(player_id)}.png"
    return f"{ESPN_IMAGES}{path}&w={width}&h={round(width * 0.73)}"


def image(address: str | None, kind: str = "") -> str:
    """An image as HTML. With no internet the space just stays empty."""
    if not address:
        return ""
    kind += " logo" * ("teamlogos" in address)
    return f'<img src="{html.escape(address)}" alt="" class="{kind.strip()}">'


def face(player_id: object, team: object, position: object) -> str:
    """A player's photo in a circle of his position's color."""
    color = POSITION_COLORS.get(position, COLORS["rest"])
    return (
        f'<div class="face" style="--c:{color}">{image(photo(player_id, team))}</div>'
    )


def position_tag(position: str) -> str:
    color = POSITION_COLORS.get(position, COLORS["rest"])
    return f'<span class="pos" style="--c:{color}">{html.escape(position)}</span>'


def styles() -> None:
    """The app's look. Every page needs it once."""
    colors = "".join(f"--{name}:{color};" for name, color in SHADES.items())
    st.html(f"<style>{STYLE.read_text()}:root{{{colors}}}</style>")


def page_title(title: str, about: str) -> None:
    """The top of every page: its name, and what it's for in a sentence."""
    with st.container(key="page_title", gap="small"):
        st.title(title, anchor=False)
        st.markdown(about)


def section(
    title: str, about: str | None = None, key: str | None = None, height="content"
) -> DeltaGenerator:
    """A panel for one part of a page. Use it with `with`.

    Give a `key` if the title changes as you go, so the panel isn't redrawn.
    `height="stretch"` makes panels side by side the same height.
    """
    key = "panel_" + (key or re.sub(r"\W+", "_", title.lower()))
    panel = st.container(key=key, height=height)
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
