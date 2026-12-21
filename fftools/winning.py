"""What goes with winning in our league: points, schedule luck and the draft.

Everything is one row per team-season (`team_seasons`). Seasons score
differently, so points are turned into z-scores within each season: 0 is that
year's average team and +1 is one standard deviation better.

All-play: every week, count how many of the other 11 teams you outscored. A
team that beats 8 of 11 earns 8/11 of a win. Summed over the season that is the
record you "deserved" if you'd played everyone every week; actual wins minus
all-play wins is schedule luck.
"""

import numpy as np
import pandas as pd

from fftools.busts import league_picks
from fftools.lineup import STARTERS, above_replacement
from fftools.stats import rng
from fftools.tendencies import STRATEGIES

TEAM = ["season", "owner"]
PLAYOFF_TEAMS = 6
SIMULATIONS = 10_000
STAR_COUNT = 12  # a season's 12 most valuable players are its "stars"

# Draft-day factors: things an owner chooses on draft night.
DRAFT_DAY = {
    "slot": "Draft slot (1 = first pick)",
    "adp_score": "ADP score (value vs ADP, 1-10)",
    "picks_before_adp": "Reach: picks taken ahead of ADP",
    "first_qb_round": "Round of first QB",
    "first_rb_round": "Round of first RB",
    "first_wr_round": "Round of first WR",
    "first_te_round": "Round of first TE",
    "first_k_dst_round": "Round of first K or D/ST",
    "early_rbs": "RBs in rounds 1-5",
    "early_wrs": "WRs in rounds 1-5",
}
# Hindsight factors: how the picks turned out.
HINDSIGHT = {
    "result_score": "Results score (1-10)",
    "lineup_z": "Drafted roster's best lineup (z)",
    "gain_rounds_1_3": "Value gained in rounds 1-3",
    "gain_rounds_4_7": "Value gained in rounds 4-7",
    "gain_rounds_8_on": "Value gained in rounds 8+",
    "early_busts": "Busts in rounds 1-3",
    "hits": "Picks who beat replacement",
    "stars": f"Top-{STAR_COUNT} players drafted",
}
OUTCOMES = {
    "points_z": "Points",
    "win_pct": "Wins",
    "made_playoffs": "Playoffs",
    "finish": "Finish",
}


def z_within_season(values: pd.Series, seasons: pd.Series) -> pd.Series:
    by = values.groupby(seasons)
    return (values - by.transform("mean")) / by.transform("std")


def all_play(matchups: pd.DataFrame) -> pd.DataFrame:
    """Per team-season: games, all-play wins and points against per game."""
    weeks = matchups[matchups["game"] == "regular"].copy()
    by_week = weeks.groupby(["season", "week"])["points"]
    beaten = by_week.rank(method="min") - 1
    tied = by_week.rank(method="max") - by_week.rank(method="min")
    weeks["all_play"] = (beaten + tied / 2) / (by_week.transform("size") - 1)
    return weeks.groupby(TEAM).agg(
        games=("week", "size"),
        all_play_wins=("all_play", "sum"),
        points_per_game=("points", "mean"),
        against_per_game=("opponent_points", "mean"),
    )


def pick_values(drafts: pd.DataFrame, player_points: pd.DataFrame) -> pd.DataFrame:
    """Each pick with its points above replacement, and whether he was a star
    and whether he was a bust (fftools.busts: 12+ places below his cost)."""
    everyone = player_points[player_points["position"].isin(STARTERS)].copy()
    everyone["value"] = above_replacement(everyone, everyone)
    top = everyone.sort_values("value", ascending=False).groupby("season")
    star_ids = set(zip(*top.head(STAR_COUNT)[["season", "player_id"]].values.T))
    picks = drafts.copy()
    picks["value"] = above_replacement(picks, everyone)
    picks["star"] = [
        key in star_ids for key in zip(picks["season"], picks["player_id"])
    ]
    busts = league_picks(drafts, player_points)[["season", "overall_pick", "bust"]]
    return picks.merge(busts, on=["season", "overall_pick"], how="left")


