"""Step 1 of 8: download everything the draft analysis needs.

  data/1_league_drafts.csv          every pick in every draft our league has had
  data/1_league_player_points.csv   season points for every NFL player, drafted
                                    or not
  data/1_adp_and_projections.csv    ADP, projected and actual points since 2018
  data/1_weekly_points.csv          every player's points each week since 2022,
                                    and ESPN's projection before each game
  data/1_board_snapshots.csv        a dated copy of the coming season's ADP and
                                    projections, added each run before it starts

docs/data-dictionary.md explains every column. From December it also gets next
season: Sleeper's early ADP until Fantasy Football Calculator has some. Run it a
few times in August and on draft morning: ESPN overwrites its preseason projections once games
start, and the dated copies keep the board as it stood on draft day.

    uv run scripts/1_get_data.py    # under a minute
"""

from datetime import date

import pandas as pd

from fftools.adp_projections import (
    FIRST_SEASON,
    season_adp_projections,
    weekly_points,
)
from fftools.league_data import connect, player_points_df, season_draft_df
from fftools.paths import (
    ADP_CSV,
    BOARD_SNAPSHOTS_CSV,
    DATA_DIR,
    LEAGUE_DRAFTS_CSV,
    PLAYER_POINTS_CSV,
    WEEKLY_POINTS_CSV,
)
from fftools.progress import step

SNAPSHOT_COLUMNS = [
    *["season", "player_id", "player", "position", "adp", "adp_rank"],
    *["projected_points", "rotowire_points"],
]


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
    today = date.today()
    # Next season joins in December, once this one's drafts are long over.
    newest = today.year + (today.month == 12)
    for year in range(FIRST_SEASON, newest + 1):
        season = season_adp_projections(year, saved)
        if season.empty:
            print(f"  {year}: not published yet")
            continue
        projected = "with" if season["projected_points"].notna().any() else "no"
        print(
            f"  {year}: {season['adp'].count()} players with ADP "
            f"({season['adp_source'].iloc[0]}), "
            f"{projected} preseason projections"
        )
        seasons.append(season)
    pd.concat(seasons).to_csv(ADP_CSV, index=False)
    snapshot(seasons[-1])


def get_weekly_points() -> None:
    """Points by week for the seasons our league has drafted."""
    years = sorted(pd.read_csv(LEAGUE_DRAFTS_CSV)["season"].unique())
    weeks = pd.concat(weekly_points(int(year)) for year in years)
    weeks.to_csv(WEEKLY_POINTS_CSV, index=False)
    newest = weeks[weeks["season"] == years[-1]]
    print(f"  {years[0]}-{years[-1]}, up to week {newest['week'].max()}")


def snapshot(season: pd.DataFrame) -> None:
    """Add today's copy of a season's ADP and projections, if it hasn't started.

    Once games are played, ADP and projections no longer show what was known on
    draft day, so nothing is added. A second run on the same day replaces that
    day's copy.
    """
    year = int(season["season"].iloc[0])
    if season["actual_points"].fillna(0).ne(0).any():
        return
    today = date.today().isoformat()
    rows = season[SNAPSHOT_COLUMNS].assign(snapshot_date=today)
    if BOARD_SNAPSHOTS_CSV.exists():
        saved = pd.read_csv(BOARD_SNAPSHOTS_CSV)
        saved = saved[~((saved["snapshot_date"] == today) & (saved["season"] == year))]
        rows = pd.concat([saved, rows])
    rows.to_csv(BOARD_SNAPSHOTS_CSV, index=False)
    print(f"  Saved today's copy of the {year} board to {BOARD_SNAPSHOTS_CSV.name}")


@step(1, "Downloading drafts, player points, ADP and projections")
def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    print("Our league's drafts:")
    get_league()
    print("ADP and projections:")
    get_adp_projections()
    print("Points by week:")
    get_weekly_points()
    print("Saved to data/. Next: uv run scripts/2_get_standings.py")


if __name__ == "__main__":
    main()
