"""How our league drafts: by round, by team-season, and by owner.

"Picks before ADP" is a player's ADP rank minus the pick he went at. Above 0
means he was taken earlier than ADP says (a reach); below 0, later (a wait).
"""

import pandas as pd

POSITIONS = ["QB", "RB", "WR", "TE", "K", "D/ST"]
SKILL = ["QB", "RB", "WR", "TE"]
FIRST_ROUND_COLUMNS = {
    pos: f"first_{pos.lower().replace('/', '')}_round" for pos in POSITIONS
}

# Common draft strategies, as rules on the rounds a team took each position in.
# A draft can match more than one.
STRATEGIES = {
    "Zero RB": lambda r: not any(x <= 4 for x in r["RB"]),
    "Hero RB": lambda r: (
        sum(x <= 2 for x in r["RB"]) == 1 and not any(3 <= x <= 5 for x in r["RB"])
    ),
    "Robust RB": lambda r: sum(x <= 5 for x in r["RB"]) >= 3,
    "WR heavy": lambda r: sum(x <= 4 for x in r["WR"]) >= 3,
    "Early QB": lambda r: min(r["QB"], default=99) <= 4,
    "Late QB": lambda r: min(r["QB"], default=0) >= 8,
    "Early TE": lambda r: min(r["TE"], default=99) <= 3,
    "Late TE": lambda r: min(r["TE"], default=0) >= 9,
    "Early K or D/ST": lambda r: min(r["K"] + r["D/ST"], default=99) <= 10,
}


def add_adp(drafts: pd.DataFrame, adp: pd.DataFrame) -> pd.DataFrame:
    """Each pick with its player's ADP rank and how far ahead of it he went."""
    picks = drafts.merge(
        adp[["season", "player_id", "adp_rank"]], on=["season", "player_id"], how="left"
    )
    picks["picks_before_adp"] = picks["adp_rank"] - picks["overall_pick"]
    return picks


def league_by_round(picks: pd.DataFrame) -> pd.DataFrame:
    """One row per round and position: how often it's taken, and against ADP."""
    rows = picks.groupby(["round", "position"]).agg(
        picks=("player_id", "size"),
        picks_before_adp=("picks_before_adp", "median"),
        typical_miss=("picks_before_adp", lambda s: s.abs().median()),
    )
    rows["share_of_round"] = rows["picks"] / rows.groupby("round")["picks"].transform(
        "sum"
    )
    order = {pos: i for i, pos in enumerate(POSITIONS)}
    rows = rows.reset_index().sort_values(
        ["round", "position"], key=lambda c: c.map(order) if c.name == "position" else c
    )
    columns = ["round", "position", "picks", "share_of_round"]
    return rows[[*columns, "picks_before_adp", "typical_miss"]].round(2)


def strategies(rounds: dict[str, list[int]]) -> list[str]:
    return [name for name, rule in STRATEGIES.items() if rule(rounds)]


def team_drafts(
    picks: pd.DataFrame, grades: pd.DataFrame, standings: pd.DataFrame
) -> pd.DataFrame:
    """One row per team and season: its shape, strategies and results."""
    rows = []
    for (season, owner), team in picks.groupby(["season", "owner"]):
        team = team.sort_values("overall_pick")
        rounds = {
            pos: team.loc[team["position"] == pos, "round"].tolist()
            for pos in POSITIONS
        }
        skill = team[team["position"].isin(SKILL)]
        row = {
            "season": season,
            "owner": owner,
            "team_name": team["team_name"].iloc[0],
            "slot": team["overall_pick"].iloc[0],
            "opening": "-".join(team["position"].iloc[:4]),
            "strategies": "; ".join(strategies(rounds)),
        }
        row |= {
            FIRST_ROUND_COLUMNS[pos]: min(rounds[pos], default=None)
            for pos in POSITIONS
        }
        row |= {f"{pos.lower()}s": len(rounds[pos]) for pos in SKILL}
        row["picks_before_adp"] = skill["picks_before_adp"].median()
        rows.append(row)
    results = grades[["season", "owner", "adp_score", "result_score"]].assign(
        lineup_points=grades["actual_lineup_points"]
    )
    places = standings[["season", "owner", "wins", "made_playoffs", "final_place"]]
    return (
        pd.DataFrame(rows)
        .merge(results, on=["season", "owner"], how="left")
        .merge(places, on=["season", "owner"], how="left")
        .round(2)
    )


