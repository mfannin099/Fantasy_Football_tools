"""What a bust is, and the warning signs known before the draft.

A bust is an early pick who finished BUST_SPOTS or more places worse at his
position than the place he was drafted at: drafted as RB6, finished RB18 or
worse. It measures a player against what he cost, so a first-rounder who
finishes RB13 is a bust while a third-rounder who finishes RB30 may not be.

Early picks are rounds 1-3 of a 12-team draft: the top 36 by ADP.
"""

import numpy as np
import pandas as pd

BUST_SPOTS = 12
EARLY_PICKS = 36
POSITIONS = ["QB", "RB", "WR", "TE"]
PRIME_AGE = {"QB": 35, "RB": 28, "WR": 30, "TE": 30}  # at or past this = old
MIN_GAMES = 6  # games needed for a points-per-game rank
INJURY_GAMES = 4  # missed this many or more in a season = injury-hit

# Red flags: each is True/False per player-season, known before the draft.
RED_FLAGS = {
    "old": "Past his position's prime (RB 28+, WR/TE 30+, QB 35+)",
    "rookie": "Rookie",
    "missed_last": "Missed 4+ games last season",
    "missed_two": "Missed 8+ games over the last two seasons",
    "paid_breakout": "Costs 6+ spots more than last season's finish",
    "career_year": "Last season was 25%+ better than the one before",
    "new_team": "Changed teams",
    "workload": "RB with 300+ touches last season",
    "proj_lower": "Projected 6+ spots below his cost",
}
SHORT = {
    "old": "age",
    "rookie": "rookie",
    "missed_last": "missed 4+ games",
    "missed_two": "missed 8+ in 2 yrs",
    "paid_breakout": "costs above last finish",
    "career_year": "career year",
    "new_team": "new team",
    "workload": "300+ touches",
    "proj_lower": "projected below cost",
}
GREEN_FLAGS = {
    "proven": "Finished at or above his cost last season, 14+ games",
}


def is_bust(drafted_rank: pd.Series, finish_rank: pd.Series) -> pd.Series:
    """True where the finish is BUST_SPOTS or more places below the cost."""
    return (finish_rank - drafted_rank) >= BUST_SPOTS


def finish_ranks(points: pd.DataFrame) -> pd.Series:
    """Each player's place at his position that season by total points."""
    return points.groupby(["season", "position"])["actual_points"].rank(
        ascending=False, method="min"
    )


def age_on(birth_date: pd.Series, season: pd.Series) -> pd.Series:
    """Age in years on 1 September of the season."""
    born = pd.to_datetime(birth_date, errors="coerce")
    start = pd.to_datetime(season.astype(int).astype(str) + "-09-01")
    return (start - born).dt.days / 365.25


def _ppg_ranks(nfl: pd.DataFrame) -> pd.Series:
    """Points-per-game place at his position, among players with MIN_GAMES."""
    qualified = nfl["games"] >= MIN_GAMES
    ranks = (
        nfl[qualified]
        .groupby(["season", "position"])["ppg"]
        .rank(ascending=False, method="min")
    )
    return ranks.reindex(nfl.index)


def projections(adp: pd.DataFrame) -> pd.Series:
    """Each player's preseason projection: ESPN's, or RotoWire's for a season with
    none of ESPN's. One source for a whole season, so its players compare."""
    has_espn = adp.groupby("season")["projected_points"].transform("count") > 0
    return adp["projected_points"].where(has_espn, adp["rotowire_points"])


def projection_ranks(adp: pd.DataFrame) -> pd.Series:
    """Each player's place at his position that season by projection."""
    return (
        projections(adp)
        .groupby([adp["season"], adp["position"]])
        .rank(ascending=False, method="first")
    )


