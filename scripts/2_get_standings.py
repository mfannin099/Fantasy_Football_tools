"""Step 2 of 8: download every season's league standings and weekly scores.

  data/2_league_standings.csv  one row per team per season: record, points
                               and where it finished. Join it to the drafts
                               on season and owner.
  data/2_league_matchups.csv   one row per team per week: its score, its
                               opponent's and the result, playoffs included

Steps 4 and 5 join them to the drafts. docs/data-dictionary.md explains every
column. Rerun it once the playoffs end.

    uv run scripts/2_get_standings.py    # under a minute
"""

import pandas as pd

from fftools.league_data import connect, matchups_df, standings_df
from fftools.paths import DATA_DIR, MATCHUPS_CSV, STANDINGS_CSV
from fftools.progress import step


@step(2, "Downloading standings and weekly scores")
def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    current = connect()
    seasons, weeks = [], []
    for year in sorted([*current.previousSeasons, current.year]):
        league = current if year == current.year else connect(year)
        matchups = matchups_df(league)
        if matchups.empty:
            print(f"  {year}: no games played yet")
            continue
        season = standings_df(league)
        status = "final" if season["season_over"].all() else "in progress"
        print(
            f"  {year}: {len(season)} teams, {matchups['week'].max()} weeks, {status}"
        )
        seasons.append(season)
        weeks.append(matchups)
    pd.concat(seasons).to_csv(STANDINGS_CSV, index=False)
    pd.concat(weeks).to_csv(MATCHUPS_CSV, index=False)
    print("Saved to data/. Next: uv run scripts/3_analyze_drafts.py")


if __name__ == "__main__":
    main()
