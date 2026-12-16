"""Connecting to the ESPN league and shaping its data into DataFrames."""

import os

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


def fetch_players(league: League, ids: list[int]) -> dict:
    """Players' details for the league's season, by id.

    Works for anyone with an ESPN card that year, rostered or not.
    """
    found = {}
    for start in range(0, len(ids), 500):
        players = league.player_info(playerId=ids[start : start + 500])
        if not isinstance(players, list):  # ESPN gives a lone player on his own
            players = [players] if players else []
        found.update({player.playerId: player for player in players if player})
    return found


def owner_name(team) -> str | None:
    """'First Last' of the team's primary owner, or None if unknown."""
    if not team or not team.owners:
        return None
    owner = team.owners[0]
    name = f"{owner.get('firstName', '')} {owner.get('lastName', '')}"
    return " ".join(name.split()) or owner.get("displayName")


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


def season_draft_df(league: League) -> pd.DataFrame:
    """One row per pick for the season `league` was connected to."""
    team_count = league.settings.team_count
    drafted = [pick.playerId for pick in league.draft if pick.playerId]
    players = fetch_players(league, drafted)
    rows = []
    for pick in league.draft:
        player = players.get(pick.playerId)
        rows.append(
            {
                "season": league.year,
                "overall_pick": (pick.round_num - 1) * team_count + pick.round_pick,
                "round": pick.round_num,
                "round_pick": pick.round_pick,
                "player": pick.playerName,
                "position": player.position if player else None,
                "season_points": (
                    fantasy_season_points(player, league) if player else None
                ),
                "player_id": pick.playerId,
                "team_name": pick.team.team_name if pick.team else None,
                "owner": owner_name(pick.team),
                "keeper": pick.keeper_status,
                "bid_amount": pick.bid_amount,
            }
        )
    return pd.DataFrame(rows)


def season_over(league: League) -> bool:
    """False while there are still weeks to play."""
    return league.scoringPeriodId > league.finalScoringPeriod


def all_players_df(league: League) -> pd.DataFrame:
    """Season points for every NFL player ESPN has a card for that year.

    Unlike season_draft_df this includes undrafted players, which is what
    lets us spot the breakouts nobody in the league picked.
    """
    # player_map is two-way (id -> name and name -> id); keep just the ids.
    ids = [key for key in league.player_map if isinstance(key, int)]
    return pd.DataFrame(
        [
            {
                "season": league.year,
                "season_over": season_over(league),
                "player_id": player.playerId,
                "player": player.name,
                "position": player.position,
                "season_points": fantasy_season_points(player, league),
            }
            for player in fetch_players(league, ids).values()
        ]
    )
