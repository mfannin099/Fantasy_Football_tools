"""Connecting to the ESPN league and shaping its data into DataFrames."""

import os
from functools import cache

import pandas as pd
from dotenv import load_dotenv
from espn_api.football import League


def connect(year: int | None = None) -> League:
    """Connect to the league for `year`, defaulting to ESPN_SEASON_YEAR.

    Each ESPN season is a separate League object, so past seasons
    (draft, rosters, standings) need their own connection.
    """
    load_dotenv()
    return League(
        league_id=int(os.environ["ESPN_LEAGUE_ID"]),
        year=year or int(os.environ["ESPN_SEASON_YEAR"]),
        espn_s2=os.environ["ESPN_S2"],
        swid=os.environ["ESPN_SWID"],
    )


@cache
def owner_aliases() -> dict[str, str]:
    """Owners who share one team, from OWNER_ALIASES in .env.

    The format is "Name To Replace=Name To Keep", with more pairs separated by
    ";". Names are kept out of the code because the repo is public.
    """
    aliases = {}
    for pair in os.environ.get("OWNER_ALIASES", "").split(";"):
        if "=" in pair:
            replace, keep = (" ".join(name.split()) for name in pair.split("=", 1))
            aliases[replace.lower()] = keep
    return aliases


def owner_name(team) -> str | None:
    """'First Last' of the team's primary owner, or None if unknown.

    Owners listed in OWNER_ALIASES come back as the owner they share a team
    with, so a team keeps one owner across seasons.
    """
    if not team or not team.owners:
        return None
    owner = team.owners[0]
    name = f"{owner.get('firstName', '')} {owner.get('lastName', '')}"
    name = " ".join(name.split()) or owner.get("displayName")
    return owner_aliases().get(name.lower(), name)


def fantasy_season_points(player, league: League) -> float:
    """A player's points in the weeks our league actually played.

    ESPN's total_points covers the whole NFL season, but since 2023 the league
    has ended in week 17, so week 18 shouldn't count. We subtract the late
    weeks rather than add up the earlier ones because ESPN sometimes leaves a
    week out for players traded mid-season; the total is still right.
    """
    late = sum(
        stats.get("points", 0)
        for week, stats in player.stats.items()
        if week > league.finalScoringPeriod
    )
    return round(player.total_points - late, 2)


def player_points_df(league: League) -> pd.DataFrame:
    """Season points for every NFL player ESPN has a card for that year,
    including players nobody in the league drafted."""
    # player_map is two-way (id -> name and name -> id); keep just the ids.
    ids = [key for key in league.player_map if isinstance(key, int)]
    rows = {}
    for start in range(0, len(ids), 500):
        players = league.player_info(playerId=ids[start : start + 500])
        if not isinstance(players, list):  # ESPN gives a lone player on his own
            players = [players] if players else []
        for player in players:
            rows[player.playerId] = {
                "season": league.year,
                "player_id": player.playerId,
                "player": player.name,
                "position": player.position,
                "actual_points": fantasy_season_points(player, league),
            }
    return pd.DataFrame(rows.values())


def season_draft_df(league: League, players: pd.DataFrame) -> pd.DataFrame:
    """One row per pick in the league's draft that season. `players` is that
    season's player_points_df, for their positions and points."""
    team_count = league.settings.team_count
    picks = pd.DataFrame(
        [
            {
                "season": league.year,
                "round": pick.round_num,
                "overall_pick": (pick.round_num - 1) * team_count + pick.round_pick,
                "owner": owner_name(pick.team),
                "team_name": pick.team.team_name,
                "player_id": pick.playerId,
                "player": pick.playerName,
            }
            for pick in league.draft
        ]
    )
    details = players[["player_id", "position", "actual_points"]]
    return picks.merge(details, on="player_id", how="left")


def standings_df(league: League) -> pd.DataFrame:
    """One row per team: its regular-season record and where it finished.

    Join it to the drafts on season and owner, as team names change.
    final_place stays blank until ESPN has a final result for every team.
    """
    teams = league.teams
    over = all(team.final_standing for team in teams)
    return pd.DataFrame(
        [
            {
                "season": league.year,
                "season_over": over,
                "owner": owner_name(team),
                "team_name": team.team_name,
                "wins": team.wins,
                "losses": team.losses,
                "ties": team.ties,
                "points_for": round(team.points_for, 2),
                "points_against": team.points_against,
                "regular_season_place": team.standing,
                "made_playoffs": team.standing <= league.settings.playoff_team_count,
                "final_place": team.final_standing if over else None,
            }
            for team in teams
        ]
    ).sort_values("regular_season_place")