def _summary(
    owner: dict,
    league: pd.Series,
    starts: pd.Series,
    strategy_counts: pd.Series,
    reach_by_position: pd.Series,
) -> str:
    """A plain sentence of the owner's clearest habits, against the league.

    Only habits seen in at least half their drafts (and at least twice), or
    clearly apart from the league average, make it in.
    """
    n = owner["seasons"]

    def habit(count: int) -> bool:
        return count >= 2 and count * 2 >= n

    parts = []
    if habit(starts.iloc[0]):
        parts.append(f"opens {starts.index[0]} in {starts.iloc[0]} of {n}")
    for name, count in strategy_counts.items():
        # QB, TE and kicker timing is said below, with the average round.
        if habit(count) and not any(pos in name for pos in ("QB", "TE", "K ")):
            parts.append(f"{name} in {count} of {n}")
    for pos in ("QB", "TE", "K"):
        column = FIRST_ROUND_COLUMNS[pos]
        gap = owner[column] - league[column]
        if gap <= -1.5:
            parts.append(f"early {pos} (round {owner[column]:.0f})")
        elif gap >= 1.5:
            parts.append(f"waits on {pos} (round {owner[column]:.0f})")
    for pos in SKILL:
        column = f"{pos.lower()}s"
        extra = owner[column] - league[column]
        if extra >= (1 if pos in ("RB", "WR") else 0.5):
            parts.append(f"drafts extra {pos}s ({owner[column]:.1f} a year)")
    reach = owner["picks_before_adp"]
    if reach >= 3:
        parts.append(f"reaches about {reach:.0f} picks ahead of ADP")
    elif reach <= -3:
        parts.append(f"waits about {-reach:.0f} picks past ADP")
    else:
        parts.append("drafts close to ADP")
    # Against the league, which reaches for every TE: only an owner's own habit.
    if not reach_by_position.empty and reach_by_position.max() >= 5:
        pos = reach_by_position.idxmax()
        extra = reach_by_position.max()
        parts.append(f"reaches for {pos}s {extra:.0f} picks more than the league")
    return "; ".join(parts)


def owner_profiles(teams: pd.DataFrame, picks: pd.DataFrame) -> pd.DataFrame:
    """One row per owner with two or more seasons: habits, results, summary."""
    seasons = teams.groupby("owner")["season"].nunique()
    owners = seasons[seasons >= 2].index
    first_columns = list(FIRST_ROUND_COLUMNS.values())
    count_columns = [f"{pos.lower()}s" for pos in SKILL]
    league = teams[first_columns + count_columns].mean()
    skill = picks[picks["position"].isin(SKILL)]
    league_reach = skill.groupby("position")["picks_before_adp"].median()
    rows = []
    for owner in owners:
        drafts = teams[teams["owner"] == owner]
        mine = skill[skill["owner"] == owner]
        n = len(drafts)
        starts = drafts["opening"].str.split("-").str[:2].str.join("-").value_counts()
        labels = drafts["strategies"].str.split("; ").explode()
        strategy_counts = labels[labels != ""].value_counts()
        by_position = mine.groupby("position")["picks_before_adp"].agg(
            ["median", "size"]
        )
        reach_by_position = (by_position["median"] - league_reach)[
            by_position["size"] >= 3
        ]
        repeats = mine.groupby("player")["season"].nunique()
        repeats = repeats[repeats >= 2].sort_values(ascending=False)
        row = {
            "owner": owner,
            "seasons": n,
            "usual_start": f"{starts.index[0]} ({starts.iloc[0]} of {n})",
            "strategies": "; ".join(f"{k} {v}/{n}" for k, v in strategy_counts.items()),
            **drafts[first_columns + count_columns].mean().round(1).to_dict(),
            "picks_before_adp": mine["picks_before_adp"].median(),
            "repeat_players": "; ".join(
                f"{p} ({c})" for p, c in repeats.head(3).items()
            ),
            "adp_score": drafts["adp_score"].mean(),
            "result_score": drafts["result_score"].mean(),
            "wins": drafts["wins"].mean(),
            "playoffs": f"{int(drafts['made_playoffs'].sum())} of {n}",
            "titles": int((drafts["final_place"] == 1).sum()),
        }
        row["summary"] = _summary(
            row, league, starts, strategy_counts, reach_by_position
        )
        rows.append(row)
    return pd.DataFrame(rows).sort_values("owner").round(2)
