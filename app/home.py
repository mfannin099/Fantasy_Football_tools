"""Home: what the app does, where to go, and what the words mean."""

import pandas as pd
import streamlit as st
from shared import GLOSSARY, LIVE, PLAN, me, page_title, save, section

from fftools import paths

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
                f"**There's no {coming} board yet.** Run the draft board steps below to "
                "mock it.",
                icon=":material/download:",
            )
    return coming


STEPS = [
    ("1_get_data", "Downloads our drafts, player points, ADP and projections"),
    ("2_get_standings", "Downloads our standings and weekly scores"),
    ("3_analyze_drafts", "Grades every draft"),
    ("4_league_tendencies", "Works out how each owner drafts"),
    ("5_winning_analysis", "Prints what goes with winning. The app doesn't need it"),
    ("6_early_pick_busts", "Gets NFL history and bye weeks, and finds warning signs"),
    ("7_build_draft_board", "Builds the draft board from steps 1 and 6"),
]

with section("Update your data", "The app only reads files. These scripts make them."):
    year = data_status()
    st.markdown(
        "Open a terminal in the project folder, paste one of these, and refresh this "
        "page when it's done. Each takes a couple of minutes."
    )
    st.markdown("**Draft board only** (steps 1, 6 and 7)")
    st.code(
        'for s in scripts/[167]_*.py; do uv run "$s" || break; done', language="bash"
    )
    st.markdown("**Everything** (steps 1 to 7)")
    st.code(
        'for s in scripts/[1-7]_*.py; do uv run "$s" || break; done', language="bash"
    )
    st.markdown(
        f"""
| When | Run | What it gets you |
|---|---|---|
| **December to July**, before you mock {year} | Draft board | The latest early ADP |
| **Early January**, once the season is over | Everything | Final results, and a board that has learned from them |
| **May**, after the NFL Draft and schedule release | Draft board | Rookies and bye weeks |
| **August**, weekly, and **draft morning** | Draft board | Final ADP and projections. ESPN overwrites its projections once games start |
| **After our draft** | Everything | Our real {year} picks, to review and to practice against |

**When our league reopens on ESPN**, set `ESPN_SEASON_YEAR={year}` in the `.env` file.
Not sooner: step 1 fails until it's open.
"""
    )
    with st.expander("What each script does", icon=":material/terminal:"):
        st.markdown(
            "Run them in this order. To run just one: `uv run scripts/1_get_data.py`.\n\n"
            "| Script | What it does |\n|---|---|\n"
            + "\n".join(f"| `{name}.py` | {about} |" for name, about in STEPS)
        )

with section(
    "What the words mean", "Pointing at a column's name in any table explains it too."
):
    st.markdown("\n".join(f"- **{word}:** {text}" for word, text in GLOSSARY.items()))
