"""Look back: how every draft went, and where seasons were won.

Reads steps 1-4: player points from step 1, standings from step 2, grades and
picks from step 3, owner habits from step 4.

Picks are judged in points above replacement (what a free pickup at the
position scored), not raw points, so positions compare fairly: against raw
points, 79% of QBs taken in rounds 1-12 beat their round's median, because
even a waiver-wire QB scores a lot.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from scipy.stats import spearmanr

from fftools import paths
from fftools.lineup import above_replacement

ME = "Matt Fannin"
EARLY_ROUNDS = 3  # step 5: value gained in these rounds goes with winning
NEEDED = [
    paths.GRADES_CSV,
    paths.PICKS_CSV,
    paths.PLAYER_POINTS_CSV,
    paths.STANDINGS_CSV,
    paths.PROFILES_CSV,
]


def palette() -> dict[str, str]:
    """Chart colors for the current light or dark theme."""
    if st.context.theme.type == "dark":
        return {
            "you": "#338ced",
            "rest": "#5c5c5c",
            "surface": "#0e1117",
            "line": "#9c9c9c",
            "median": "#efefef",
            "shade": "rgba(255,255,255,0.06)",
        }
    return {
        "you": "#257de0",
        "rest": "#b5b5b5",
        "surface": "#ffffff",
        "line": "#666666",
        "median": "#191919",
        "shade": "rgba(0,0,0,0.05)",
    }


@st.cache_data
def load(stamps: tuple[float, ...]) -> dict[str, pd.DataFrame]:
    """The files this page reads. `stamps` reloads them when a step reruns."""
    picks = pd.read_csv(paths.PICKS_CSV)
    everyone = pd.read_csv(paths.PLAYER_POINTS_CSV)
    # 0 at worst: a player below replacement gets dropped for a free pickup.
    picks["value"] = above_replacement(picks, everyone).clip(lower=0).to_numpy()
    in_round = picks.groupby(["season", "round"])["value"]
    picks["round_median"] = in_round.transform("median")
    picks["vs_round"] = picks["value"] - picks["round_median"]
    best = picks.loc[in_round.idxmax(), ["season", "round", "player", "value"]]
    picks = picks.merge(
        best.rename(columns={"player": "round_best", "value": "round_best_value"}),
        on=["season", "round"],
    )
    return {
        "grades": pd.read_csv(paths.GRADES_CSV),
        "picks": picks,
        "standings": pd.read_csv(paths.STANDINGS_CSV),
        "profiles": pd.read_csv(paths.PROFILES_CSV),
    }


def vs_season_average(values: pd.Series, seasons: pd.Series) -> pd.Series:
    return values - values.groupby(seasons).transform("mean")


def team_seasons(files: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One row per team and season: grades, record, and rounds 1-3 results."""
    picks, standings = files["picks"], files["standings"].copy()
    early = (
        picks[picks["round"] <= EARLY_ROUNDS]
        .assign(beat_round=lambda p: p["vs_round"] > 0)
        .groupby(["season", "owner"])
        .agg(early_value=("result_gain", "sum"), early_beat=("beat_round", "sum"))
        .reset_index()
    )
    # Against that season's average team, because some drafts' early picks
    # did better than others' as a whole (2023 and 2024 were poor years).
    early["early_vs_avg"] = vs_season_average(early["early_value"], early["season"])
    # Per week, because 2022 had 15 regular-season weeks and later years 14.
    games = standings[["wins", "losses", "ties"]].sum(axis=1)
    standings["per_week"] = standings["points_for"] / games
    standings["per_week_vs_avg"] = vs_season_average(
        standings["per_week"], standings["season"]
    )
    record = standings[
        ["season", "owner", "wins", "losses", "ties", "per_week_vs_avg"]
        + ["regular_season_place", "made_playoffs", "final_place"]
    ]
    teams = files["grades"].merge(record, on=["season", "owner"], how="left")
    return teams.merge(early, on=["season", "owner"], how="left")


def fit(rows: int) -> int:
    """A table height that shows every row without scrolling."""
    return 35 * (rows + 1) + 3


def record(row: pd.Series) -> str:
    ties = f"-{row['ties']}" if row["ties"] else ""
    return f"{row['wins']}-{row['losses']}{ties}"


def grade(letter: pd.Series, score: pd.Series) -> pd.Series:
    return letter + " (" + score.map("{:.1f}".format) + ")"


