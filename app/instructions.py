"""Instructions: which scripts the app needs, when to run them, and what each does."""

import streamlit as st
from shared import data_status, page_title, section

page_title(
    "Instructions",
    "The app only shows what's in your files. These scripts download the data and make "
    "the files.",
)

# Script, what in the app needs it, and what it does.
SCRIPTS = [
    (
        "1_get_data",
        "Look back, Draft board",
        (
            "Downloads every draft our league has had and every player's points from ESPN, "
            "plus ADP and preseason projections from public sites. Everything else builds "
            "on it, so it always goes first."
        ),
    ),
    (
        "2_get_standings",
        "Look back, playing out a mock",
        (
            "Downloads each season's standings and weekly scores from ESPN. The app uses "
            "them for records and finishes, and as the schedule a mock draft is played on."
        ),
    ),
    (
        "3_analyze_drafts",
        "Look back",
        (
            "Grades every team's draft, compares each pick with what its spot usually "
            "returns, and works out who should have gone there in hindsight."
        ),
    ),
    (
        "4_league_tendencies",
        "Look back (Owner habits)",
        (
            "Works out how each owner drafts: when they take each position, how far they "
            "reach, and the strategies they use."
        ),
    ),
    (
        "5_winning_analysis",
        "**Not needed**",
        (
            "Tests what in a draft goes with winning, and prints a report in the terminal. "
            "It saves nothing, so skip it unless you want to read the report."
        ),
    ),
    (
        "6_early_pick_busts",
        "Draft board",
        (
            "Downloads each NFL player's age, games and usage, and the bye weeks. It then "
            "finds the warning signs that go with early picks busting."
        ),
    ),
    (
        "7_build_draft_board",
        "Draft board",
        (
            "Puts steps 1 and 6 together into the board: each player's cost, tier, extra "
            "points, bust risk, bye week and warning signs, for every season."
        ),
    ),
    (
        "8_after_the_draft",
        "Look back (After the draft)",
        (
            "Downloads every week's rosters and pickups from ESPN, and works out what each "
            "team's trades, pickups and lineup calls won or lost."
        ),
    ),
]

with section("What you have now"):
    year = data_status()

with section("What the app needs"):
    st.markdown(
        """
| Part of the app | Scripts it needs |
|---|---|
| **Look back** | 1, 2, 3, 4 and 8 |
| **Draft board** | 1, 6 and 7 |
| **Playing out a finished mock** | 1 and 2, as well as the Draft board's |

**First time?** Run everything once, because step 6 also reads a file from step 2. After
that, run only the part you need.
"""
    )

with section(
    "How to run them",
    "Open a terminal in the project folder, paste one of these, and refresh the app when "
    "it's done. Each takes a couple of minutes and stops if a script fails.",
):
    for name, which, digits in [
        ("Everything", "steps 1 to 8", "1-8"),
        ("Draft board", "steps 1, 6 and 7", "167"),
        ("Look back", "steps 1 to 4, and 8", "1-48"),
    ]:
        st.markdown(f"**{name}** ({which})")
        st.code(
            f'for s in scripts/[{digits}]_*.py; do uv run "$s" || break; done',
            language="bash",
        )
    st.markdown("**Just one**")
    st.code("uv run scripts/1_get_data.py", language="bash")

with section("When to run them"):
    st.markdown(
        f"""
| When | Run | What it gets you |
|---|---|---|
| **During the season**, whenever you like | Look back | The latest scores and standings |
| **December to July**, before you mock {year} | Draft board | The latest early ADP |
| **Early January**, once the season is over | Everything | Final results, and a board that has learned from them |
| **May**, after the NFL Draft and schedule release | Draft board | Rookies and bye weeks |
| **August**, weekly, and **draft morning** | Draft board | Final ADP and projections. ESPN overwrites its projections once games start |
| **After our draft** | Everything | Our real {year} picks, to review and to practice against |

**When our league reopens on ESPN**, set `ESPN_SEASON_YEAR={year}` in the `.env` file.
Not sooner: step 1 fails until it's open.
"""
    )

with section(
    "What each script does",
    "Run them in number order: later ones read earlier ones' files.",
):
    st.markdown(
        "| Script | Needed for | What it does |\n|---|---|---|\n"
        + "\n".join(
            f"| `{name}.py` | {needed} | {about} |" for name, needed, about in SCRIPTS
        )
    )
