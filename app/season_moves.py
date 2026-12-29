"""The After the draft tab of Look back: what trades, pickups and lineup calls did.

Reads step 8's files. The method is in docs/after-the-draft.md.
"""

import html

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots
from shared import (
    BAD,
    COLORS,
    GOOD,
    face,
    fit,
    gain_color,
    position_tag,
    section,
)

from fftools import paths
from fftools.after_draft import PARTS, pickups_and_drops, roster_changes

MIN_SEASONS = 2  # to be ranked among owners, as in the Overview
SHOWN = 5  # best and worst pickups, drops and lineup calls to show
NAMES = {
    "trades": "Trades",
    "pickups": "Pickups and drops",
    "lineup_calls": "Lineup calls",
}
EXPLAIN = {
    "trades": "Points a week your trades added: what the players you drafted would "
    "have scored with those trades made, against without them.",
    "pickups": "Points a week from adding and dropping players, once your trades are "
    "counted.",
    "lineup_calls": "Points a week from who you started, against starting whoever ESPN "
    "projected highest from the same team.",
}
NEEDED = [
    paths.WEEKLY_SPLIT_CSV,
    paths.TRADES_CSV,
    paths.WEEKLY_ROSTERS_CSV,
    paths.TRANSACTIONS_CSV,
    paths.LEAGUE_DRAFTS_CSV,
    paths.WEEKLY_POINTS_CSV,
    paths.ADP_CSV,
]


@st.cache_data(show_spinner="Going through every pickup...")
def load(stamps: tuple[float, ...]) -> dict[str, pd.DataFrame]:
    """The files this tab reads. `stamps` reloads them when a step reruns."""
    weeks = pd.read_csv(paths.WEEKLY_SPLIT_CSV)
    rosters = pd.read_csv(paths.WEEKLY_ROSTERS_CSV)
    moves = pd.read_csv(paths.TRANSACTIONS_CSV)
    drafts = pd.read_csv(paths.LEAGUE_DRAFTS_CSV)
    weekly = pd.read_csv(paths.WEEKLY_POINTS_CSV)
    names = pd.concat([rosters, drafts]).drop_duplicates("player_id")
    names = names.set_index("player_id")["player"]
    seasons = []
    for season, played in weeks.groupby("season"):
        last = played["week"].max()

        def of(file: pd.DataFrame, season=season, last=last) -> pd.DataFrame:
            return file[(file["season"] == season) & (file["week"] <= last)]

        changes = roster_changes(
            of(rosters), of(moves), drafts[drafts["season"] == season]
        )
        table = pickups_and_drops(of(rosters), changes, of(weekly))
        seasons.append(table.assign(season=season))
    pickups = pd.concat(seasons, ignore_index=True)
    pickups["player"] = pickups["player_id"].map(names).fillna("Unknown")
    # Defenses have no photo, so they show their team's logo.
    teams = pd.read_csv(paths.ADP_CSV).dropna(subset=["nfl_team"])
    teams = teams.drop_duplicates("player_id").set_index("player_id")["nfl_team"]
    pickups["team"] = pickups["player_id"].map(teams)
    return {
        "weeks": weeks,
        "trades": pd.read_csv(paths.TRADES_CSV),
        "pickups": pickups.dropna(subset=["position"]),
    }


def by_season(weeks: pd.DataFrame) -> pd.DataFrame:
    """Points a week from each part, one row per owner and season."""
    weeks = weeks.assign(
        after=weeks["points"] - weeks["drafted"],
        bench=weeks["best_lineup"] - weeks["points"] + weeks["adjustment"],
    )
    columns = ["drafted", *PARTS, "adjustment", "after", "points", "bench"]
    return weeks.groupby(["season", "owner"])[columns].mean().reset_index()


