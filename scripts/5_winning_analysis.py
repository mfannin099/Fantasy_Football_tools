"""Step 5 of 7: what in the draft goes with winning, if anything.

Prints, saves nothing. Opens with the short version, then the detail:
  1. Scoring and luck  how much scoring decides wins, and how much is the
                       schedule (all-play record, 10,000 reshuffled schedules)
  2. Playoffs          does the better seed or scorer win, do champions get hot
  3. Draft choices     every draft-day choice and how the picks turned out,
                       against points, wins, playoffs and finish
  4. Strategies        each common strategy's points and playoff rate
  5. Stars and busts   how one great or one bad early pick changes a season
  6. Owners            what sticks to an owner from year to year
  7. Champions         what this league's champions' drafts had in common

2026 counts for points, wins and playoffs; final finish and titles use finished
seasons only. docs/winning-analysis.md explains each method. Needs steps 1-3
first (it reruns step 4's team summary itself).

    uv run scripts/5_winning_analysis.py    # under a minute
"""

import sys
import textwrap

import numpy as np
import pandas as pd
from scipy.stats import binomtest, rankdata

from fftools.busts import BUST_SPOTS
from fftools.paths import (
    ADP_CSV,
    GRADES_CSV,
    LEAGUE_DRAFTS_CSV,
    MATCHUPS_CSV,
    PICKS_CSV,
    PLAYER_POINTS_CSV,
    STANDINGS_CSV,
)
from fftools.progress import step
from fftools.stats import (
    exact_mean_rank_p,
    group_difference,
    icc,
    q_values,
    spearman,
)
from fftools.tendencies import STRATEGIES, add_adp, team_drafts
from fftools.winning import (
    DRAFT_DAY,
    HINDSIGHT,
    OUTCOMES,
    STAR_COUNT,
    TEAM,
    hot_in_playoffs,
    loso_r2,
    pick_values,
    playoff_games,
    simulate_schedules,
    team_seasons,
    win_rate_by_weekly_rank,
)

FACTORS = DRAFT_DAY | HINDSIGHT
LINEUP = "Drafted roster's best lineup"
OWNER_MEASURES = {
    "points_z": "Points per week",
    "win_pct": "Wins",
    "luck_wins": "Schedule luck",
    "made_playoffs": "Playoffs",
    "adp_score": "ADP score",
    "result_score": "Results score",
    "first_qb_round": "Round of first QB",
    "picks_before_adp": "Reach vs ADP",
    "lineup_z": LINEUP,
}


WIDTH = 78
CLEAR_Q = 0.10  # passes the bar for every test at once
MAYBE_P = 0.05  # would pass on its own, but could be chance among so many


def heading(title: str) -> None:
    print(f"\n{'=' * WIDTH}\n{title}\n{'=' * WIDTH}")


def show(title: str, table: pd.DataFrame | pd.Series) -> None:
    print(f"\n{title}")
    print(table.to_string())


def pct(x: float) -> str:
    return "-" if pd.isna(x) else f"{x:.0%}"


def word(p: float, q: float) -> str:
    """Plain verdict for a test: clear, maybe or nothing."""
    if q < CLEAR_Q:
        return "clear"
    return "maybe" if p < MAYBE_P else ""


def load() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    needed = (
        LEAGUE_DRAFTS_CSV,
        PLAYER_POINTS_CSV,
        ADP_CSV,
        STANDINGS_CSV,
        MATCHUPS_CSV,
        GRADES_CSV,
        PICKS_CSV,
    )
    if not all(path.exists() for path in needed):
        sys.exit("Missing data - run steps 1-3 first.")
    drafts = pd.read_csv(LEAGUE_DRAFTS_CSV)
    standings = pd.read_csv(STANDINGS_CSV)
    matchups = pd.read_csv(MATCHUPS_CSV)
    step3 = pd.read_csv(PICKS_CSV)[
        ["season", "overall_pick", "result_gain", "in_best_lineup"]
    ]
    picks = pick_values(drafts, pd.read_csv(PLAYER_POINTS_CSV)).merge(
        step3, on=["season", "overall_pick"]
    )
    summary = team_drafts(
        add_adp(drafts, pd.read_csv(ADP_CSV)), pd.read_csv(GRADES_CSV), standings
    )
    teams = team_seasons(standings, matchups, summary, picks)
    teams = teams.merge(simulate_schedules(matchups), on=TEAM)
    teams["points_vs_avg"] = teams["points_per_game"] - teams.groupby("season")[
        "points_per_game"
    ].transform("mean")
    teams["points_rank"] = (
        teams.groupby("season")["points_per_game"]
        .rank(ascending=False, method="first")
        .astype(int)
    )
    return teams, picks, matchups


