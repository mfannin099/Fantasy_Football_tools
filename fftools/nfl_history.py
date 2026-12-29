"""Each NFL player's season: age, games, usage and PPR points, from nflverse.

nflverse (https://github.com/nflverse) publishes free NFL play-by-play and
player data. This keeps one row per player per regular season, keyed on
ESPN's player id so it joins the ESPN files from step 1.
"""

import nflreadpy as nfl
import pandas as pd

FIRST_SEASON = 2016  # two seasons before ESPN's first ADP season (2018)


def _weekly(seasons: list[int]) -> pd.DataFrame:
    try:
        stats = nfl.load_player_stats(seasons, summary_level="week")
    except ConnectionError:
        # nflverse has no file for a season until its games start, e.g. the
        # summer that season's ADP comes out. Only the newest season may be
        # missing: if an older one fails too, that's a real error.
        print(f"  nflverse has no {seasons[-1]} stats yet; using up to {seasons[-2]}.")
        stats = nfl.load_player_stats(seasons[:-1], summary_level="week")
    stats = stats.to_pandas()
    return stats[stats["season_type"] == "REG"]


def _espn_ids() -> pd.DataFrame:
    """nflverse id → ESPN id and birth date, from two lookup tables."""
    players = nfl.load_players().to_pandas()
    lookup = nfl.load_ff_playerids().to_pandas()
    ids = pd.concat(
        [
            players[["gsis_id", "espn_id", "birth_date", "rookie_season"]],
            lookup[["gsis_id", "espn_id", "birthdate"]].rename(
                columns={"birthdate": "birth_date"}
            ),
        ]
    )
    ids["espn_id"] = pd.to_numeric(ids["espn_id"], errors="coerce")
    ids = ids.dropna(subset=["gsis_id", "espn_id"])
    return (
        ids.sort_values("rookie_season")
        .groupby("gsis_id")
        .agg(
            espn_id=("espn_id", "first"),
            birth_date=("birth_date", "first"),
            rookie_season=("rookie_season", "first"),
        )
        .reset_index()
    )


def bye_weeks(last_season: int) -> pd.DataFrame:
    """Each NFL team's bye week by season, from the schedule."""
    games = nfl.load_schedules(list(range(FIRST_SEASON, last_season + 1))).to_pandas()
    games = games[games["game_type"] == "REG"]
    rows = []
    for season, group in games.groupby("season"):
        weeks = set(range(1, group["week"].max() + 1))
        for team in sorted(set(group["home_team"])):
            played = group[(group["home_team"] == team) | (group["away_team"] == team)]
            # The first week off: a 2022 game was called off and never replayed.
            off = min(weeks - set(played["week"]))
            rows.append({"season": season, "nfl_team": team, "bye": off})
    return pd.DataFrame(rows)


def player_seasons(last_season: int) -> pd.DataFrame:
    """One row per player and regular season, FIRST_SEASON to last_season."""
    weekly = _weekly(list(range(FIRST_SEASON, last_season + 1)))
    weekly = weekly.sort_values(["season", "week"])
    team_games = (
        weekly.groupby(["season", "team"])["game_id"].nunique().groupby("season").max()
    )
    seasons = (
        weekly.groupby(["season", "player_id"])
        .agg(
            name=("player_display_name", "first"),
            position=("position", "first"),
            first_team=("team", "first"),
            team=("team", lambda t: t.mode().iloc[0]),
            games=("game_id", "nunique"),
            ppr_points=("fantasy_points_ppr", "sum"),
            carries=("carries", "sum"),
            receptions=("receptions", "sum"),
            targets=("targets", "sum"),
            target_share=("target_share", "mean"),
        )
        .reset_index()
        .rename(columns={"player_id": "gsis_id"})
    )
    seasons["season_games"] = seasons["season"].map(team_games)
    seasons["ppg"] = seasons["ppr_points"] / seasons["games"]
    return seasons.merge(_espn_ids(), on="gsis_id", how="left")
