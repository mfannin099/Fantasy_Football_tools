"""Look back: how every draft went, and where seasons were won.

Reads steps 2-4: standings from step 2, grades and picks from step 3, owner
habits from step 4.

Every pick is judged by its value: the points he scored above a free pickup at
his position, against what a pick at that spot usually returns. That makes
positions comparable, which raw points don't: almost any QB outscores the RBs
and WRs taken around him.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from scipy.stats import spearmanr

from fftools import paths
from fftools.draft import ME

EARLY = "Rounds 1-3"  # step 5: value gained in these rounds goes with winning
# Stages of the draft, the same as step 5's: name -> first and last round.
STAGES = {"Rounds 1-3": (1, 3), "Rounds 4-7": (4, 7), "Rounds 8+": (8, 99)}
MIN_SEASONS = 2  # to be ranked among owners, as in step 4's profiles
NEEDED = [
    paths.GRADES_CSV,
    paths.PICKS_CSV,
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
    picks["beat_pick"] = picks["result_gain"] > 0
    for stage, (first, last) in STAGES.items():
        picks.loc[picks["round"].between(first, last), "stage"] = stage
    best = picks.loc[
        picks.groupby(["season", "round"])["value"].idxmax(),
        ["season", "round", "player", "value"],
    ]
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
    """One row per team and season: grades, record, and value by draft stage.

    Everything ending in _vs_avg, and each stage, is against that season's
    average team, because some years' picks did better than others' as a whole.
    """
    picks, standings = files["picks"], files["standings"].copy()
    stages = picks.pivot_table(
        index=["season", "owner"], columns="stage", values="result_gain", aggfunc="sum"
    )[list(STAGES)]
    stages = (stages - stages.groupby("season").transform("mean")).reset_index()
    # Per week, because 2022 had 15 regular-season weeks and later years 14.
    games = standings[["wins", "losses", "ties"]].sum(axis=1)
    standings["per_week"] = standings["points_for"] / games
    for column in ["per_week", "points_for"]:
        standings[f"{column}_vs_avg"] = vs_season_average(
            standings[column], standings["season"]
        )
    record = standings[
        ["season", "owner", "wins", "losses", "ties", "per_week_vs_avg"]
        + ["points_for_vs_avg", "regular_season_place", "made_playoffs", "final_place"]
    ]
    teams = files["grades"].merge(record, on=["season", "owner"], how="left")
    teams["lineup_vs_avg"] = vs_season_average(
        teams["actual_lineup_points"], teams["season"]
    )
    return teams.merge(stages, on=["season", "owner"], how="left")


def owner_averages(teams: pd.DataFrame) -> pd.DataFrame:
    """Each owner's average season, for owners with enough of them to rank."""
    measures = ["result_score", "lineup_vs_avg", "points_for_vs_avg", *STAGES]
    by_owner = teams.groupby("owner")
    return by_owner[measures].mean()[by_owner.size() >= MIN_SEASONS]