def factor_tests(teams: pd.DataFrame) -> pd.DataFrame:
    """Every factor against every outcome: rho, 95% range, p and q."""
    rows = []
    for factor in FACTORS:
        for outcome in OUTCOMES:
            test = spearman(
                teams[factor], teams[outcome].astype(float), teams["season"]
            )
            rows.append({"factor": factor, "outcome": outcome, **test})
    tests = pd.DataFrame(rows)
    tests["q"] = q_values(tests["p"])
    return tests


def strategy_tests(teams: pd.DataFrame) -> pd.DataFrame:
    """Each strategy's points per week and playoff rate against the rest."""
    rows = {}
    finished = teams[teams["season_over"]]
    for name in STRATEGIES:
        flag = teams[name]
        points, p_points = group_difference(
            flag, teams["points_vs_avg"], teams["season"]
        )
        made, p_made = group_difference(
            flag, teams["made_playoffs"].astype(float), teams["season"]
        )
        rows[name] = {
            "drafts": int(flag.sum()),
            "points": points,
            "p_points": p_points,
            "playoff_rate": teams.loc[flag, "made_playoffs"].mean(),
            "playoff_diff": made,
            "p_playoffs": p_made,
            "titles": int(finished.loc[finished[name], "champion"].sum()),
        }
    table = pd.DataFrame(rows).T
    table = table[table["drafts"] > 0].astype({"drafts": int, "titles": int})
    p_all = pd.concat([table["p_points"], table["p_playoffs"]], keys=["a", "b"])
    q = q_values(p_all.astype(float))
    table["q_points"], table["q_playoffs"] = q["a"].to_numpy(), q["b"].to_numpy()
    return table


def owner_shares(teams: pd.DataFrame) -> pd.DataFrame:
    regulars = teams.groupby("owner")["season"].transform("size") >= 2
    data = teams[regulars]
    rows = {}
    for column, label in OWNER_MEASURES.items():
        value, p = icc(data[column].astype(float), data["owner"], data["season"])
        rows[label] = {"share": value, "p": p}
    return pd.DataFrame(rows).T


def rate_by_count(teams: pd.DataFrame, column: str) -> pd.DataFrame:
    """Teams grouped by 0, 1 or 2+ of something: points, wins, playoff rate."""
    groups = teams[column].clip(upper=2).map({0: "0", 1: "1", 2: "2+"})
    table = teams.groupby(groups).agg(
        teams=("owner", "size"),
        pts_per_week=("points_vs_avg", "mean"),
        wins=("wins", "mean"),
        playoffs=("made_playoffs", "mean"),
    )
    table["pts_per_week"] = table["pts_per_week"].map(lambda x: f"{x:+.1f}")
    table["wins"] = table["wins"].map(lambda x: f"{x:.1f}")
    table["playoffs"] = table["playoffs"].map(pct)
    table.index.name = None
    return table


def short_version(
    teams: pd.DataFrame,
    matchups: pd.DataFrame,
    tests: pd.DataFrame,
    strategy_table: pd.DataFrame,
    shares: pd.DataFrame,
) -> None:
    heading("THE SHORT VERSION")
    r_all = teams["all_play_pct"].corr(teams["win_pct"])
    slope = np.polyfit(teams["points_vs_avg"], teams["win_pct"] * 14, 1)[0]
    games = playoff_games(matchups, teams)
    scorer = int(games["better_scorer_won"].sum())
    day = tests[tests["factor"].isin(DRAFT_DAY)]
    gain = tests.set_index(["factor", "outcome"]).loc["gain_rounds_1_3"]
    good = strategy_table[
        (strategy_table["q_points"] < CLEAR_Q)
        | (strategy_table["q_playoffs"] < CLEAR_Q)
    ]
    busts = teams.groupby(teams["early_busts"].clip(upper=2))["made_playoffs"].mean()
    severe = teams.groupby(teams["severe_busts"].clip(upper=2))["made_playoffs"].mean()
    lines = [
        (
            f"Scoring decides most of your record, not all of it. Every 10 extra points a"
            f" week is worth about {slope * 10:.1f} wins, but {1 - r_all**2:.0%} of the"
            " spread in records is who you happened to play."
        ),
        (
            f"The playoffs are close to a coin flip. The better regular-season scorer won"
            f" only {scorer} of {len(games)} playoff games."
        ),
        f"Nothing chosen on draft night clearly goes with winning: not slot, not"
        f" positional strategy, not value against ADP ({(day['q'] < CLEAR_Q).sum()} of"
        f" {len(day)} tests pass). Strategies that do: "
        + (", ".join(good.index) if len(good) else "none")
        + ".",
        (
            f"What does is how your rounds 1-3 picks turn out. Teams whose early picks"
            f" returned the most scored more (rho {gain.loc['points_z', 'rho']:+.2f}) and"
            f" won more (rho {gain.loc['win_pct', 'rho']:+.2f})."
        ),
        (
            f"Early busts cost you. Playoff rate with 0, 1, 2+ busts in rounds 1-3:"
            f" {' / '.join(pct(v) for v in busts)} (bust = 12+ places below his cost)."
            f" Severe busts (below replacement level): {' / '.join(pct(v) for v in severe)}."
        ),
        (
            f"Owners who score well keep scoring well (owner share"
            f" {shares.loc['Points per week', 'share']:+.2f}), but their drafted rosters"
            f" don't ({shares.loc[LINEUP, 'share']:+.2f}). The lasting edge comes after the"
            " draft: waivers, trades, start/sit."
        ),
    ]
    for i, line in enumerate(lines, 1):
        print(
            textwrap.fill(line, WIDTH, initial_indent=f"{i}. ", subsequent_indent="   ")
        )