def draft_features(picks: pd.DataFrame) -> pd.DataFrame:
    """Per team-season counts and gains from its picks (with `result_gain`)."""
    early = picks["round"] <= 5
    bands = pd.cut(picks["round"], [0, 3, 7, 99], labels=["1_3", "4_7", "8_on"])
    gains = picks.pivot_table(
        index=TEAM,
        columns=bands,
        values="result_gain",
        aggfunc="sum",
        observed=False,
    ).add_prefix("gain_rounds_")
    counts = (
        picks.assign(
            early_rbs=early & (picks["position"] == "RB"),
            early_wrs=early & (picks["position"] == "WR"),
            early_busts=(picks["round"] <= 3) & picks["bust"],
            severe_busts=(picks["round"] <= 3) & (picks["value"] <= 0),
            hits=picks["value"] > 0,
            stars=picks["star"],
        )
        .groupby(TEAM)[
            ["early_rbs", "early_wrs", "early_busts", "severe_busts", "hits", "stars"]
        ]
        .sum()
    )
    return counts.join(gains)


def team_seasons(
    standings: pd.DataFrame,
    matchups: pd.DataFrame,
    drafts: pd.DataFrame,
    picks: pd.DataFrame,
) -> pd.DataFrame:
    """One row per team-season: outcomes, then draft-day and hindsight factors.

    `drafts` is step 4's team_drafts; `picks` is every pick with its value,
    star flag and result_gain.
    """
    keep = [c for c in drafts.columns if c not in standings.columns or c in TEAM]
    teams = (
        standings.merge(drafts[keep], on=TEAM, how="left")
        .join(all_play(matchups), on=TEAM)
        .join(draft_features(picks), on=TEAM)
    )
    teams["win_pct"] = (teams["wins"] + teams["ties"] / 2) / teams["games"]
    teams["all_play_pct"] = teams["all_play_wins"] / teams["games"]
    teams["luck_wins"] = teams["wins"] + teams["ties"] / 2 - teams["all_play_wins"]
    teams["points_z"] = z_within_season(teams["points_per_game"], teams["season"])
    teams["against_z"] = z_within_season(teams["against_per_game"], teams["season"])
    teams["lineup_z"] = z_within_season(teams["lineup_points"], teams["season"])
    teams["first_k_dst_round"] = teams[["first_k_round", "first_dst_round"]].min(axis=1)
    teams["finish"] = 13 - teams["final_place"]  # 12 = champion, 1 = last
    teams["champion"] = teams["final_place"] == 1
    teams["made_playoffs"] = teams["made_playoffs"].astype(bool)
    for name in STRATEGIES:
        teams[name] = teams["strategies"].fillna("").str.contains(name, regex=False)
    return teams.sort_values(["season", "regular_season_place"]).reset_index(drop=True)


def win_rate_by_weekly_rank(matchups: pd.DataFrame) -> pd.Series:
    """How often a team won, by where its score ranked that week (1 = top)."""
    weeks = matchups[matchups["game"] == "regular"].copy()
    weeks["rank"] = weeks.groupby(["season", "week"])["points"].rank(
        ascending=False, method="min"
    )
    won = weeks["result"].map({"W": 1.0, "T": 0.5, "L": 0.0})
    return won.groupby(weeks["rank"].astype(int)).mean()


def simulate_schedules(matchups: pd.DataFrame) -> pd.DataFrame:
    """Replay each regular season 10,000 times with random weekly opponents,
    keeping every team's real weekly scores. Returns, per team-season, its
    average wins and how often it made the top 6 (wins, then points, as ESPN
    breaks ties). Divisions are left out, so this is a close approximation.
    """
    generator = rng()
    rows = []
    regular = matchups[matchups["game"] == "regular"]
    for season, weeks in regular.groupby("season"):
        scores = weeks.pivot(index="owner", columns="week", values="points")
        owners = scores.index
        points = scores.to_numpy()  # teams x weeks
        n_teams, n_weeks = points.shape
        order = generator.random((SIMULATIONS, n_weeks, n_teams)).argsort(axis=2)
        opponent = np.empty_like(order)
        rows_idx = np.arange(SIMULATIONS)[:, None, None]
        week_idx = np.arange(n_weeks)[None, :, None]
        opponent[rows_idx, week_idx, order[..., 0::2]] = order[..., 1::2]
        opponent[rows_idx, week_idx, order[..., 1::2]] = order[..., 0::2]
        mine = points.T[None, :, :]  # 1 x weeks x teams
        theirs = np.take_along_axis(np.broadcast_to(mine, opponent.shape), opponent, 2)
        wins = ((mine > theirs) + 0.5 * (mine == theirs)).sum(axis=1)  # sims x teams
        total = points.sum(axis=1)
        key = wins * 1e5 + total  # wins first, then points
        made = key.argsort(axis=1).argsort(axis=1) >= n_teams - PLAYOFF_TEAMS
        rows.append(
            pd.DataFrame(
                {
                    "season": season,
                    "owner": owners,
                    "sim_wins": wins.mean(axis=0),
                    "playoff_odds": made.mean(axis=0),
                }
            )
        )
    return pd.concat(rows)


