"""Exploratory: pull league data into pandas DataFrames.

One DataFrame per shape of data the API gives us - team standings and
individual rostered players - just to see what's there to work with.
"""

import pandas as pd

from espn_session import connect


def teams_dataframe(league) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "team": team.team_name,
                "wins": team.wins,
                "losses": team.losses,
                "ties": team.ties,
                "points_for": team.points_for,
                "points_against": team.points_against,
                "standing": team.standing,
            }
            for team in league.teams
        ]
    )


def players_dataframe(league) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "team": team.team_name,
                "player": player.name,
                "position": player.position,
                "pro_team": player.proTeam,
                "injury_status": player.injuryStatus,
                "total_points": player.total_points,
                "projected_total_points": player.projected_total_points,
                "percent_owned": player.percent_owned,
            }
            for team in league.teams
            for player in team.roster
        ]
    )


def main():
    league = connect()

    teams_df = teams_dataframe(league)
    players_df = players_dataframe(league)

    print("=== Team standings ===")
    print(teams_df.sort_values("points_for", ascending=False).to_string(index=False))

    print("\n=== Top 10 scorers (rostered players) ===")
    top_scorers = players_df.sort_values("total_points", ascending=False).head(10)
    print(top_scorers.to_string(index=False))


if __name__ == "__main__":
    main()
