"""Home: what the app does, where to go, and what the words mean."""

import streamlit as st
from shared import GLOSSARY, LIVE, PLAN, data_status, me, page_title, save, section

page_title(
    "Fantasy football draft tool",
    "See how your past drafts turned out, then plan and run your next one. It's built "
    "on every draft our league has had since 2022.",
)


def card(col, icon: str, title: str, about: str, button: str, mode: str | None) -> None:
    """One thing to do. `mode` opens the draft board in it; None opens Look back."""
    with col.container(border=True, height="stretch"):
        st.subheader(f":material/{icon}: {title}", anchor=False)
        st.markdown(about)
        pressed = st.button(button, key=f"open_{icon}", type="primary", width="stretch")
    if pressed:
        if mode is None:
            st.switch_page("look_back.py")
        st.session_state["mode"] = mode
        save(live=mode == LIVE)
        st.switch_page("draft_board.py")


st.subheader(f"Welcome, {me().split()[0].capitalize()}. What do you want to do?")
st.caption("Not you? Choose your name on the left.")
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
    "On draft day: mark each pick as it's made and get three suggestions on your "
    "turn. Or practice against a past draft.",
    "Open the live draft",
    LIVE,
)

with section("The idea in 30 seconds"):
    st.markdown(
        """
1. **Every pick has a price.** A good pick returns more than its spot usually does.
2. **Some positions run out faster.** Take the one that will be much worse by your next
   turn, and wait on the rest.
3. **It's a guide.** On our 2022-2025 drafts, always following it did about as well as
   taking the next player by ADP.
"""
    )

with section("Your data"):
    data_status()
    st.page_link(
        "instructions.py",
        label="Which scripts to run, and when",
        icon=":material/terminal:",
    )

with section(
    "What the words mean", "Pointing at a column's name in any table explains it too."
):
    st.markdown("\n".join(f"- **{word}:** {text}" for word, text in GLOSSARY.items()))
