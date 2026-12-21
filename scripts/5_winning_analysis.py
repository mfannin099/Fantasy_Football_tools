"""Step 5 of 5: what in the draft goes with winning, if anything.

Prints, saves nothing:
  1. Points and wins   how much scoring decides wins, and how much is schedule
                       luck (all-play record, 10,000 reshuffled schedules)
  2. Playoffs          does the better seed or scorer win, do champions get hot
  3. Draft factors     every draft-day and hindsight factor against points,
                       wins, playoffs and final finish, with chance accounted for
  4. Strategies        each common strategy's points and playoff rate
  5. Stars and busts   how one great or one bad early pick changes a season
  6. Owners            whether results stick to an owner from year to year
  7. Champions         what this league's champions' drafts had in common

2026 counts for points, wins and playoffs; final finish and titles use finished
seasons only. docs/winning-analysis.md explains each method. Needs steps 1-3
first (it reruns step 4's team summary itself).

    uv run scripts/5_winning_analysis.py    # under a minute
"""

import sys

import numpy as np
import pandas as pd
from scipy.stats import binomtest, rankdata

from fftools.paths import (
    ADP_CSV,
    GRADES_CSV,
    LEAGUE_DRAFTS_CSV,
    MATCHUPS_CSV,
    PICKS_CSV,
    PLAYER_POINTS_CSV,
    STANDINGS_CSV,
)
from fftools.stats import (
    exact_mean_rank_p,
    group_difference,
    icc,
    q_values,
    spearman,
    stars,
)
from fftools.tendencies import STRATEGIES, add_adp, team_drafts
from fftools.winning import (
    DRAFT_DAY,
    HINDSIGHT,
    OUTCOMES,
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


def heading(title: str) -> None:
    print(f"\n{'=' * 78}\n{title}\n{'=' * 78}")


def show(title: str, table: pd.DataFrame | pd.Series) -> None:
    print(f"\n--- {title} ---")
    print(table.to_string(float_format="{:.2f}".format))


def pct(x: float) -> str:
    return f"{x:.0%}"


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
    return teams, picks, matchups


def points_and_wins(teams: pd.DataFrame, matchups: pd.DataFrame) -> None:
    heading("1. POINTS AND WINS (all 60 team-seasons, regular season)")
    r = teams["points_z"].corr(teams["win_pct"])
    r_all = teams["all_play_pct"].corr(teams["win_pct"])
    centered = teams["points_per_game"] - teams.groupby("season")[
        "points_per_game"
    ].transform("mean")
    slope = np.polyfit(centered, teams["win_pct"] * 14, 1)[0]
    print(
        f"Points per game explains {r**2:.0%} of the spread in win % (r = {r:.2f})."
        f"\nEvery extra 10 points a week is worth about {slope * 10:.1f} wins"
        " over a 14-game season."
        f"\nThe all-play record explains {r_all**2:.0%} (r = {r_all:.2f}); the"
        f" other {1 - r_all**2:.0%} is who you happened to play."
        f"\nSchedule luck: a typical team is {teams['luck_wins'].std():.1f} wins"
        f" away from its all-play record; the extremes are"
        f" {teams['luck_wins'].min():+.1f} and {teams['luck_wins'].max():+.1f}."
        f"\nPoints against vs win %: r = {teams['against_z'].corr(teams['win_pct']):.2f};"
        f" points for vs points against: r = "
        f"{teams['points_z'].corr(teams['against_z']):.2f} (a little below 0 is"
        " expected: you never play yourself)."
    )
    by_rank = win_rate_by_weekly_rank(matchups)
    show(
        "How often you win a week, by where your score ranked that week",
        by_rank.rename("win rate").to_frame().T.rename(columns=lambda c: f"#{c}"),
    )
    teams = teams.assign(
        points_rank=teams.groupby("season")["points_per_game"]
        .rank(ascending=False, method="first")
        .astype(int)
    )
    show(
        "By season scoring rank: wins and playoff chances (odds = random schedules)",
        teams.groupby("points_rank").agg(
            wins=("wins", "mean"),
            all_play_wins=("all_play_wins", "mean"),
            playoff_odds=("playoff_odds", "mean"),
            made_playoffs=("made_playoffs", "mean"),
        ),
    )
    cols = ["season", "owner", "wins", "all_play_wins", "luck_wins", "playoff_odds"]
    cols += ["made_playoffs"]
    ranked = teams.sort_values("luck_wins")
    show("Unluckiest schedules", ranked[cols].head(4).set_index(["season", "owner"]))
    show(
        "Luckiest schedules",
        ranked[cols].tail(4).iloc[::-1].set_index(["season", "owner"]),
    )
    missed = teams[~teams["made_playoffs"] & (teams["playoff_odds"] >= 0.6)]
    snuck = teams[teams["made_playoffs"] & (teams["playoff_odds"] <= 0.4)]
    print(
        f"\n{len(missed)} teams missed the playoffs despite 60%+ odds;"
        f" {len(snuck)} made it with 40% or less."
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
        print(
            f"The {label} won {won} of {len(games)} playoff games"
            f" ({won / len(games):.0%}; chance if each game were a coin flip:"
            f" p = {p:.2f})."
        )
    print(
        "  (Games aren't fully independent: one hot team can win three, so treat"
        " p as rough.)"
    )
    hot = hot_in_playoffs(matchups, teams)
    in_playoffs = (
        teams.set_index(TEAM)["made_playoffs"] & teams.set_index(TEAM)["season_over"]
    )
    played = hot[in_playoffs.to_numpy()]
    print(
        f"Playoff teams scored {played['regular_z'].mean():+.2f} SD above the"
        f" week's average in the regular season and"
        f" {played['playoff_z'].mean():+.2f} in the playoffs."
    )
    champs = teams[teams["champion"]].set_index(TEAM)
    table = champs[["regular_season_place", "points_per_game", "playoff_odds"]].join(
        hot
    )
    table["points_rank"] = [
        int(
            (
                teams.loc[teams["season"] == season, "points_per_game"]
                > champs.loc[(season, owner), "points_per_game"]
            ).sum()
            + 1
        )
        for season, owner in champs.index
    ]
    show(
        "Champions: seed, scoring rank, and weekly z-score (regular vs playoffs)",
        table[["regular_season_place", "points_rank", "regular_z", "playoff_z"]],
    )


def draft_factors(teams: pd.DataFrame, picks: pd.DataFrame) -> pd.DataFrame:
    heading("3. DRAFT FACTORS vs OUTCOMES (Spearman rho; * q < .10, ** q < .05)")
    print(
        "Each cell ranks teams by the factor and by the outcome and correlates the"
        "\nranks: +1 = the factor lines up perfectly with winning, 0 = no link."
        "\nFor 'Round of first X' and 'Draft slot', a minus means earlier is better."
    )
    rows = []
    for factor in FACTORS:
        for outcome in OUTCOMES:
            test = spearman(
                teams[factor], teams[outcome].astype(float), teams["season"]
            )
            rows.append({"factor": factor, "outcome": outcome, **test})
    tests = pd.DataFrame(rows)
    tests["q"] = q_values(tests["p"])
    cells = tests.assign(
        cell=[f"{r:+.2f}{stars(q)}" for r, q in zip(tests["rho"], tests["q"])]
    ).pivot(index="factor", columns="outcome", values="cell")
    points = tests[tests["outcome"] == "points_z"].set_index("factor")
    cells["points 95% range"] = [
        f"{points.loc[f, 'low']:+.2f} to {points.loc[f, 'high']:+.2f}"
        for f in cells.index
    ]
    cells = cells.reindex(list(FACTORS))[[*OUTCOMES, "points 95% range"]]
    cells.index = [FACTORS[f] for f in cells.index]
    cells.columns = [*OUTCOMES.values(), "Points 95% range"]
    print("\nDraft day (what you choose)")
    print(cells.iloc[: len(DRAFT_DAY)].to_string())
    print("\nHindsight (how the picks turned out)")
    print(cells.iloc[len(DRAFT_DAY) :].to_string())

    r = teams["lineup_z"].corr(teams["points_z"])
    print(
        f"\nThe drafted roster's best lineup explains {r**2:.0%} of the spread in"
        " points scored;\nthe rest comes from waivers, trades, start/sit and injuries."
    )
    for outcome in ("points_z", "win_pct"):
        print(
            f"Draft-day factors predicting {OUTCOMES[outcome].lower()} in a season they"
            f" never saw: R^2 = {loso_r2(teams, list(DRAFT_DAY), outcome):+.2f}"
            f" (hindsight factors: {loso_r2(teams, list(HINDSIGHT), outcome):+.2f})."
        )
    print("  (R^2 at or below 0 = no better than guessing an average team.)")

    by_round = picks.join(teams.set_index(TEAM)["points_z"], on=TEAM)
    rounds = {
        rnd: spearman(g["result_gain"], g["points_z"], g["season"])
        for rnd, g in by_round.groupby("round")
    }
    rounds = pd.DataFrame(rounds).T
    rounds["q"] = q_values(rounds["p"])
    print(
        "\n--- Which round's pick mattered most? rho(that pick's value gained, points) ---"
    )
    for rnd, row in rounds.iterrows():
        bar = "#" * round(abs(row["rho"]) * 40)
        sign = "-" if row["rho"] < 0 else "+"
        print(f"  round {rnd:>2}  {row['rho']:+.2f}{stars(row['q']):2}  {sign}{bar}")
    return tests


def strategies(teams: pd.DataFrame) -> pd.DataFrame:
    heading(
        "4. STRATEGIES (difference vs drafts without it; p from within-season shuffles)"
    )
    rows = {}
    for name in STRATEGIES:
        flag = teams[name]
        points, p_points = group_difference(flag, teams["points_z"], teams["season"])
        made, p_made = group_difference(
            flag, teams["made_playoffs"].astype(float), teams["season"]
        )
        finished = teams[teams["season_over"]]
        rows[name] = {
            "drafts": int(flag.sum()),
            "points_z_diff": points,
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
    print(table.to_string(float_format="{:.2f}".format))
    print("Base playoff rate: 50%. Titles count finished seasons only.")
    return table


def stars_and_busts(teams: pd.DataFrame, picks: pd.DataFrame) -> None:
    heading("5. STARS AND BUSTS")
    for column, label in (
        ("stars", "Top-12 players drafted"),
        ("early_busts", "Busts in rounds 1-3"),
    ):
        groups = teams[column].clip(upper=2).map({0: "0", 1: "1", 2: "2+"})
        show(
            label,
            teams.groupby(groups).agg(
                teams=("owner", "size"),
                points_z=("points_z", "mean"),
                wins=("wins", "mean"),
                playoffs=("made_playoffs", "mean"),
            ),
        )
    best = picks.sort_values("value", ascending=False).groupby("season").head(3)
    best = best.join(
        teams.set_index(TEAM)[["wins", "made_playoffs", "final_place"]], on=TEAM
    )
    show(
        "Each season's 3 most valuable drafted players and their teams",
        best[
            ["season", "player", "position", "round", "owner", "value", "wins"]
            + ["made_playoffs", "final_place"]
        ]
        .sort_values(["season", "value"], ascending=[True, False])
        .set_index(["season", "player"]),
    )


def owners(teams: pd.DataFrame) -> None:
    heading("6. OWNERS: do results stick to the owner? (owners with 2+ seasons)")
    regulars = teams.groupby("owner")["season"].transform("size") >= 2
    data = teams[regulars]
    rows = {}
    for column, label in (
        ("points_z", "Points"),
        ("win_pct", "Wins"),
        ("luck_wins", "Schedule luck"),
        ("made_playoffs", "Playoffs"),
        ("adp_score", "ADP score"),
        ("result_score", "Results score"),
        ("first_qb_round", "Round of first QB"),
        ("picks_before_adp", "Reach vs ADP"),
        ("lineup_z", "Drafted roster's best lineup"),
    ):
        value, p = icc(data[column].astype(float), data["owner"], data["season"])
        rows[label] = {"owner_share": f"{value:+.2f}", "p": f"{p:.3f}"}
    print(
        "owner_share: how much of the spread is between owners rather than year to"
        "\nyear for the same owner. About 0 = it doesn't stick; habits should stick."
    )
    print(pd.DataFrame(rows).T.to_string())


def champions(teams: pd.DataFrame, picks: pd.DataFrame) -> None:
    heading("7. CHAMPIONS (4 finished seasons)")
    finished = teams[teams["season_over"]]
    champs = finished[finished["champion"]]
    cols = ["season", "owner", "slot", "opening", "strategies", "adp_score"]
    cols += ["result_score", "stars", "early_busts", "regular_season_place"]
    print(champs[cols].to_string(index=False))

    print(
        "\n--- Champions' average rank within their season (12 = highest value)."
        "\n    p = exact chance that 4 random teams (one per season) are this far"
        " from the middle ---"
    )
    labels = FACTORS | {
        "points_z": "Points per game",
        "all_play_pct": "All-play record",
        "luck_wins": "Schedule luck",
    }
    rows = {}
    for column in labels:
        season_ranks, picked = [], []
        for season, group in finished.groupby("season"):
            values = group[column].astype(float)
            ranks = pd.Series(rankdata(values), index=group.index)
            season_ranks.append(ranks.to_numpy())
            picked.append(ranks[group["champion"]].iloc[0])
        rows[labels[column]] = {
            "average_rank": np.mean(picked),
            "ranks": " ".join(f"{r:g}" for r in picked),
            "p": exact_mean_rank_p(season_ranks, picked),
        }
    table = pd.DataFrame(rows).T.sort_values("p")
    print(table.to_string(float_format="{:.2f}".format))

    champ_picks = picks.merge(champs[TEAM], on=TEAM)
    repeat = champ_picks.groupby("player")["season"].nunique()
    repeat = repeat[repeat >= 2]
    print(
        "\nPlayers drafted by 2+ champions: "
        + (", ".join(f"{p} ({n})" for p, n in repeat.items()) or "none")
    )
    show(
        "Champions' stars (top-12 players of that season) and where they went",
        champ_picks[champ_picks["star"]][
            ["season", "owner", "player", "position", "round", "value"]
        ].set_index(["season", "owner"]),
    )
    starters = picks[picks["in_best_lineup"]].copy()
    starters["band"] = pd.cut(
        starters["round"], [0, 3, 7, 99], labels=["rounds 1-3", "4-7", "8+"]
    )
    starters["champion"] = starters.set_index(TEAM).index.isin(
        champs.set_index(TEAM).index
    )
    share = starters.pivot_table(
        index="champion",
        columns="band",
        values="actual_points",
        aggfunc="sum",
        observed=False,
    )
    share = share.div(share.sum(axis=1), axis=0).rename(
        index={True: "champions", False: "everyone else"}
    )
    show("Where each drafted best lineup's points came from", share)
    best = (
        champ_picks.sort_values("result_gain", ascending=False)
        .groupby("season")
        .head(1)
    )
    show(
        "Each champion's best-value pick (most points above what that pick usually returns)",
        best[["season", "owner", "player", "position", "round", "result_gain"]]
        .sort_values("season")
        .set_index("season"),
    )


def takeaways(tests: pd.DataFrame, strategy_table: pd.DataFrame) -> None:
    heading("TAKEAWAYS: draft links that pass the multiple-testing bar (q < .10)")
    strong = tests[tests["q"] < 0.10].sort_values("q")
    for row in strong.itertuples():
        print(
            f"  {FACTORS[row.factor]} -> {OUTCOMES[row.outcome].lower()}:"
            f" rho {row.rho:+.2f} (95% {row.low:+.2f} to {row.high:+.2f}), q = {row.q:.3f}"
        )
    day = strong[strong["factor"].isin(DRAFT_DAY)]
    if day.empty:
        print(
            "  None of these are draft-day choices: nothing an owner picks on draft"
            " night\n  clears the bar. Only how the picks turned out does."
        )
    good = strategy_table[
        (strategy_table["q_points"] < 0.10) | (strategy_table["q_playoffs"] < 0.10)
    ]
    print(
        "  Strategies that clear the bar: "
        + (", ".join(good.index) if len(good) else "none")
    )


def main() -> None:
    pd.set_option("display.width", 200)
    teams, picks, matchups = load()
    finished = teams["season_over"]
    print(
        f"{len(teams)} team-seasons ({teams['season'].min()}-{teams['season'].max()}),"
        f" {finished.sum()} finished, {int(teams['champion'].sum())} champions."
    )
    points_and_wins(teams, matchups)
    playoffs(teams, matchups)
    tests = draft_factors(teams, picks)
    strategy_table = strategies(teams)
    stars_and_busts(teams, picks)
    owners(teams)
    champions(teams, picks)
    takeaways(tests, strategy_table)


if __name__ == "__main__":
    main()