def signs(players: pd.DataFrame, nfl: pd.DataFrame) -> pd.DataFrame:
    """Add each red and green flag to `players`.

    `players` needs season, player_id (ESPN), position, and where known
    adp_pos_rank and proj_rank. `nfl` is fftools.nfl_history.player_seasons.
    Flags that need a missing input are left blank (NaN).
    """
    nfl = nfl.dropna(subset=["espn_id"]).copy()
    nfl["ppg_rank"] = _ppg_ranks(nfl)
    nfl = nfl.drop_duplicates(["season", "espn_id"]).set_index(["season", "espn_id"])
    born = (
        nfl.reset_index()
        .groupby("espn_id")
        .agg(birth_date=("birth_date", "first"), rookie_season=("rookie_season", "min"))
    )
    first_nfl_season = nfl.reset_index().groupby("espn_id")["season"].min()
    season_games = nfl.groupby(level="season")["season_games"].max()

    out = players.copy()
    ids = out["player_id"].astype(float)

    def past(lag: int, column: str) -> pd.Series:
        keys = list(zip(out["season"] - lag, ids))
        return nfl[column].reindex(keys).to_numpy()

    out["age"] = age_on(ids.map(born["birth_date"]), out["season"])
    rookie_year = ids.map(born["rookie_season"]).fillna(ids.map(first_nfl_season))
    # Before a season's games, its rookies have no NFL stats at all, so a
    # player with none in any season is taken to be a rookie.
    upcoming = out["season"].where(out["season"] > season_games.index.max())
    rookie_year = rookie_year.fillna(upcoming)
    out["is_rookie"] = (rookie_year >= out["season"]).to_numpy()

    for lag, name in [(1, "last"), (2, "two_ago")]:
        games = pd.Series(past(lag, "games"), index=out.index)
        was_in_league = rookie_year <= out["season"] - lag
        out[f"games_{name}"] = games.where(
            games.notna(), np.where(was_in_league, 0, np.nan)
        )
        out[f"missed_games_{name}"] = (out["season"] - lag).map(season_games) - out[
            f"games_{name}"
        ]
        out[f"ppg_{name}"] = past(lag, "ppg")
    out["ppg_rank_last"] = past(1, "ppg_rank")
    out["team_last"] = past(1, "team")
    out["team_now"] = past(0, "first_team")
    out["touches_last"] = past(1, "carries") + past(1, "receptions")

    flags = pd.DataFrame(index=out.index)
    flags["old"] = out["age"] >= out["position"].map(PRIME_AGE)
    flags["rookie"] = out["is_rookie"]
    flags["missed_last"] = out["missed_games_last"] >= INJURY_GAMES
    flags["missed_two"] = (
        out["missed_games_last"].fillna(0) + out["missed_games_two_ago"].fillna(0)
    ) >= 8
    gap = out["ppg_rank_last"] - out.get("adp_pos_rank", np.nan)
    flags["paid_breakout"] = gap >= 6
    flags["career_year"] = (
        (out["ppg_last"] >= 1.25 * out["ppg_two_ago"])
        & (out["games_two_ago"] >= MIN_GAMES)
        & (out["games_last"] >= MIN_GAMES)
    )
    flags["new_team"] = (
        out["team_now"].notna()
        & out["team_last"].notna()
        & (out["team_now"] != out["team_last"])
    )
    flags["workload"] = (out["position"] == "RB") & (out["touches_last"] >= 300)
    flags["proj_lower"] = (
        out.get("proj_rank", np.nan) - out.get("adp_pos_rank", np.nan)
    ) >= 6
    flags["proven"] = (out["ppg_rank_last"] <= out.get("adp_pos_rank", np.nan)) & (
        out["games_last"] >= 14
    )
    flags = flags.astype(float)
    # Blank where the inputs are unknown, rather than a false "no".
    no_cost = out.get("adp_pos_rank", pd.Series(np.nan, index=out.index)).isna()
    flags.loc[no_cost, ["paid_breakout", "proven"]] = np.nan
    no_proj = out.get("proj_rank", pd.Series(np.nan, index=out.index)).isna()
    flags.loc[no_proj, "proj_lower"] = np.nan
    flags.loc[out["team_now"].isna(), "new_team"] = np.nan
    flags.loc[
        out["is_rookie"], ["paid_breakout", "proven", "career_year", "workload"]
    ] = 0.0
    flags.loc[out["is_rookie"], ["missed_last", "missed_two"]] = 0.0
    out["red_flags"] = flags[list(RED_FLAGS)].fillna(0).sum(axis=1).astype(int)
    return pd.concat([out, flags], axis=1)


