"""Look back: how every draft went, and where seasons were won.

Reads steps 2-4: standings from step 2, grades and picks from step 3, owner
habits from step 4.

Every pick is judged by its extra points: what he scored above a free pickup at
his position, against what a pick at that spot is expected to return. That makes
positions comparable, which raw points don't: almost any QB outscores the RBs
and WRs taken around him.
"""

import html

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from scipy.stats import spearmanr
from shared import (
    BAD,
    COLORS,
    GOOD,
    face,
    fit,
    gain_color,
    me,
    page_title,
    photo,
    position_color,
    position_tag,
    record,
    section,
)

from fftools import paths

EARLY = "Rounds 1-3"  # step 5: value gained in these rounds goes with winning
# Stages of the draft, the same as step 5's: name -> first and last round.
STAGES = {"Rounds 1-3": (1, 3), "Rounds 4-7": (4, 7), "Rounds 8+": (8, 99)}
MIN_SEASONS = 2  # to be ranked among owners, as in step 4's profiles
NEEDED = [
    paths.LEAGUE_DRAFTS_CSV,
    paths.GRADES_CSV,
    paths.PICKS_CSV,
    paths.STANDINGS_CSV,
    paths.PROFILES_CSV,
]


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
    # Step 3 leaves out the ids that photos need; step 1's drafts have them.
    ids = pd.read_csv(paths.LEAGUE_DRAFTS_CSV)[["season", "overall_pick", "player_id"]]
    picks = picks.merge(ids, on=["season", "overall_pick"], how="left")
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


def grade(letter: pd.Series, score: pd.Series) -> pd.Series:
    return letter + " (" + score.map("{:.1f}".format) + ")"


def early_value_chart(teams: pd.DataFrame, owner: str) -> go.Figure:
    """Every team-season: rounds 1-3 value against points per week."""
    fig = go.Figure()
    groups = [
        ("Rest of the league", teams[teams["owner"] != owner], COLORS["rest"], 9, None),
        (owner, teams[teams["owner"] == owner], COLORS["you"], 12, "season"),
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
                "line": {"color": COLORS["surface"], "width": 2},
            },
            customdata=rows[["season", "owner", "wins", "losses"]].assign(
                playoffs=rows["made_playoffs"].map(
                    {True: "Made the playoffs", False: "Missed the playoffs"}
                )
            ),
            hovertemplate=(
                "<b>%{customdata[1]}, %{customdata[0]}</b><br>"
                "Gained in rounds 1-3: %{x:+.0f}<br>"
                "Points a week vs average: %{y:+.1f}<br>"
                "Record: %{customdata[2]}-%{customdata[3]}<br>"
                "%{customdata[4]}<extra></extra>"
            ),
        )
    for line in (fig.add_hline, fig.add_vline):
        line(0, line_width=1, line_color=COLORS["line"], opacity=0.5)
    fig.update_layout(
        height=440,
        margin={"t": 40, "b": 10, "l": 10, "r": 10},
        legend={"orientation": "h", "y": 1.08, "x": 0},
        xaxis_title="Extra points gained in rounds 1-3, against the average team",
        yaxis_title="Points a week, against average",
    )
    return fig


def stages_chart(averages: pd.DataFrame, owner: str) -> go.Figure:
    """Each owner's average value gained at each stage of the draft."""
    stages = list(STAGES)[::-1]  # the first stage on top
    fig = go.Figure()
    groups = [
        ("Other owners", averages[averages.index != owner], COLORS["rest"], 9),
        (owner, averages[averages.index == owner], COLORS["you"], 14),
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
                "line": {"color": COLORS["surface"], "width": 2},
            },
            customdata=long[["owner"]],
            hovertemplate="<b>%{customdata[0]}</b><br>%{y}: %{x:+.0f}<extra></extra>",
        )
    fig.add_vline(0, line_width=1, line_color=COLORS["line"], opacity=0.5)
    fig.update_layout(
        height=280,
        margin={"t": 40, "b": 10, "l": 10, "r": 10},
        legend={"orientation": "h", "y": 1.15, "x": 0},
        xaxis_title="Extra points gained per season, against the average team",
        # Room above the top row for its label.
        yaxis={
            "categoryorder": "array",
            "categoryarray": stages,
            "range": [-0.4, len(stages) - 0.4],
        },
    )
    return fig