def early_value_chart(teams: pd.DataFrame, owner: str, c: dict) -> go.Figure:
    """Every team-season: rounds 1-3 value against points per week."""
    fig = go.Figure()
    groups = [
        ("Rest of the league", teams[teams["owner"] != owner], c["rest"], 9, None),
        (owner, teams[teams["owner"] == owner], c["you"], 12, "season"),
    ]
    for name, rows, color, size, label in groups:
        # Alternate labels above and below, so close seasons don't overlap.
        order = rows["early_vs_avg"].rank(method="first")
        positions = ["top center" if n % 2 else "bottom center" for n in order]
        fig.add_scatter(
            x=rows["early_vs_avg"],
            y=rows["per_week_vs_avg"],
            mode="markers+text" if label else "markers",
            text=rows[label] if label else None,
            textposition=positions,
            name=name,
            marker={
                "color": color,
                "size": size,
                "line": {"color": c["surface"], "width": 2},
            },
            customdata=rows[["season", "owner", "wins", "losses", "made_playoffs"]],
            hovertemplate=(
                "<b>%{customdata[1]}, %{customdata[0]}</b><br>"
                "Rounds 1-3 value vs average: %{x:+.0f}<br>"
                "Points per week vs average: %{y:+.1f}<br>"
                "Record: %{customdata[2]}-%{customdata[3]}<br>"
                "Made playoffs: %{customdata[4]}<extra></extra>"
            ),
        )
    for line in (fig.add_hline, fig.add_vline):
        line(0, line_width=1, line_color=c["line"], opacity=0.5)
    fig.update_layout(
        height=440,
        margin={"t": 40, "b": 10, "l": 10, "r": 10},
        legend={"orientation": "h", "y": 1.08, "x": 0},
        xaxis_title="Rounds 1-3 value vs that season's average team",
        yaxis_title="Points per week vs that season's average",
    )
    return fig


def picks_chart(mine: pd.DataFrame, c: dict) -> go.Figure:
    """Each of one team's picks against the median pick of its round."""
    rounds = [f"R{r}" for r in mine["round"]]
    fig = go.Figure()
    fig.add_bar(
        x=rounds,
        y=mine["value"],
        name="Your pick",
        marker_color=c["you"],
        customdata=mine[
            ["player", "position", "overall_pick", "actual_points", "round_median"]
            + ["vs_round", "round_best", "round_best_value"]
        ],
        hovertemplate=(
            "<b>%{customdata[0]}</b> (%{customdata[1]}), pick %{customdata[2]}<br>"
            "%{customdata[3]:.0f} points, %{y:.0f} above replacement<br>"
            "Round median: %{customdata[4]:.0f} (%{customdata[5]:+.0f})<br>"
            "Best in the round: %{customdata[6]}, %{customdata[7]:.0f}"
            "<extra></extra>"
        ),
    )
    fig.add_scatter(
        x=rounds,
        y=mine["round_median"],
        mode="markers",
        name="Median pick of the round",
        marker={
            "symbol": "line-ew",
            "size": 26,
            "line": {"color": c["median"], "width": 3},
        },
        hovertemplate="Round median: %{y:.0f} above replacement<extra></extra>",
    )
    fig.add_vrect(
        x0=-0.5,
        x1=EARLY_ROUNDS - 0.5,
        fillcolor=c["shade"],
        line_width=0,
        layer="below",
        annotation_text="Rounds 1-3",
        annotation_position="top left",
    )
    fig.update_layout(
        height=380,
        bargap=0.35,
        barcornerradius=4,
        margin={"t": 40, "b": 10, "l": 10, "r": 10},
        legend={"orientation": "h", "y": 1.1, "x": 0},
        yaxis_title="Points above replacement",
    )
    return fig


missing = [p for p in NEEDED if not p.exists()]
if missing:
    st.error(
        "Run steps 1-4 first. Missing: " + ", ".join(p.name for p in missing),
        icon=":material/error:",
    )
    st.stop()

files = load(tuple(p.stat().st_mtime for p in NEEDED))
teams = team_seasons(files)
c = palette()

owners = sorted(teams["owner"].dropna().unique())
seasons = sorted(teams["season"].unique(), reverse=True)
with st.sidebar:
    owner = st.selectbox("Owner", owners, index=owners.index(ME) if ME in owners else 0)
    season = st.selectbox("Season", seasons)

