"""Download every season's league standings, kept apart from the draft data.

  data/standings.csv  one row per team per season: record, points, where it
                      finished. Join it to the drafts on season and owner.

    uv run scripts/get_standings.py
"""

import pandas as pd

from fftools.espn import connect, standings_df
from fftools.storage import DATA_DIR, STANDINGS_CSV


def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    current = connect()
    seasons = []
    for year in sorted([*current.previousSeasons, current.year]):
        league = current if year == current.year else connect(year)
        season = standings_df(league)
        status = "final" if season["season_over"].all() else "in progress"
        print(f"  {year}: {len(season)} teams, {status}")
        seasons.append(season)
    pd.concat(seasons).to_csv(STANDINGS_CSV, index=False)
    print(f"Saved {STANDINGS_CSV.relative_to(DATA_DIR.parent)}")


if __name__ == "__main__":
    main()