def early_picks(adp: pd.DataFrame, nfl: pd.DataFrame) -> pd.DataFrame:
    """Every season's top-36 ADP players with their bust result and flags."""
    adp = adp[adp["position"].isin(POSITIONS)].copy()
    by_pos = adp.groupby(["season", "position"])
    adp["adp_pos_rank"] = by_pos["adp"].rank(method="first")
    adp["proj_rank"] = projection_ranks(adp)
    adp["projection"] = projections(adp)
    adp["finish_rank"] = finish_ranks(adp)
    picks = adp[adp["adp_rank"] <= EARLY_PICKS].copy()
    picks["round"] = np.ceil(picks["adp_rank"] / 12).astype(int)
    picks["bust"] = is_bust(picks["adp_pos_rank"], picks["finish_rank"])
    picks = signs(picks, nfl)
    games_now = nfl.dropna(subset=["espn_id"]).drop_duplicates(["season", "espn_id"])
    games_now = games_now.set_index(["season", "espn_id"])
    keys = list(zip(picks["season"], picks["player_id"].astype(float)))
    picks["games"] = games_now["games"].reindex(keys).fillna(0).to_numpy()
    picks["season_games"] = picks["season"].map(
        games_now.groupby(level="season")["season_games"].max()
    )
    picks["cause"] = np.where(
        ~picks["bust"],
        "",
        np.where(
            picks["season_games"] - picks["games"] >= INJURY_GAMES, "injury", "play"
        ),
    )
    return picks.reset_index(drop=True)


def league_picks(drafts: pd.DataFrame, player_points: pd.DataFrame) -> pd.DataFrame:
    """Our league's picks with their bust result.

    The cost is the place a player went at his position in our draft (the
    third RB taken = RB3); the finish is his place among every player that
    season. Only QB, RB, WR and TE can bust.
    """
    picks = drafts.sort_values(["season", "overall_pick"]).copy()
    picks["drafted_rank"] = picks.groupby(["season", "position"]).cumcount() + 1
    everyone = player_points[player_points["position"].isin(POSITIONS)].copy()
    everyone["finish_rank"] = finish_ranks(everyone)
    picks = picks.merge(
        everyone[["season", "player_id", "finish_rank"]],
        on=["season", "player_id"],
        how="left",
    )
    worst = everyone.groupby(["season", "position"])["finish_rank"].max() + 1
    unranked = picks["finish_rank"].isna() & picks["position"].isin(POSITIONS)
    picks.loc[unranked, "finish_rank"] = [
        worst.get((s, p), np.nan)
        for s, p in picks.loc[unranked, ["season", "position"]].values
    ]
    picks["bust"] = picks["position"].isin(POSITIONS) & is_bust(
        picks["drafted_rank"], picks["finish_rank"]
    )
    return picks


def watch_list(adp: pd.DataFrame, nfl: pd.DataFrame, season: int) -> pd.DataFrame:
    """Players likely to go in rounds 1-3 of `season`, with their flags.

    With that season's ADP, it's the top 36. Before the ADP exists (the winter
    after a season), it's last season's top 36 by ADP plus last season's
    starters by points per game (QB12, RB24, WR24, TE12), with the flags that
    need a cost left blank.
    """
    adp = adp[adp["position"].isin(POSITIONS)]
    now = adp[adp["season"] == season]
    if len(now) and now["actual_points"].fillna(0).eq(0).all():
        return early_picks(adp[adp["season"] == season], nfl)
    last = season - 1
    by_adp = adp[(adp["season"] == last) & (adp["adp_rank"] <= EARLY_PICKS)]
    starters = {"QB": 12, "RB": 24, "WR": 24, "TE": 12}
    played = nfl[(nfl["season"] == last) & (nfl["games"] >= MIN_GAMES)].dropna(
        subset=["espn_id"]
    )
    played = played[played["position"].isin(POSITIONS)].copy()
    played["rank"] = played.groupby("position")["ppg"].rank(
        ascending=False, method="first"
    )
    top = played[played["rank"] <= played["position"].map(starters)]
    pool = pd.concat(
        [
            by_adp[["player_id", "player", "position"]],
            top.rename(columns={"espn_id": "player_id", "name": "player"})[
                ["player_id", "player", "position"]
            ],
        ]
    ).drop_duplicates("player_id")
    pool["season"] = season
    pool["last_adp_rank"] = pool["player_id"].map(
        by_adp.set_index("player_id")["adp_rank"]
    )
    return signs(pool.reset_index(drop=True), nfl)