def takeaway(averages: pd.DataFrame, owner: str) -> str:
    """Where an owner ranks at drafting and afterwards, and what cost or won most."""
    ranks = averages.rank(ascending=False, method="min").loc[owner]
    mine, count = averages.loc[owner], len(averages)
    after = mine["after"]
    text = (
        f"**{owner} ranks #{ranks['drafted']:.0f} of {count} owners at drafting, and "
        f"#{ranks['after']:.0f} at what comes after.** That has "
        f"{'added' if after > 0 else 'cost'} {abs(after):.1f} points a week."
    )
    part = mine[PARTS].idxmin() if after < 0 else mine[PARTS].idxmax()
    return text + (
        f" The biggest {'loss' if after < 0 else 'gain'} is from "
        f"**{NAMES[part].lower()}** ({mine[part]:+.1f} a week, "
        f"#{ranks[part]:.0f} of {count})."
    )


def parts_chart(mine: pd.DataFrame) -> go.Figure:
    """Each part's points a week by season, side by side on one scale."""
    fig = make_subplots(
        cols=len(PARTS),
        shared_yaxes=True,
        subplot_titles=list(NAMES.values()),
        horizontal_spacing=0.04,
    )
    for column, part in enumerate(PARTS, start=1):
        fig.add_bar(
            x=mine["season"].astype(str),
            y=mine[part],
            text=mine[part].map("{:+.1f}".format),
            textposition="outside",
            textfont={"color": COLORS["expected"]},
            cliponaxis=False,
            marker_color=COLORS["you"],
            customdata=mine[[f"{part}_place"]],
            hovertemplate=(
                f"<b>{NAMES[part]}, %{{x}}</b><br>%{{y:+.1f}} points a week<br>"
                "#%{customdata[0]:.0f} in the league<extra></extra>"
            ),
            row=1,
            col=column,
        )
    low, high = min(mine[PARTS].min().min(), 0), max(mine[PARTS].max().max(), 0)
    room = max((high - low) * 0.15, 1)
    fig.update_yaxes(
        range=[low - room, high + room], zeroline=True, zerolinecolor=COLORS["line"]
    )
    fig.update_yaxes(title_text="Points a week", col=1)
    fig.update_xaxes(type="category", showgrid=False)
    fig.update_layout(
        height=320,
        bargap=0.35,
        barcornerradius=4,
        showlegend=False,
        margin={"t": 40, "b": 10, "l": 10, "r": 10},
    )
    return fig


def _side(players: pd.DataFrame) -> str:
    return "<br>".join(
        f"{html.escape(p.player)} {position_tag(p.position)} "
        f'<span class="meta">{p.points_after:.0f}</span>'
        for p in players.itertuples()
    )


def trade_card(trade: pd.DataFrame) -> str:
    """One week's trading as HTML: who went each way, and what it did."""
    first = trade.iloc[0]
    effect = first["lineup_effect"]
    sides = "".join(
        f"<div><small>{label}</small><p>{_side(rows) or 'Nobody still on the team'}</p></div>"
        for label, rows in [
            ("Gave", trade[trade["side"] == "gave"]),
            ("Got", trade[trade["side"] == "got"]),
        ]
    )
    partners = ", ".join(dict.fromkeys(trade["partner"]))
    color = GOOD if effect > 0 else BAD if effect < 0 else COLORS["rest"]
    return (
        '<div class="trade"><div class="grow">'
        f'<div class="meta">{first["season"]}, week {first["week"]}, with '
        f"{html.escape(partners)}</div>"
        f'<div class="sides">{sides}</div></div>'
        f'<div class="delta" style="color:{color}">{effect:+.0f}</div></div>'
    )


def moves_list(title: str, rows: pd.DataFrame, line: str) -> str:
    """Pickups or drops as HTML. `line` says what the points are."""
    cards = "".join(
        f'<div class="prow">{face(p.player_id, p.team, p.position)}<div class="grow">'
        f'<div class="meta">{p.season}, week {p.week}</div>'
        f'<b class="name">{html.escape(p.player)}</b>{position_tag(p.position)}'
        f'<div class="meta">{p.points:.0f} points in {p.games} '
        f"{'game' if p.games == 1 else 'games'} {line}</div></div></div>"
        for p in rows.itertuples()
    )
    empty = '<div class="meta">None yet.</div>'
    return f'<div class="hall"><b>{title}</b>{cards or empty}</div>'


