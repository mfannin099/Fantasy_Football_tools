"""Shared helper for connecting to the ESPN league from env vars.

Every script in this folder calls connect() instead of repeating the
credential-loading logic. The cookies come from the environment, never
hardcoded, so they stay out of anything committed.
"""

import os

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
