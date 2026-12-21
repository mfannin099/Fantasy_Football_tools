"""Step 1 of 4: download everything the draft analysis needs.

  data/1_league_drafts.csv          every pick in every draft our league has had
  data/1_league_player_points.csv   season points for every NFL player, drafted
                                    or not
  data/1_adp_and_projections.csv    ADP, projected and actual points since 2018

docs/data-dictionary.md explains every column. Run it right before each draft
too: ESPN overwrites its preseason projections once games start. Good ones
saved here earlier are kept.

    uv run scripts/1_get_data.py    # under a minute
"""

from datetime import date

import pandas as pd

from fftools.adp_projections import FIRST_SEASON, season_adp_projections
from fftools.league_data import connect, player_points_df, season_draft_df
from fftools.paths import ADP_CSV, DATA_DIR, LEAGUE_DRAFTS_CSV, PLAYER_POINTS_CSV


def get_league() -> None:
    current = connect()
    drafts, players = [], []
    for year in sorted([*current.previousSeasons, current.year]):
        league = current if year == current.year else connect(year)
        print(f"  {year}: {len(league.draft)} picks")
        if league.draft:
            players.append(player_points_df(league))
            drafts.append(season_draft_df(league, players[-1]))
    pd.concat(drafts).to_csv(LEAGUE_DRAFTS_CSV, index=False)
    pd.concat(players).to_csv(PLAYER_POINTS_CSV, index=False)


def get_adp_projections() -> None:
    saved = pd.read_csv(ADP_CSV) if ADP_CSV.exists() else None
    seasons = []
    for year in range(FIRST_SEASON, date.today().year + 1):
        season = season_adp_projections(year, saved)
        if season.empty:
            print(f"  {year}: not published yet")
            continue
        projected = "yes" if season["projected_points"].notna().any() else "NO"
        print(
            f"  {year}: {season['adp'].count()} players with ADP, "
            f"preseason projections: {projected}"
        )
        seasons.append(season)
    pd.concat(seasons).to_csv(ADP_CSV, index=False)


def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    print("Our league's drafts:")
    get_league()
    print("ADP and projections:")
    get_adp_projections()
    print("Saved to data/. Next: uv run scripts/2_get_standings.py")


if __name__ == "__main__":
    main()
