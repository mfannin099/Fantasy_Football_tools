"""Exploration: player points + draft history, for a future draft-value model.

The eventual goal is a model that predicts who's worth drafting next year.
This checks whether the two inputs that needs - season points per player,
and draft history (round/pick/team/bid) - are actually available from the
API, and shapes them into DataFrames to see what we'd be working with.

Uses pandas since it's already a project dependency; swap for polars if
pulling several past seasons at once needs the extra speed.
"""

import os

import pandas as pd
from dotenv import load_dotenv
from espn_api.football import League


def connect() -> League:
    load_dotenv()
    return League(
        league_id=int(os.environ["ESPN_LEAGUE_ID"]),
        year=int(os.environ["ESPN_SEASON_YEAR"]),
        espn_s2=os.environ["ESPN_S2"],
        swid=os.environ["ESPN_SWID"],
    )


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


def main():
    league = connect()
    print(f"Connected: {league.settings.name} ({league.year})")
    print(f"Prior seasons on record for this league: {league.previousSeasons}")

    players_df = rostered_players_df(league)
    print(f"\n=== Rostered players: {len(players_df)} ===")
    print(
        players_df.sort_values("total_points", ascending=False)
        .head(10)
        .to_string(index=False)
    )

    draft_df = draft_value_df(league)
    print(f"\n=== Draft history: {len(draft_df)} picks ===")
    if draft_df.empty:
        print("  No draft recorded for this league/year.")
        return

    print(draft_df.head(10).to_string(index=False))

    print("\n=== Best value picks (drafted after round 5, ranked by points) ===")
    value = draft_df[draft_df["round"] > 5].sort_values("total_points", ascending=False)
    print(value.head(10).to_string(index=False))

    print("\n=== Biggest busts (drafted in first 3 rounds, ranked by points) ===")
    busts = draft_df[draft_df["round"] <= 3].sort_values("total_points")
    print(busts.head(10).to_string(index=False))


if __name__ == "__main__":
    main()