st.title("Look back")

# --- The owner at a glance -------------------------------------------------
yours = teams[teams["owner"] == owner].sort_values("season")
finished = yours[yours["season_over"]]
cols = st.columns(4)
cols[0].metric(
    "Rounds 1-3 picks above the round median",
    f"{int(yours['early_beat'].sum())} of {EARLY_ROUNDS * len(yours)}",
)
cols[1].metric("Results grade (avg)", f"{yours['result_score'].mean():.1f}")
cols[2].metric("Playoffs", f"{int(yours['made_playoffs'].sum())} of {len(yours)}")
cols[3].metric("Titles", int((finished["final_place"] == 1).sum()))
profile = files["profiles"].set_index("owner")
if owner in profile.index:
    st.caption(f"Draft habits: {profile.at[owner, 'summary']}")
st.caption("Grades run 1-10: 5.5 is that season's average team.")

# --- Where seasons are won -------------------------------------------------
st.subheader("Where seasons are won: rounds 1-3")
rho = spearmanr(teams["early_vs_avg"], teams["per_week_vs_avg"], nan_policy="omit")[0]
st.plotly_chart(early_value_chart(teams, owner, c), width="stretch")
st.caption(
    f"Each dot is one team's season. Teams whose round 1-3 picks beat what those "
    f"picks usually return scored more (rank correlation {rho:+.2f}). Part of that "
    f"is built in, since those players' points are the team's points, so this "
    f"shows where seasons are decided, not how to pick. Nothing chosen on draft "
    f"night, like slot or strategy, lines up this clearly."
)
with st.expander("As a table"):
    st.dataframe(
        teams[["season", "owner", "early_vs_avg", "per_week_vs_avg", "made_playoffs"]],
        hide_index=True,
        column_config={
            "season": st.column_config.NumberColumn("Season", format="%d"),
            "owner": "Owner",
            "early_vs_avg": st.column_config.NumberColumn(
                "Rounds 1-3 value vs average", format="%+.0f"
            ),
            "per_week_vs_avg": st.column_config.NumberColumn(
                "Points per week vs average", format="%+.1f"
            ),
            "made_playoffs": "Made playoffs",
        },
    )

# --- The owner's drafts ----------------------------------------------------
st.subheader(f"{owner}'s drafts")
table = pd.DataFrame(
    {
        "Season": yours["season"],
        "Slot": yours["slot"],
        "Rounds 1-3 above median": yours["early_beat"].astype(int).astype(str)
        + f" of {EARLY_ROUNDS}",
        "Rounds 1-3 vs avg": yours["early_vs_avg"],
        "ADP grade": grade(yours["adp_grade"], yours["adp_score"]),
        "Results grade": grade(yours["result_grade"], yours["result_score"]),
        "Lineup points": yours["actual_lineup_points"],
        "Hindsight lineup": yours["optimal_lineup_points"],
        "Record": yours.apply(record, axis=1),
        "Playoffs": yours["made_playoffs"],
        "Final place": yours["final_place"],
    }
)
st.dataframe(
    table,
    hide_index=True,
    height=fit(len(table)),
    column_config={
        "Season": st.column_config.NumberColumn(format="%d"),
        "Rounds 1-3 vs avg": st.column_config.NumberColumn(format="%+.0f"),
        "Lineup points": st.column_config.NumberColumn(format="%.0f"),
        "Hindsight lineup": st.column_config.NumberColumn(format="%.0f"),
        "Final place": st.column_config.NumberColumn(format="%d"),
    },
)
st.caption(
    "Rounds 1-3 above median: early picks that beat the median pick of their "
    "round. Rounds 1-3 vs avg: their value against what those picks usually "
    "return, compared with that season's average team. ADP grade: did you get "
    "players later than they usually go? It hasn't gone with winning. Results "
    "grade: did they beat what those picks usually return? Lineup points: the best "
    "lineup your drafted players made. Hindsight lineup: the same for your picks "
    "in a league-wide redraft where every team knows how the season went."
)

# --- One season, pick by pick ----------------------------------------------
st.subheader(f"{season}, pick by pick")
picks = files["picks"]
mine = picks[(picks["season"] == season) & (picks["owner"] == owner)]
if mine.empty:
    st.info(f"{owner} didn't draft in {season}.")
