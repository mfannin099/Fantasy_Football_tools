"""Home: what the app does, where to go, and what the words mean."""

import html

import pandas as pd
import streamlit as st
from shared import (
    GLOSSARY,
    LIVE,
    PLAN,
    POSITION_COLORS,
    data_status,
    image,
    me,
    photo,
    save,
    section,
)

from fftools import paths

HERO_PLAYERS = 3


def hero() -> None:
    """The top of the page, with the first players off the newest board."""
    players = ""
    if paths.DRAFT_BOARD_CSV.exists():
        board = pd.read_csv(paths.DRAFT_BOARD_CSV)
        first = board[board["season"] == board["season"].max()].head(HERO_PLAYERS)
        players = "".join(
            f'<figure style="--c:{POSITION_COLORS.get(p.position, "")}">'
            f"{image(photo(p.player_id, None, width=440))}"
            f"<figcaption><i>{place}</i>{html.escape(p.player)}</figcaption></figure>"
            for place, p in enumerate(first.itertuples(), start=1)
        )
    st.html(
        '<div class="hero"><div class="hero-text">'
        f"<h1>Welcome, {html.escape(me().split()[0].capitalize())}.<br>"
        "Let's win the draft.</h1>"
        "<p>See how your past drafts turned out, then plan and run your next one. It's "
        "built on every draft our league has had since 2022.</p></div>"
        f'<div class="hero-players">{players}</div></div>'
    )


def card(col, icon: str, title: str, about: str, button: str, mode: str | None) -> None:
    """One thing to do. `mode` opens the draft board in it; None opens Look back."""
    with col.container(key=f"panel_{icon}", height="stretch"):
        st.subheader(f":material/{icon}: {title}", anchor=False)
        st.markdown(about)
        pressed = st.button(
            button,
            key=f"open_{icon}",
            type="primary" if mode == LIVE else "secondary",
            width="stretch",
        )
    if pressed:
        if mode is None:
            st.switch_page("look_back.py")
        st.session_state["mode"] = mode
        save(live=mode == LIVE)
        st.switch_page("draft_board.py")


hero()
cols = st.columns(3)
card(
    cols[0],
    "history",
    "Review past drafts",
    "Which picks paid off, where you gain and lose ground on the league, and how "
    "everyone else drafts.",
    "Look back",
    None,
)
card(
    cols[1],
    "edit_note",
    "Plan my draft",
    "Before draft day: see who's likely to be there at each of your picks, and list "
    "the players you want.",
    "Start a plan",
    PLAN,
)
card(
    cols[2],
    "sports_football",
    "Draft live",
    "On draft day: mark each pick as it's made and get suggestions on your "
    "turn. Or practice against a past draft.",
    "Open the live draft",
    LIVE,
)

IDEAS = [
    ("Every pick has a price", "A good pick returns more than its spot usually does."),
    (
        "Some positions run out faster",
        "Take the one that will be much worse by your next turn, and wait on the rest.",
    ),
    (
        "It's a guide",
        (
            "On our 2022-2025 drafts, always following it did about as well as taking the "
            "next player by ADP."
        ),
    ),
]
idea, data = st.columns([3, 2])
with idea, section("The idea in 30 seconds", height="stretch"):
    st.html(
        '<ul class="ideas">'
        + "".join(f"<li><b>{name}</b>{text}</li>" for name, text in IDEAS)
        + "</ul>"
    )
with data, section("Your data", height="stretch"):
    data_status()
    st.page_link(
        "instructions.py",
        label="Which scripts to run, and when",
        icon=":material/terminal:",
    )

with section(
    "What the words mean", "Pointing at a column's name in any table explains it too."
):
    st.html(
        '<dl class="words">'
        + "".join(
            f"<div><dt>{word}</dt><dd>{text}</dd></div>"
            for word, text in GLOSSARY.items()
        )
        + "</dl>"
    )