def scoring_and_luck(teams: pd.DataFrame, matchups: pd.DataFrame) -> None:
    heading("1. SCORING AND LUCK (regular season, all team-seasons)")
    r = teams["points_z"].corr(teams["win_pct"])
    r_all = teams["all_play_pct"].corr(teams["win_pct"])
    print(
        f"Points per game explains {r**2:.0%} of the spread in win %. The all-play"
        f" record\n(playing everyone every week) explains {r_all**2:.0%}; the other"
        f" {1 - r_all**2:.0%} is the schedule.\nA typical team finishes"
        f" {teams['luck_wins'].std():.1f} wins away from its all-play record"
        f" (extremes {teams['luck_wins'].min():+.1f} and"
        f" {teams['luck_wins'].max():+.1f})."
    )
    by_rank = win_rate_by_weekly_rank(matchups)
    show(
        "Chance of winning a week, by where your score ranked among the 12 that week:",
        by_rank.map(pct).rename("win").to_frame().T.rename(columns=lambda c: f"#{c}"),
    )
    table = teams.groupby("points_rank").agg(
        wins=("wins", "mean"),
        playoff_odds=("playoff_odds", "mean"),
        made_playoffs=("made_playoffs", "mean"),
    )
    table["wins"] = table["wins"].map(lambda x: f"{x:.1f}")
    for col in ["playoff_odds", "made_playoffs"]:
        table[col] = table[col].map(pct)
    table.index.name = "scoring rank"
    show(
        "By season scoring rank: average wins, playoff odds over 10,000 random\n"
        "schedules, and how often teams really made it:",
        table,
    )
    ranked = teams.sort_values("luck_wins")

    def describe(rows: pd.DataFrame) -> str:
        return "; ".join(
            f"{r.season} {r.owner} {r.luck_wins:+.1f}" for r in rows.itertuples()
        )

    print(f"\nUnluckiest schedules (wins vs all-play): {describe(ranked.head(3))}")
    print(f"Luckiest schedules: {describe(ranked.tail(3).iloc[::-1])}")
    missed = teams[~teams["made_playoffs"] & (teams["playoff_odds"] >= 0.6)]
    snuck = teams[teams["made_playoffs"] & (teams["playoff_odds"] <= 0.4)]
    print(
        f"{len(missed)} teams missed the playoffs despite 60%+ odds; {len(snuck)} made"
        " it with 40% or less."
    )


def playoffs(teams: pd.DataFrame, matchups: pd.DataFrame) -> None:
    heading("2. PLAYOFFS (finished seasons)")
    games = playoff_games(matchups, teams)
    for column, label in (
        ("better_seed_won", "better seed"),
        ("better_scorer_won", "better regular-season scorer"),
    ):
        won = int(games[column].sum())
        p = binomtest(won, len(games)).pvalue
        verdict = "unlikely to be chance" if p < 0.05 else "could be chance"
        print(
            f"The {label} won {won} of {len(games)} playoff games ({won / len(games):.0%};"
            f" {verdict}, p = {p:.2f})."
        )
    champs = teams[teams["champion"]].set_index(TEAM)
    table = champs[["regular_season_place", "points_rank"]].join(
        hot_in_playoffs(matchups, teams)
    )
    hot = (table["playoff_z"] > table["regular_z"]).all()
    table["regular_z"] = table["regular_z"].map(lambda x: f"{x:+.2f}")
    table["playoff_z"] = table["playoff_z"].map(lambda x: f"{x:+.2f}")
    table.columns = ["seed", "scoring rank", "weekly form: season", "playoffs"]
    show(
        "Champions: seed, scoring rank, and weekly form (0 = an average week,"
        "\n+1 = a big week)"
        + (". Every champion got hot in the playoffs:" if hot else ":"),
        table,
    )