def playoff_games(matchups: pd.DataFrame, teams: pd.DataFrame) -> pd.DataFrame:
    """Winners'-bracket games of finished seasons, one row per game, with
    whether the better seed and the better regular-season scorer won."""
    games = matchups[
        (matchups["game"] == "playoffs") & matchups["result"].isin(["W", "L"])
    ]
    info = teams.set_index(TEAM)[["regular_season_place", "points_per_game"]]
    games = games.join(info, on=TEAM).join(
        info.rename(columns=lambda c: f"opponent_{c}"),
        on=["season", "opponent"],
    )
    games = games[games["owner"] < games["opponent"]]  # each game once
    won = games["result"] == "W"
    better_seed = games["regular_season_place"] < games["opponent_regular_season_place"]
    more_points = games["points_per_game"] > games["opponent_points_per_game"]
    return pd.DataFrame(
        {
            "season": games["season"],
            "week": games["week"],
            "better_seed_won": won == better_seed,
            "better_scorer_won": won == more_points,
        }
    )


def hot_in_playoffs(matchups: pd.DataFrame, teams: pd.DataFrame) -> pd.DataFrame:
    """Each team's weekly score as a z-score among that week's 12 teams, averaged
    over the regular season and over its winners'-bracket games."""
    weeks = matchups.dropna(subset=["points"]).copy()
    weeks["week_z"] = z_within_season(
        weeks["points"], weeks["season"].astype(str) + "-" + weeks["week"].astype(str)
    )
    regular = weeks[weeks["game"] == "regular"].groupby(TEAM)["week_z"].mean()
    playoffs = weeks[weeks["game"] == "playoffs"].groupby(TEAM)["week_z"].mean()
    return pd.DataFrame({"regular_z": regular, "playoff_z": playoffs}).reindex(
        teams.set_index(TEAM).index
    )


def loso_r2(teams: pd.DataFrame, features: list[str], outcome: str) -> float:
    """Out-of-sample R^2 from leave-one-season-out ridge regression.

    Fit on four seasons, predict the fifth, repeat. Above 0 means the factors
    predict a season they never saw better than guessing average for everyone.
    """
    data = teams.dropna(subset=[outcome])
    x = data[features].astype(float)
    y = data[outcome].to_numpy(float)
    errors, baseline = [], []
    for season in data["season"].unique():
        test = (data["season"] == season).to_numpy()
        train_x = x[~test].fillna(x[~test].mean())
        mean, std = train_x.mean(), train_x.std().replace(0, 1)
        a = ((train_x - mean) / std).to_numpy()
        b = ((x[test].fillna(x[~test].mean()) - mean) / std).to_numpy()
        a1 = np.column_stack([np.ones(len(a)), a])
        penalty = np.eye(a1.shape[1]) * 10.0  # ridge: shrinks noisy factors
        penalty[0, 0] = 0
        beta = np.linalg.solve(a1.T @ a1 + penalty, a1.T @ y[~test])
        guess = np.column_stack([np.ones(len(b)), b]) @ beta
        errors.append(((y[test] - guess) ** 2).sum())
        baseline.append(((y[test] - y[~test].mean()) ** 2).sum())
    return 1 - sum(errors) / sum(baseline)