def picks_chart(mine: pd.DataFrame) -> go.Figure:
    """Each of one team's picks against what that pick usually returns."""
    rounds = [f"R{r}" for r in mine["round"]]
    detail = mine[
        ["player", "position", "overall_pick", "actual_points", "value", "pick_value"]
        + ["result_gain", "round_best", "round_best_value"]
    ]
    hover = (
        "<b>%{customdata[0]}</b> (%{customdata[1]}), pick %{customdata[2]}<br>"
        "%{customdata[3]:.0f} points, %{customdata[4]:.0f} of them extra<br>"
        "Expected for the pick: %{customdata[5]:.0f} (%{customdata[6]:+.0f})<br>"
        "Best in the round: %{customdata[7]}, %{customdata[8]:.0f}"
        "<extra></extra>"
    )
    fig = go.Figure()
    fig.add_bar(
        x=rounds,
        y=mine["value"],
        name="Extra points",
        marker_color=COLORS["you"],
        customdata=detail,
        hovertemplate=hover,
    )
    # The same hover on the marker, because a bust has no bar to point at.
    fig.add_scatter(
        x=rounds,
        y=mine["pick_value"],
        mode="markers",
        name="Expected for that pick",
        marker={
            "symbol": "line-ew",
            "size": 26,
            "line": {"color": COLORS["expected"], "width": 3},
        },
        customdata=detail,
        hovertemplate=hover,
    )
    fig.add_vrect(
        x0=-0.5,
        x1=STAGES[EARLY][1] - 0.5,
        fillcolor=COLORS["shade"],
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
        yaxis_title="Extra points over a free pickup",
    )
    return fig


def number(style: str, explain: str) -> dict:
    """A number column: how it looks, and what it means when you point at it."""
    return st.column_config.NumberColumn(format=style, help=explain)


def text(explain: str) -> dict:
    return st.column_config.TextColumn(help=explain)


# What the columns of the season tables mean.
SEASON_COLUMNS = {
    "Season": st.column_config.NumberColumn(format="%d"),
    "Draft slot": number("%d", "Place in the draft order: 1 picks first."),
    **{
        stage: number(
            "%+.0f",
            f"Extra points gained in {stage.lower()} beyond what those picks were "
            "expected to return, against that season's average team. Above 0 is better "
            "than average.",
        )
        for stage in STAGES
    },
    "ADP grade": text(
        "Did you get players later than they usually go? A is a draft full of "
        "bargains, F is full of reaches. 5.5 is average. In our league it hasn't gone "
        "with winning."
    ),
    "Results grade": text(
        "Did your picks then score more than picks at those spots usually do? 5.5 is "
        "average, 10 is the best."
    ),
    "Best lineup": number(
        "%.0f",
        "Points from the best starting lineup you could have made from the players "
        "you drafted.",
    ),
    "Hindsight lineup": number(
        "%.0f",
        "The same if all 12 teams drafted again knowing how the season went. It isn't "
        "a ceiling: everyone drafts better, so a great real draft can beat it.",
    ),
    "Record": text("Wins and losses in the regular season."),
    "Playoffs": st.column_config.CheckboxColumn(help="Made the playoffs."),
    "Final place": number("%d", "1 is the champion. Blank until the season is over."),
}


def season_table(rows: pd.DataFrame, first: dict, lineups: bool) -> pd.DataFrame:
    """The columns both season tables share, after the ones in `first`."""
    both = {
        "Best lineup": rows["actual_lineup_points"],
        "Hindsight lineup": rows["optimal_lineup_points"],
    }
    return pd.DataFrame(
        {
            **first,
            "Draft slot": rows["slot"],
            **{stage: rows[stage] for stage in STAGES},
            "ADP grade": grade(rows["adp_grade"], rows["adp_score"]),
            "Results grade": grade(rows["result_grade"], rows["result_score"]),
            **(both if lineups else {}),
            "Record": rows.apply(record, axis=1),
            "Playoffs": rows["made_playoffs"],
            "Final place": rows["final_place"],
        }
    )