def show(owner: str) -> None:
    """The whole tab, for one owner."""
    missing = [file.name for file in NEEDED if not file.exists()]
    if missing:
        st.info(
            "**This tab needs script 8.** Run Look back's scripts: see Instructions. "
            f"Missing: {', '.join(missing)}",
            icon=":material/download:",
        )
        return
    files = load(tuple(file.stat().st_mtime for file in NEEDED))
    seasons = by_season(files["weeks"])
    ranks = seasons.groupby("season")[[*PARTS, "after"]].rank(
        ascending=False, method="min"
    )
    seasons = seasons.join(ranks.add_suffix("_place"))
    mine = seasons[seasons["owner"] == owner]
    if mine.empty:
        st.info(f"{owner} hasn't played a season yet.")
        return
    played = seasons.groupby("owner").size()
    averages = seasons.groupby("owner")[["drafted", "after", *PARTS]].mean()
    # Against each season's average team, because some years score more than others.
    drafted = seasons["drafted"] - seasons.groupby("season")["drafted"].transform(
        "mean"
    )
    averages["drafted"] = drafted.groupby(seasons["owner"]).mean()
    averages = averages[played >= MIN_SEASONS]

    with section("Won or lost after the draft"):
        if owner in averages.index:
            st.markdown(takeaway(averages, owner))
            places = averages.rank(ascending=False, method="min").loc[owner]
        for col, part in zip(st.columns(len(PARTS)), PARTS):
            col.metric(
                NAMES[part],
                f"{mine[part].mean():+.1f}",
                delta=f"#{places[part]:.0f} of {len(averages)}"
                if owner in averages.index
                else None,
                delta_color="off",
                delta_arrow="off",
                help=EXPLAIN[part],
                border=True,
                height="stretch",
            )
        st.plotly_chart(parts_chart(mine), width="stretch")
        st.caption(
            "Points a week in the regular season, against the drafted team left alone. "
            "It shows how things turned out, injuries included, not whether a move "
            "looked right at the time. One trade can swing a whole season."
        )
        with st.expander("See the numbers"):
            columns = {
                "season": "Season",
                "drafted": "Draft, left alone",
                **NAMES,
                "adjustment": "Score changes",
                "points": "Really scored",
                "bench": "Left on the bench",
            }
            table = mine[list(columns)].rename(columns=columns)
            style = {
                name: st.column_config.NumberColumn(format="%.1f")
                for name in ("Draft, left alone", "Really scored")
            }
            st.dataframe(
                table.style.map(gain_color, subset=list(NAMES.values())),
                hide_index=True,
                height=fit(len(table)),
                column_config={
                    "Season": st.column_config.NumberColumn(format="%d"),
                    **style,
                    **{
                        NAMES[part]: st.column_config.NumberColumn(
                            format="%+.1f", help=EXPLAIN[part]
                        )
                        for part in PARTS
                    },
                    "Score changes": st.column_config.NumberColumn(
                        format="%+.1f",
                        help="ESPN's score minus the points of the players started. "
                        "Probably changes the commissioner made.",
                    ),
                    "Left on the bench": st.column_config.NumberColumn(
                        format="%.1f",
                        help="How much more the best possible lineup would have scored. "
                        "Nobody gets this to 0: it takes knowing the scores.",
                    ),
                },
            )

    with section("Trade report"):
        trades = files["trades"]
        trades = trades[trades["owner"] == owner]
        deals = [deal for _, deal in trades.groupby(["season", "week"])]
        if not deals:
            st.markdown(f"{owner} hasn't made a trade yet.")
        else:
            effects = [deal["lineup_effect"].iloc[0] for deal in deals]
            helped = sum(effect > 0 for effect in effects)
            weeks = "week" if len(deals) == 1 else "weeks"
            st.markdown(
                f"**{helped} of {len(deals)} {weeks} of trading helped.** Together they "
                f"{'added' if sum(effects) >= 0 else 'cost'} "
                f"{abs(sum(effects)):.0f} points. The most costly come first."
            )
            order = sorted(range(len(deals)), key=effects.__getitem__)
            cards = [trade_card(deals[n]) for n in order]
            st.html(f'<div class="trades">{"".join(cards[:SHOWN])}</div>')
            if len(cards) > SHOWN:
                with st.expander(f"{len(cards) - SHOWN} more"):
                    st.html(f'<div class="trades">{"".join(cards[SHOWN:])}</div>')
            st.caption(
                "The big number is what the trade did to the starting lineup over the "
                "rest of the regular season. Beside each player is what he scored in "
                "that time, for anyone. A trade can cost points even if the player you "
                "got scored more: it depends which weeks he would have started, and "
                "whose place he took. Trades made in the same week are counted "
                "together, and a player dropped the week he arrived isn't listed."
            )

    with section("Pickups and drops"):
        moves = files["pickups"]
        moves = moves[moves["owner"] == owner]
        picked = moves[(moves["how"] == "pickup") & (moves["extra"] > 0)]
        dropped = moves[(moves["how"] == "drop") & (moves["extra"] > 0)]
        # Dropped twice in a season, he'd fill two places with the same games.
        dropped = dropped.sort_values("extra", ascending=False).drop_duplicates(
            ["season", "player_id"]
        )
        st.html(
            '<div class="duo">'
            + moves_list(
                "Best pickups", picked.nlargest(SHOWN, "extra"), "started for the team"
            )
            + moves_list(
                "Drops to regret", dropped.nlargest(SHOWN, "extra"), "after the drop"
            )
            + "</div>"
        )
        st.caption(
            "Ranked by points above what a free pickup at the same position scores in as "
            "many games, so quarterbacks don't fill the list. Regular season only."
        )

    with section("Lineup calls"):
        weeks = files["weeks"]
        weeks = weeks[(weeks["owner"] == owner) & weeks["lineup_calls"].ne(0)]
        won, lost = (weeks["lineup_calls"] > 0).sum(), (weeks["lineup_calls"] < 0).sum()
        st.markdown(
            f"**Going against ESPN's projections helped in {won} weeks and hurt in "
            f"{lost}.**"
        )
        worst = weeks[weeks["lineup_calls"] < 0].nsmallest(SHOWN, "lineup_calls")
        best = weeks[weeks["lineup_calls"] > 0].nlargest(SHOWN, "lineup_calls")
        for title, rows in [("Costliest", worst), ("Best", best)]:
            st.markdown(f"**{title}**")
            table = pd.DataFrame(
                {
                    "Season": rows["season"],
                    "Week": rows["week"],
                    "Points": rows["lineup_calls"],
                    "Started": rows["started"].fillna("Nobody: a spot was empty"),
                    "ESPN would have": rows["espn_had"].fillna("Nobody better"),
                }
            )
            st.dataframe(
                table.style.map(gain_color, subset=["Points"]),
                hide_index=True,
                height=fit(len(table)),
                column_config={
                    "Season": st.column_config.NumberColumn(format="%d", width=60),
                    "Week": st.column_config.NumberColumn(width=50),
                    "Points": st.column_config.NumberColumn(
                        format="%+.0f",
                        width=60,
                        help="What the calls added or cost that week.",
                    ),
                    "Started": st.column_config.TextColumn(
                        help="Players started that ESPN's projections would have sat, "
                        "and their points."
                    ),
                    "ESPN would have": st.column_config.TextColumn(
                        help="Who the projections would have started instead. It can "
                        "include a free agent when a spot had nobody to fill it."
                    ),
                },
            )