def place(averages: pd.DataFrame, owner: str, measure: str) -> str | None:
    """Where an owner ranks on a measure, such as "#2 of 13"."""
    if owner not in averages.index:
        return None
    rank = averages[measure].rank(ascending=False, method="min")[owner]
    return f"#{rank:.0f} of {len(averages)}"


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
        order = rows[EARLY].rank(method="first")
        positions = ["top center" if n % 2 else "bottom center" for n in order]
        fig.add_scatter(
            x=rows[EARLY],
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


def stages_chart(averages: pd.DataFrame, owner: str, c: dict) -> go.Figure:
    """Each owner's average value gained at each stage of the draft."""
    stages = list(STAGES)[::-1]  # the first stage on top
    fig = go.Figure()
    groups = [
        ("Other owners", averages[averages.index != owner], c["rest"], 9),
        (owner, averages[averages.index == owner], c["you"], 14),
    ]
    for name, rows, color, size in groups:
        long = rows[stages].stack().rename_axis(["owner", "stage"]).rename("value")
        long = long.reset_index()
        is_owner = name == owner
        fig.add_scatter(
            x=long["value"],
            y=long["stage"],
            mode="markers+text" if is_owner else "markers",
            text=long["value"].map("{:+.0f}".format) if is_owner else None,
            textposition="top center",
            name=name,
            marker={
                "color": color,
                "size": size,
                "line": {"color": c["surface"], "width": 2},
            },
            customdata=long[["owner"]],
            hovertemplate="<b>%{customdata[0]}</b><br>%{y}: %{x:+.0f}<extra></extra>",
        )
    fig.add_vline(0, line_width=1, line_color=c["line"], opacity=0.5)
    fig.update_layout(
        height=280,
        margin={"t": 40, "b": 10, "l": 10, "r": 10},
        legend={"orientation": "h", "y": 1.15, "x": 0},
        xaxis_title="Value gained per season vs the average team",
        # Room above the top row for its label.
        yaxis={
            "categoryorder": "array",
            "categoryarray": stages,
            "range": [-0.4, len(stages) - 0.4],
        },
    )
    return fig


def picks_chart(mine: pd.DataFrame, c: dict) -> go.Figure:
    """Each of one team's picks against what that pick usually returns."""
    rounds = [f"R{r}" for r in mine["round"]]
    detail = mine[
        ["player", "position", "overall_pick", "actual_points", "value", "pick_value"]
        + ["result_gain", "round_best", "round_best_value"]
    ]
    hover = (
        "<b>%{customdata[0]}</b> (%{customdata[1]}), pick %{customdata[2]}<br>"
        "%{customdata[3]:.0f} points, %{customdata[4]:.0f} above a free pickup<br>"
        "Usual for the pick: %{customdata[5]:.0f} (%{customdata[6]:+.0f})<br>"
        "Best in the round: %{customdata[7]}, %{customdata[8]:.0f}"
        "<extra></extra>"
    )
    fig = go.Figure()
    fig.add_bar(
        x=rounds,
        y=mine["value"],
        name="His value",
        marker_color=c["you"],
        customdata=detail,
        hovertemplate=hover,
    )
    # The same hover on the marker, because a bust has no bar to point at.
    fig.add_scatter(
        x=rounds,
        y=mine["pick_value"],
        mode="markers",
        name="Usual for that pick",
        marker={
            "symbol": "line-ew",
            "size": 26,
            "line": {"color": c["median"], "width": 3},
        },
        customdata=detail,
        hovertemplate=hover,
    )
    fig.add_vrect(
        x0=-0.5,
        x1=STAGES[EARLY][1] - 0.5,
        fillcolor=c["shade"],
        line_width=0,
        layer="below",
        annotation_text=EARLY,
        annotation_position="top left",
    )
    fig.update_layout(
        height=380,
        bargap=0.35,
        barcornerradius=4,
        margin={"t": 40, "b": 10, "l": 10, "r": 10},
        legend={"orientation": "h", "y": 1.1, "x": 0},
        yaxis_title="Points above a free pickup",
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
averages = owner_averages(teams)
cols = st.columns(5)
glance = [
    (
        "Results grade",
        "result_score",
        "{:.1f}",
        "Average, 1-10. 5.5 is an average team.",
    ),
    (
        "Drafted lineup",
        "lineup_vs_avg",
        "{:+.0f}",
        "Best lineup of the players you drafted, per season, against the average team.",
    ),
    (
        "Points scored",
        "points_for_vs_avg",
        "{:+.0f}",
        "Points your team really scored per regular season, against the average team.",
    ),
]
for col, (label, measure, style, explain) in zip(cols, glance):
    col.metric(
        label,
        style.format(yours[measure].mean()),
        delta=place(averages, owner, measure),
        delta_color="off",
        delta_arrow="off",
        help=explain,
    )
cols[3].metric("Playoffs", f"{int(yours['made_playoffs'].sum())} of {len(yours)}")
cols[4].metric("Titles", int((finished["final_place"] == 1).sum()))
st.caption(
    "Drafted lineup and points scored are per season, against the average team. "
    "If the drafted lineup ranks well above points scored, the difference came "
    "after the draft: waivers, trades, who started, and injuries."
)
profile = files["profiles"].set_index("owner")
if owner in profile.index:
    st.caption(f"Draft habits: {profile.at[owner, 'summary']}")

# --- Where the owner gains and loses ---------------------------------------
st.subheader("Where drafts gain and lose value")
if owner in averages.index:
    st.plotly_chart(stages_chart(averages, owner, c), width="stretch")
    st.caption(
        f"{owner}: "
        + ", ".join(
            f"{stage.lower()} {place(averages, owner, stage)}" for stage in STAGES
        )
        + ". Value gained is points above a free pickup, minus what those picks "
        "usually return. Each dot is one owner's average season, for owners with "
        f"{MIN_SEASONS} or more. A few seasons each, so read these as hints."
    )
    with st.expander("As a table"):
        st.dataframe(
            averages[list(STAGES)].sort_values(EARLY, ascending=False).reset_index(),
            hide_index=True,
            height=fit(len(averages)),
            column_config={
                "owner": "Owner",
                **{s: st.column_config.NumberColumn(format="%+.0f") for s in STAGES},
            },
        )
else:
    st.info(f"{owner} has only one season, too few to compare.")

# --- Where seasons are won -------------------------------------------------
st.subheader("Where seasons are won: rounds 1-3")
rho = spearmanr(teams[EARLY], teams["per_week_vs_avg"], nan_policy="omit")[0]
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
        teams[["season", "owner", EARLY, "per_week_vs_avg", "made_playoffs"]],
        hide_index=True,
        column_config={
            "season": st.column_config.NumberColumn("Season", format="%d"),
            "owner": "Owner",
            EARLY: st.column_config.NumberColumn(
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
        **{stage: yours[stage] for stage in STAGES},
        "ADP grade": grade(yours["adp_grade"], yours["adp_score"]),
        "Results": grade(yours["result_grade"], yours["result_score"]),
        "Lineup": yours["actual_lineup_points"],
        "Redraft": yours["optimal_lineup_points"],
        "Record": yours.apply(record, axis=1),
        "Playoffs": yours["made_playoffs"],
        "Final": yours["final_place"],
    }
)
SHARED_COLUMNS = {
    **{s: st.column_config.NumberColumn(format="%+.0f") for s in STAGES},
    "Final": st.column_config.NumberColumn(format="%d"),
}
st.dataframe(
    table,
    hide_index=True,
    height=fit(len(table)),
    column_config={
        **SHARED_COLUMNS,
        "Season": st.column_config.NumberColumn(format="%d"),
        "Lineup": st.column_config.NumberColumn(format="%.0f"),
        "Redraft": st.column_config.NumberColumn(format="%.0f"),
    },
)
st.caption(
    "Rounds 1-3, 4-7 and 8+: value gained there, against that season's average "
    "team. ADP grade: did you get players later than they usually go? It hasn't "
    "gone with winning. Results: did they beat what those picks usually return? "
    "Lineup: points from the best lineup of the players you drafted. Redraft: the "
    "same if all 12 teams drafted again knowing how the season went. It isn't a "
    "ceiling: everyone drafts better, so a great real draft can beat it."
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
    early = mine["stage"] == EARLY
    league_share = picks.loc[picks["season"] == season, "beat_pick"].mean()
    st.markdown(
        f"**{mine['beat_pick'].sum()} of {len(mine)}** picks returned more than "
        f"that pick usually does, and **{(mine['beat_pick'] & early).sum()} of "
        f"{early.sum()}** in rounds 1-3. Across the league that season, "
        f"{league_share:.0%} of picks did."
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
                "Value": mine["value"],
                "Usual": mine["pick_value"],
                "Gain": mine["result_gain"],
                "Best in the round": mine["round_best"],
                "Redraft pick": mine["optimal_pick"],
            }
        ),
        hide_index=True,
        height=fit(len(mine)),
        column_config={
            "Picks before ADP": st.column_config.NumberColumn(format="%+d"),
            **{
                name: st.column_config.NumberColumn(format="%.0f")
                for name in ["Points", "Value", "Usual"]
            },
            "Gain": st.column_config.NumberColumn(format="%+.0f"),
        },
    )
    st.caption(
        "Value: his points above a free pickup at his position, 0 at worst. Usual: "
        "what that pick has returned since 2018. Gain: value minus usual. Best in "
        "the round: the most valuable of the 12 picks. Picks before ADP: above 0 is "
        "a reach, below 0 a wait, blank if he had no ADP. Redraft pick: who should "
        "have gone here if the whole league drafted again knowing the season."
    )

# --- The league that season ------------------------------------------------
st.subheader(f"The league in {season}")
league = teams[teams["season"] == season].sort_values(
    ["final_place", "regular_season_place"]
)
league_table = pd.DataFrame(
    {
        "Owner": league["owner"],
        "Slot": league["slot"],
        **{stage: league[stage] for stage in STAGES},
        "ADP grade": grade(league["adp_grade"], league["adp_score"]),
        "Results": grade(league["result_grade"], league["result_score"]),
        "Record": league.apply(record, axis=1),
        "Playoffs": league["made_playoffs"],
        "Final": league["final_place"],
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
    column_config=SHARED_COLUMNS,
)

# --- Owner habits -----------------------------------------------------------
st.subheader("Owner habits")
st.dataframe(
    files["profiles"][
        ["owner", "usual_start", "first_qb_round", "first_te_round"]
        + ["picks_before_adp", "summary"]
    ],
    hide_index=True,
    height=fit(len(files["profiles"])),
    column_config={
        "owner": "Owner",
        "usual_start": "Usual start",
        "first_qb_round": st.column_config.NumberColumn("First QB", format="%.1f"),
        "first_te_round": st.column_config.NumberColumn("First TE", format="%.1f"),
        "picks_before_adp": st.column_config.NumberColumn("Vs ADP", format="%+.1f"),
        "summary": st.column_config.TextColumn("Summary", width="large"),
    },
)
st.caption(
    "Owners with two or more seasons. First QB and TE: the average round. Vs ADP: "
    "picks taken ahead of ADP, so above 0 reaches and below 0 waits."
)
