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


def all_players_df(league: League) -> pd.DataFrame:
    """Season points for every NFL player ESPN has a card for that year.

    Unlike draft_value_df this includes undrafted players, which is what
    lets us spot the breakouts nobody in the league picked.
    """
    # player_map is two-way (id -> name and name -> id); keep just the ids.
    ids = [key for key in league.player_map if isinstance(key, int)]
    rows = {}
    for start in range(0, len(ids), 500):
        players = league.player_info(playerId=ids[start : start + 500])
        if not isinstance(players, list):
            players = [players] if players else []
        for player in players:
            rows[player.playerId] = {
                "season": league.year,
                "player_id": player.playerId,
                "player": player.name,
                "position": player.position,
                "season_points": fantasy_season_points(player, league),
            }
    return pd.DataFrame(rows.values())


# Starters per team. The league has used this lineup every season since 2022.
TEAMS = 12
STARTERS = {"QB": 1, "RB": 2, "WR": 2, "TE": 1, "D/ST": 1, "K": 1}
FLEX_POSITIONS = ["RB", "WR", "TE"]


def replacement_points(players: pd.DataFrame) -> dict[str, float]:
    """Points of the best player at each position who isn't a league starter.

    `players` is one season of all_players_df. Fill all 12 teams' starting
    spots (then the 12 flex spots) with the top scorers; the next player up at
    each position is "replacement level" - roughly what's free on waivers.
    Points above that are what a draft pick really buys you, and they make
    positions comparable: a 300-point QB is ordinary, a 300-point RB is not.
    """
    ranked = players.sort_values("season_points", ascending=False)
    used = {pos: TEAMS * count for pos, count in STARTERS.items()}
    left_for_flex = pd.concat(
        ranked[ranked["position"] == pos].iloc[used[pos] :] for pos in FLEX_POSITIONS
    )
    flex = left_for_flex.nlargest(TEAMS, "season_points")["position"].value_counts()
    for pos, count in flex.items():
        used[pos] += count
    return {
        pos: ranked.loc[ranked["position"] == pos, "season_points"].iloc[n]
        for pos, n in used.items()
    }