def draft_choices(
    teams: pd.DataFrame, picks: pd.DataFrame, tests: pd.DataFrame
) -> None:
    heading("3. DRAFT CHOICES vs WINNING")
    print(
        "Each number ranks teams by the factor and by the result and compares the"
        "\nranks: +1 = lines up perfectly with winning, 0 = no link. 'clear' passes"
        "\nthe bar for all 72 tests at once; 'maybe' would pass alone but could be"
        "\nchance. For slot and 'round of first X', a minus means earlier is better."
    )
    cells = tests.assign(
        cell=[
            f"{r:+.2f} {word(p, q)}".rstrip()
            for r, p, q in tests[["rho", "p", "q"]].values
        ]
    ).pivot(index="factor", columns="outcome", values="cell")
    cells = cells.reindex(list(FACTORS))[list(OUTCOMES)]
    cells.index = [FACTORS[f] for f in cells.index]
    cells.columns = list(OUTCOMES.values())
    print("\nDraft day (what you choose):")
    print(cells.iloc[: len(DRAFT_DAY)].to_string())
    print("\nHow the picks turned out (known only after the season):")
    print(cells.iloc[len(DRAFT_DAY) :].to_string())

    r = teams["lineup_z"].corr(teams["points_z"])
    day_r2 = loso_r2(teams, list(DRAFT_DAY), "points_z")
    print(
        f"\nThe best lineup from your drafted roster explains {r**2:.0%} of points"
        " scored;\nthe rest is waivers, trades, start/sit and injuries."
    )
    print(
        "Predicting a season it never saw from draft-day choices alone"
        + (
            f" does worse than guessing\nan average team (R^2 {day_r2:+.2f})."
            if day_r2 <= 0
            else f" explains {day_r2:.0%} of points."
        )
    )
    by_round = picks.join(teams.set_index(TEAM)["points_z"], on=TEAM)
    rounds = pd.DataFrame(
        {
            rnd: spearman(g["result_gain"], g["points_z"], g["season"])
            for rnd, g in by_round.groupby("round")
        }
    ).T
    rounds["q"] = q_values(rounds["p"])
    print(
        "\nWhich round's pick mattered most? (how its value gained lines up with points)"
    )
    for rnd, row in rounds.iterrows():
        bar = "#" * round(max(row["rho"], 0) * 40)
        print(f"  round {rnd:>2}  {row['rho']:+.2f}  {bar} {word(row['p'], row['q'])}")


def strategies(table: pd.DataFrame) -> None:
    heading("4. STRATEGIES (each against every draft without it)")
    show_table = pd.DataFrame(
        {
            "drafts": table["drafts"],
            "pts/week vs rest": table["points"].map(lambda x: f"{x:+.1f}"),
            "made playoffs": table["playoff_rate"].map(pct),
            "titles": table["titles"],
            "verdict": [
                "clear"
                if min(qp, qo) < CLEAR_Q
                else "maybe"
                if min(pp, po) < MAYBE_P
                else "no difference"
                for qp, qo, pp, po in table[
                    ["q_points", "q_playoffs", "p_points", "p_playoffs"]
                ].values
            ],
        }
    )
    print(show_table.to_string())
    print("Half of all teams make the playoffs. Titles count finished seasons only.")


def stars_and_busts(teams: pd.DataFrame, picks: pd.DataFrame) -> None:
    heading("5. STARS AND BUSTS")
    show(
        f"Teams by how many of the season's top-{STAR_COUNT} players they drafted:",
        rate_by_count(teams, "stars"),
    )
    show(
        f"Teams by busts in rounds 1-3 (finished {BUST_SPOTS}+ places below his cost"
        " at his position):",
        rate_by_count(teams, "early_busts"),
    )
    show(
        "Teams by severe busts in rounds 1-3 (finished below replacement level):",
        rate_by_count(teams, "severe_busts"),
    )
    print(
        "pts/week = points per week against that season's average team."
        "\nStep 6 looks for the warning signs before the draft."
    )
    best = picks.sort_values("value", ascending=False).groupby("season").head(3)
    best = best.join(teams.set_index(TEAM)[["made_playoffs", "final_place"]], on=TEAM)
    print("\nEach season's 3 most valuable drafted players:")
    for season, group in best.sort_values(
        ["season", "value"], ascending=[True, False]
    ).groupby("season"):
        items = [
            f"{r.player} (rd {r.round}, {r.owner}, "
            + ("made playoffs" if r.made_playoffs else "missed playoffs")
            + ")"
            for r in group.itertuples()
        ]
        print(
            textwrap.fill(
                f"{season}: " + "; ".join(items), WIDTH, subsequent_indent="      "
            )
        )


