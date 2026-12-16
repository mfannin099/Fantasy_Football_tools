"""Step 1: download everything the analysis needs.

  data/draft_history.csv  every pick in every draft our league has had
  data/all_players.csv    season points for every NFL player, drafted or not
  data/market.csv         ADP, projected and actual points since 2018

Run it right before each draft too: ESPN overwrites its preseason projections
once games start. Good ones saved here earlier are kept.

    uv run scripts/get_data.py    # under a minute
"""

from datetime import date

import pandas as pd

from fftools.espn import all_players_df, connect, season_draft_df
from fftools.market import FIRST_SEASON, season_market
from fftools.storage import DATA_DIR, DRAFTS_CSV, MARKET_CSV, PLAYERS_CSV


def get_league() -> None:
    current = connect()
    drafts, players = [], []
    for year in sorted([*current.previousSeasons, current.year]):
        league = current if year == current.year else connect(year)
        print(f"  {year}: {len(league.draft)} picks")
        if league.draft:
            players.append(all_players_df(league))
            drafts.append(season_draft_df(league, players[-1]))
    pd.concat(drafts).to_csv(DRAFTS_CSV, index=False)
    pd.concat(players).to_csv(PLAYERS_CSV, index=False)


def get_market() -> None:
    saved = pd.read_csv(MARKET_CSV) if MARKET_CSV.exists() else None
    seasons = []
    for year in range(FIRST_SEASON, date.today().year + 1):
        season = season_market(year, saved)
        if season.empty:
            print(f"  {year}: not published yet")
            continue
        projected = "yes" if season["projected_points"].notna().any() else "NO"
        print(
            f"  {year}: {season['adp'].count()} players with ADP, "
            f"preseason projections: {projected}"
        )
        seasons.append(season)
    pd.concat(seasons).to_csv(MARKET_CSV, index=False)


def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    print("Our league's drafts:")
    get_league()
    print("ADP and projections:")
    get_market()


if __name__ == "__main__":
    main()