else:
    if not teams.loc[teams["season"] == season, "season_over"].all():
        st.caption(f"{season} isn't over: points and grades can still change.")
    beat = mine["vs_round"] > 0
    early = mine["round"] <= EARLY_ROUNDS
    st.markdown(
        f"Beat the median pick of the round in **{beat.sum()} of {len(mine)}** "
        f"rounds, and **{(beat & early).sum()} of {early.sum()}** in rounds 1-3."
    )
    st.plotly_chart(picks_chart(mine, c), width="stretch")
    st.dataframe(
        pd.DataFrame(
            {
                "Round": mine["round"],
                "Pick": mine["overall_pick"],
                "Player": mine["player"],
                "Pos": mine["position"],
                "Picks before ADP": mine["adp_rank"] - mine["overall_pick"],
                "Points": mine["actual_points"],
                "Above replacement": mine["value"],
                "Round median": mine["round_median"],
                "Vs round": mine["vs_round"],
                "Best in the round": mine["round_best"],
                "Hindsight pick": mine["optimal_pick"],
            }
        ),
        hide_index=True,
        height=fit(len(mine)),
        column_config={
            "Picks before ADP": st.column_config.NumberColumn(format="%+d"),
            "Points": st.column_config.NumberColumn(format="%.0f"),
            "Above replacement": st.column_config.NumberColumn(format="%.0f"),
            "Round median": st.column_config.NumberColumn(format="%.0f"),
            "Vs round": st.column_config.NumberColumn(format="%+.0f"),
        },
    )
    st.caption(
        "Above replacement: points beyond what a free pickup at his position "
        "scored, 0 at worst. Raw points would flatter QBs, since even a waiver QB "
        "scores a lot. Round median: the middle of the 12 picks in that round of "
        "our draft. Picks before ADP: above 0 is a reach, below 0 a wait. "
        "Hindsight pick: who the league-wide hindsight redraft took at this spot."
    )

# --- The league that season ------------------------------------------------
st.subheader(f"The league in {season}")
league = teams[teams["season"] == season].sort_values(
    ["final_place", "regular_season_place"]
)
league_table = pd.DataFrame(
    {
        "Owner": league["owner"],
        "Team": league["team_name"],
        "Slot": league["slot"],
        "Rounds 1-3 above median": league["early_beat"].astype(int).astype(str)
        + f" of {EARLY_ROUNDS}",
        "Rounds 1-3 vs avg": league["early_vs_avg"],
        "ADP grade": grade(league["adp_grade"], league["adp_score"]),
        "Results grade": grade(league["result_grade"], league["result_score"]),
        "Record": league.apply(record, axis=1),
        "Playoffs": league["made_playoffs"],
        "Final place": league["final_place"],
    }
)
st.dataframe(
    league_table.style.apply(
        lambda row: (
            [f"background-color: {c['you']}22" if row["Owner"] == owner else ""]
            * len(row)
        ),
        axis=1,
    ),
    hide_index=True,
    height=fit(len(league)),
    column_config={
        "Rounds 1-3 vs avg": st.column_config.NumberColumn(format="%+.0f"),
        "Final place": st.column_config.NumberColumn(format="%d"),
    },
)

# --- Owner habits -----------------------------------------------------------
st.subheader("Owner habits")
st.dataframe(
    files["profiles"][
        ["owner", "seasons", "usual_start", "first_qb_round", "first_rb_round"]
        + ["first_wr_round", "first_te_round", "picks_before_adp", "summary"]
    ],
    hide_index=True,
    height=fit(len(files["profiles"])),
    column_config={
        "owner": "Owner",
        "seasons": "Seasons",
        "usual_start": "Usual start",
        "first_qb_round": st.column_config.NumberColumn(
            "First QB round", format="%.1f"
        ),
        "first_rb_round": st.column_config.NumberColumn(
            "First RB round", format="%.1f"
        ),
        "first_wr_round": st.column_config.NumberColumn(
            "First WR round", format="%.1f"
        ),
        "first_te_round": st.column_config.NumberColumn(
            "First TE round", format="%.1f"
        ),
        "picks_before_adp": st.column_config.NumberColumn(
            "Picks before ADP", format="%+.1f"
        ),
        "summary": "Summary",
    },
)
st.caption(
    "Owners with two or more seasons. Picks before ADP: above 0 reaches, below 0 waits."
)
