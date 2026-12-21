"""Step 2 of 4: download every season's league standings.

  data/2_league_standings.csv  one row per team per season: record, points
                               and where it finished. Join it to the drafts
                               on season and owner.

Step 4 joins it to the drafts. docs/data-dictionary.md explains every column.
Rerun it once the playoffs end.

    uv run scripts/2_get_standings.py    # a few seconds
"""

import pandas as pd

from fftools.league_data import connect, standings_df
from fftools.paths import DATA_DIR, STANDINGS_CSV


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
    print("Saved to data/. Next: uv run scripts/3_analyze_drafts.py")


if __name__ == "__main__":
    main()