def stage_takeaway(averages: pd.DataFrame, owner: str) -> str:
    """Where an owner does best and worst in the draft, in a sentence."""
    ranks = averages[list(STAGES)].rank(ascending=False, method="min").loc[owner]
    best, worst = ranks.idxmin(), ranks.idxmax()
    if ranks[best] == ranks[worst]:
        return f"**{owner}** ranks the same at every stage of the draft."
    return (
        f"**{owner} drafts best in {best.lower()}** ({place(averages, owner, best)} "
        f"owners) and **worst in {worst.lower()}** ({place(averages, owner, worst)})."
    )


def pick_example(mine: pd.DataFrame) -> str:
    """The best and worst pick of a draft as HTML, worked through."""
    cards = ""
    for name, row in [
        ("Best pick", mine["result_gain"].idxmax()),
        ("Worst pick", mine["result_gain"].idxmin()),
    ]:
        pick = mine.loc[row]
        gain = pick["result_gain"]
        cards += (
            f'<div class="prow">{face(pick["player_id"], None, pick["position"])}'
            f'<div class="grow"><div class="meta">{name}, number '
            f"{pick['overall_pick']}</div>"
            f'<b class="name">{html.escape(pick["player"])}</b>'
            f"{position_tag(pick['position'])}"
            f'<div class="meta">Expected {pick["pick_value"]:.0f} extra points, '
            f"returned {pick['value']:.0f}</div></div>"
            f'<div class="delta" style="color:{GOOD if gain > 0 else BAD}">'
            f"{gain:+.0f}</div></div>"
        )
    return f'<div class="duo">{cards}</div>'


page_title(
    "Look back",
    "How every draft in our league turned out: which picks paid off, and where "
    "seasons were won.",
)

missing = [p for p in NEEDED if not p.exists()]
if missing:
    st.error(
        "Run scripts 1 to 4 first: see Instructions. Missing: "
        + ", ".join(p.name for p in missing),
        icon=":material/error:",
    )
    st.stop()

files = load(tuple(p.stat().st_mtime for p in NEEDED))
teams = team_seasons(files)

owners = sorted(teams["owner"].dropna().unique(), key=str.lower)
seasons = sorted(teams["season"].unique(), reverse=True)
with st.sidebar:
    owner = st.selectbox(
        "Whose drafts?",
        owners,
        index=owners.index(me()) if me() in owners else 0,
        help="Starts on you. Choose anyone in the league to see theirs.",
    )
    season = st.selectbox(
        "Season", seasons, help="For the One season and The league tabs."
    )

yours = teams[teams["owner"] == owner].sort_values("season")
finished = yours[yours["season_over"]]
averages = owner_averages(teams)
overview, one_season, whole_league, habits = st.tabs(
    ["Overview", "One season", "The league", "Owner habits"]
)

