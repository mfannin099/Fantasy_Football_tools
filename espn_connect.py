"""Connect to an ESPN fantasy football league using cookies from the environment.

Requires ESPN_S2, ESPN_SWID, ESPN_LEAGUE_ID, and ESPN_SEASON_YEAR to be set
in a local .env file (see .env.example). Those cookies authenticate the
request as you, so they must never be hardcoded or committed.
"""

import os

from dotenv import load_dotenv
from espn_api.football import League

load_dotenv()

ESPN_S2 = os.environ["ESPN_S2"]
ESPN_SWID = os.environ["ESPN_SWID"]
LEAGUE_ID = int(os.environ["ESPN_LEAGUE_ID"])
SEASON_YEAR = int(os.environ["ESPN_SEASON_YEAR"])


def main():
    league = League(
        league_id=LEAGUE_ID,
        year=SEASON_YEAR,
        espn_s2=ESPN_S2,
        swid=ESPN_SWID,
    )

    print(f"Connected to league: {league.settings.name}")
    for team in league.teams:
        print(f"  {team.team_name} ({team.wins}-{team.losses})")


if __name__ == "__main__":
    main()
