"""What every page shares: colors, the words we use, who is using the app, and
what it saves.

Each idea has one name everywhere, defined once here.
"""

import json

import pandas as pd
import streamlit as st

from fftools import paths
from fftools.draft import ME

# Chart colors, checked against the background for color-blind readers. The
# theme in .streamlit/config.toml uses the same ones.
COLORS = {
    "you": "#f0c75e",
    "rest": "#6f8579",
    "surface": "#0f1f17",
    "line": "#8fa598",
    "expected": "#f1efe6",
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

STYLE = """
<style>
/* Yard lines under each page's title, and scoreboard numbers. */
.st-key-page_title {
  padding-bottom: 0.9rem;
  background: repeating-linear-gradient(90deg,
    rgba(241,239,230,0.30) 0 2px, transparent 2px 5%) bottom left / 100% 9px no-repeat;
  border-bottom: 2px solid rgba(241,239,230,0.30);
}
/* Dark text on gold: Streamlit's white is hard to read. */
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primary"] * {
  color: #0f1f17; font-weight: 600;
}
[data-testid="stMetricValue"] { font-family: Oswald, sans-serif; }
</style>
"""


def page_title(title: str, about: str) -> None:
    """The top of every page: its name, and what it's for in a sentence."""
    st.html(STYLE)
    with st.container(key="page_title", gap="small"):
        st.title(title, anchor=False)
        st.markdown(about)


def glossary() -> None:
    st.markdown("\n".join(f"- **{word}:** {text}" for word, text in GLOSSARY.items()))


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