with overview:
    # --- The owner at a glance ----------------------------------------------
    with section(f"{owner} at a glance"):
        cols = st.columns(5)
        glance = [
            (
                "Results grade",
                "result_score",
                "{:.1f}",
                (
                    "Did the picks score more than picks at those spots usually do? The "
                    "average season's grade, from 1 to 10. 5.5 is an average team."
                ),
            ),
            (
                "Players drafted",
                "lineup_vs_avg",
                "{:+.0f}",
                (
                    "Points a season from the best lineup of the players drafted, against the "
                    "average team."
                ),
            ),
            (
                "Points scored",
                "points_for_vs_avg",
                "{:+.0f}",
                (
                    "Points the team really scored in a regular season, against the average "
                    "team."
                ),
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
                border=True,
                height="stretch",
            )
        cols[3].metric(
            "Playoffs",
            f"{int(yours['made_playoffs'].sum())} of {len(yours)}",
            help="Seasons that reached the playoffs.",
            border=True,
            height="stretch",
        )
        cols[4].metric(
            "Titles",
            int((finished["final_place"] == 1).sum()),
            help="Championships won, in finished seasons.",
            border=True,
            height="stretch",
        )
        st.caption(
            "Players drafted ranked well above Points scored? The difference came after "
            "the draft: waivers, trades, injuries and who started."
        )

    # --- Where the owner gains and loses ------------------------------------
    with section("Where drafts gain and lose ground"):
        if owner in averages.index:
            st.markdown(stage_takeaway(averages, owner))
            st.plotly_chart(stages_chart(averages, owner), width="stretch")
            st.caption(
                "Each dot is an owner's average season. Further right is better. "
                f"Owners with {MIN_SEASONS} or more seasons, so treat it as a hint."
            )
            with st.expander("See the numbers"):
                st.dataframe(
                    averages[list(STAGES)]
                    .sort_values(EARLY, ascending=False)
                    .reset_index()
                    .style.map(gain_color, subset=list(STAGES)),
                    hide_index=True,
                    height=fit(len(averages)),
                    column_config={
                        "owner": "Owner",
                        **{stage: SEASON_COLUMNS[stage] for stage in STAGES},
                    },
                )
        else:
            st.info(f"{owner} has only one season, too few to compare.")

    # --- The owner's drafts -------------------------------------------------
    with section(f"Every draft by {owner}"):
        st.caption("Point at a column's name to see what it means.")
        table = season_table(yours, {"Season": yours["season"]}, lineups=True)
        st.dataframe(
            table.style.map(gain_color, subset=list(STAGES)),
            hide_index=True,
            height=fit(len(table)),
            column_config=SEASON_COLUMNS,
            placeholder="–",
        )

with one_season:
    # --- One season, pick by pick -------------------------------------------
    with section(f"{owner}'s {season} draft, pick by pick"):
        picks = files["picks"]
        mine = picks[(picks["season"] == season) & (picks["owner"] == owner)]
        if mine.empty:
            st.info(
                f"{owner} didn't draft in {season}. Choose another season on the left."
            )
        else:
            if not teams.loc[teams["season"] == season, "season_over"].all():
                st.caption(f"{season} isn't over: points and grades can still change.")
            early = mine["stage"] == EARLY
            league_share = picks.loc[picks["season"] == season, "beat_pick"].mean()
            st.markdown(
                f"**{mine['beat_pick'].sum()} of {len(mine)} picks beat what was "
                f"expected**, and {(mine['beat_pick'] & early).sum()} of {early.sum()} in "
                f"rounds 1-3. Across the league that season, {league_share:.0%} did."
            )
            st.html(pick_example(mine))
            st.plotly_chart(picks_chart(mine), width="stretch")
            st.caption(
                "A bar above its white line paid off. No bar: no better than a free pickup."
            )
    if not mine.empty:
        with section("Every pick in this draft"):
            pick_columns = pd.DataFrame(
                {
                    "Photo": [photo(i, None, width=100) for i in mine["player_id"]],
                    "Round": mine["round"],
                    "Pick": mine["overall_pick"],
                    "Player": mine["player"],
                    "Pos": mine["position"],
                    "Points scored": mine["actual_points"],
                    "Extra points": mine["value"],
                    "Expected": mine["pick_value"],
                    "Beat expected by": mine["result_gain"],
                    "Reach": mine["adp_rank"] - mine["overall_pick"],
                    "Best in the round": mine["round_best"],
                    "Hindsight pick": mine["optimal_pick"],
                }
            )
            st.dataframe(
                pick_columns.style.map(gain_color, subset=["Beat expected by"]).map(
                    position_color, subset=["Pos"]
                ),
                hide_index=True,
                height=fit(len(mine)),
                placeholder="–",
                column_config={
                    "Photo": st.column_config.ImageColumn("", width=48),
                    "Round": st.column_config.NumberColumn(width=50),
                    "Pick": number("%d", "Overall pick, counting from the first."),
                    "Pos": st.column_config.TextColumn(width=45, help="Position."),
                    "Points scored": number(
                        "%.0f", "Fantasy points he scored that season."
                    ),
                    "Extra points": number(
                        "%.0f",
                        "Points above a free pickup at his position: the best player "
                        "nobody in the league was starting. 0 at worst.",
                    ),
                    "Expected": number(
                        "%.0f",
                        "The extra points a pick at this spot has usually returned since "
                        "2018.",
                    ),
                    "Beat expected by": number(
                        "%+.0f",
                        "Extra points minus Expected. Above 0 means the pick paid off.",
                    ),
                    "Reach": number(
                        "%+d",
                        "Picks before his usual spot (ADP). +10 took him 10 picks early, "
                        "-10 got him 10 picks late, a bargain. Blank if he had no ADP.",
                    ),
                    "Best in the round": text(
                        "The player with the most extra points of the 12 taken that round."
                    ),
                    "Hindsight pick": text(
                        "Who should have gone here if the whole league drafted again "
                        "knowing how the season went."
                    ),
                },
            )


with whole_league:
    # --- The league that season ---------------------------------------------
    with section(f"The league in {season}"):
        st.caption("Best finish first.")
        league = teams[teams["season"] == season].sort_values(
            ["final_place", "regular_season_place"]
        )
        league_table = season_table(league, {"Owner": league["owner"]}, lineups=False)
        st.dataframe(
            league_table.style.apply(
                lambda row: (
                    [
                        f"background-color: {COLORS['you']}22"
                        if row["Owner"] == owner
                        else ""
                    ]
                    * len(row)
                ),
                axis=1,
            ).map(gain_color, subset=list(STAGES)),
            hide_index=True,
            height=fit(len(league)),
            column_config=SEASON_COLUMNS,
            placeholder="–",
        )

    # --- Where seasons are won ----------------------------------------------
    with section("Where seasons are won: rounds 1-3"):
        st.markdown(
            "Teams whose first three picks beat expectations went on to score more."
        )
        rho = spearmanr(teams[EARLY], teams["per_week_vs_avg"], nan_policy="omit")[0]
        st.plotly_chart(early_value_chart(teams, owner), width="stretch")
        st.caption(
            "Each dot is one team's season. Top right: a strong start and a high-scoring "
            f"team. Rank correlation {rho:+.2f}, partly built in, since those players' "
            "points are the team's points."
        )
        with st.expander("See the numbers"):
            st.dataframe(
                teams[
                    ["season", "owner", EARLY, "per_week_vs_avg", "made_playoffs"]
                ].style.map(gain_color, subset=[EARLY, "per_week_vs_avg"]),
                hide_index=True,
                column_config={
                    "season": SEASON_COLUMNS["Season"],
                    "owner": "Owner",
                    EARLY: SEASON_COLUMNS[EARLY],
                    "per_week_vs_avg": st.column_config.NumberColumn(
                        "Points a week vs average",
                        format="%+.1f",
                        help="Points a week, against that season's average team.",
                    ),
                    "made_playoffs": "Playoffs",
                },
            )

# --- Owner habits -----------------------------------------------------------
with habits, section("How each owner drafts"):
    st.caption("Use it to guess what the teams around you will do.")
    st.dataframe(
        files["profiles"][
            ["owner", "usual_start", "first_qb_round", "first_te_round"]
            + ["picks_before_adp", "summary"]
        ],
        hide_index=True,
        height=fit(len(files["profiles"])),
        placeholder="–",
        column_config={
            "owner": "Owner",
            "usual_start": st.column_config.TextColumn(
                "Usual start", help="The positions they most often open with."
            ),
            "first_qb_round": st.column_config.NumberColumn(
                "First QB",
                format="%.1f",
                help="The average round they take their first quarterback.",
            ),
            "first_te_round": st.column_config.NumberColumn(
                "First TE",
                format="%.1f",
                help="The average round they take their first tight end.",
            ),
            "picks_before_adp": st.column_config.NumberColumn(
                "Reach",
                format="%+.1f",
                help="How many picks before a player's usual spot they typically take him. "
                "Above 0 reaches, below 0 waits for bargains.",
            ),
            "summary": st.column_config.TextColumn("In short", width="large"),
        },
    )
