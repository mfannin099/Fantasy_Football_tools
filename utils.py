"""Shared helpers for connecting to the ESPN league and shaping its data.

Anything reused across more than one script or notebook belongs here -
the connection, and the DataFrame builders for the data shapes we've
confirmed the API can give us.
"""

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


# Might be deleted if we don't need it, but it's a useful example of how to build a DataFrame
def rostered_players_df(league: League) -> pd.DataFrame:
    """Every currently-rostered player's season points, for the current year."""
    return pd.DataFrame(
        [
            {
                "player": player.name,
                "playerId": player.playerId,
                "position": player.position,
                "pro_team": player.proTeam,
                "fantasy_team": team.team_name,
                "injury_status": player.injuryStatus,
                "total_points": player.total_points,
                "projected_total_points": player.projected_total_points,
                "percent_owned": player.percent_owned,
                "percent_started": player.percent_started,
            }
            for team in league.teams
            for player in team.roster
        ]
    )

# Might be deleted
def draft_value_df(league: League) -> pd.DataFrame:
    """Draft picks enriched with each player's end-of-season totals.

    league.draft is populated automatically on connect. player_info() takes
    a list of playerIds and fetches season stats in one call, even for
    players later dropped and no longer on any roster - that's what makes
    pick-vs-performance possible at all.
    """
    if not league.draft:
        return pd.DataFrame()

    player_ids = [pick.playerId for pick in league.draft if pick.playerId]
    players = league.player_info(playerId=player_ids)
    if not isinstance(players, list):
        players = [players] if players else []
    stats_by_id = {p.playerId: p for p in players if p}

    rows = []
    for pick in league.draft:
        player = stats_by_id.get(pick.playerId)
        rows.append(
            {
                "round": pick.round_num,
                "pick_in_round": pick.round_pick,
                "drafted_by": pick.team.team_name if pick.team else None,
                "player": pick.playerName,
                "bid_amount": pick.bid_amount,
                "keeper": pick.keeper_status,
                "position": player.position if player else None,
                "total_points": player.total_points if player else None,
            }
        )

    df = pd.DataFrame(rows)
    df["overall_pick"] = (
        (df["round"] - 1) * league.settings.team_count + df["pick_in_round"]
    )
    return df.sort_values("overall_pick")