def owners(shares: pd.DataFrame) -> None:
    heading("6. OWNERS: what sticks to an owner from year to year? (2+ seasons)")
    table = pd.DataFrame(
        {
            "owner share": shares["share"].map(lambda x: f"{x:+.2f}"),
            "verdict": [
                "sticks" if p < 0.05 else "maybe" if p < 0.20 else "doesn't stick"
                for p in shares["p"]
            ],
        }
    )
    print(table.to_string())
    print(
        "Owner share = how much of the spread is between owners rather than one owner's"
        "\nups and downs. 0 = no lasting difference; a little below 0 happens by chance."
    )


def champions(teams: pd.DataFrame, picks: pd.DataFrame) -> None:
    heading("7. CHAMPIONS (finished seasons)")
    finished = teams[teams["season_over"]]
    champs = finished[finished["champion"]]
    cols = ["season", "owner", "slot", "strategies", "stars", "early_busts"]
    cols += ["regular_season_place", "points_rank"]
    print(
        champs[cols]
        .rename(
            columns={
                "early_busts": "busts",
                "regular_season_place": "seed",
                "points_rank": "scoring rank",
            }
        )
        .fillna("")
        .to_string(index=False)
    )
    labels = FACTORS | {
        "points_z": "Points per game",
        "all_play_pct": "All-play record",
        "luck_wins": "Schedule luck",
    }
    rows = {}
    for column in labels:
        season_ranks, picked = [], []
        for _, group in finished.groupby("season"):
            ranks = pd.Series(rankdata(group[column].astype(float)), index=group.index)
            season_ranks.append(ranks.to_numpy())
            picked.append(ranks[group["champion"]].iloc[0])
        rows[labels[column]] = {
            "average rank": np.mean(picked),
            "each season": " ".join(f"{r:g}" for r in picked),
            "p": exact_mean_rank_p(season_ranks, picked),
        }
    table = pd.DataFrame(rows).T.sort_values("p").head(6)
    table["average rank"] = table["average rank"].map(lambda x: f"{x:.1f}")
    table["p"] = table["p"].map(lambda x: f"{x:.2f}")
    show(
        "Where champions ranked within their season (12 = highest, 6.5 = middle).\n"
        "The six measures furthest from the middle; p = chance 4 random teams\n"
        "would be this far:",
        table,
    )
    champ_picks = picks.merge(champs[TEAM], on=TEAM)
    repeat = champ_picks.groupby("player")["season"].nunique()
    repeat = repeat[repeat >= 2]
    print(
        "\nPlayers drafted by 2+ champions: "
        + (", ".join(f"{p} ({n})" for p, n in repeat.items()) or "none")
    )
    best = (
        champ_picks.sort_values("result_gain", ascending=False)
        .groupby("season")
        .head(1)
    )
    print(
        "Each champion's best-value pick: "
        + "; ".join(
            f"{r.season} {r.player} (rd {r.round})"
            for r in best.sort_values("season").itertuples()
        )
    )


@step(5, "Testing what goes with winning")
def main() -> None:
    pd.set_option("display.width", 200)
    teams, picks, matchups = load()
    tests = factor_tests(teams)
    strategy_table = strategy_tests(teams)
    shares = owner_shares(teams)
    finished = teams["season_over"]
    print(
        f"WHAT WINS OUR LEAGUE: {len(teams)} team-seasons"
        f" ({teams['season'].min()}-{teams['season'].max()}), {finished.sum()} in"
        f" finished seasons, {int(teams['champion'].sum())} champions."
    )
    short_version(teams, matchups, tests, strategy_table, shares)
    scoring_and_luck(teams, matchups)
    playoffs(teams, matchups)
    draft_choices(teams, picks, tests)
    strategies(strategy_table)
    stars_and_busts(teams, picks)
    owners(shares)
    champions(teams, picks)
    print("\nNext: uv run scripts/6_early_pick_busts.py")


if __name__ == "__main__":
    main()
