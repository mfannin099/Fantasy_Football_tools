"""Step 8 of 8: what each team gained or lost after the draft.

Splits every team's week into its draft, trades, pickups and lineup calls.

  data/8_weekly_rosters.csv    one row per player per team per week, and whether
                               he started
  data/8_transactions.csv      one row per player added or dropped
  output/8_weekly_split.csv    one row per team per week: its points, and how many
                               came from the draft and from each thing after it
  output/8_trades.csv          one row per player per side of a trade: what he scored
                               afterwards, and what it did for the owner's lineup

Regular season only. Needs steps 1 and 2. docs/after-the-draft.md explains the
method and docs/data-dictionary.md every column.

    uv run scripts/8_after_the_draft.py    # under a minute
"""

from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import pandas as pd

from fftools.after_draft import PARTS, roster_changes, split_season, trade_table
from fftools.draft import ME
from fftools.league_data import connect, transactions_df, weekly_rosters_df
from fftools.paths import (
    DATA_DIR,
    LEAGUE_DRAFTS_CSV,
    MATCHUPS_CSV,
    OUTPUT_DIR,
    PLAYER_POINTS_CSV,
    TRADES_CSV,
    TRANSACTIONS_CSV,
    WEEKLY_POINTS_CSV,
    WEEKLY_ROSTERS_CSV,
    WEEKLY_SPLIT_CSV,
)
from fftools.progress import step


def download(year: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    league = connect(year)
    return weekly_rosters_df(league), transactions_df(league)


def split(season: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One season's (weekly split, trades)."""
    changes = roster_changes(season["rosters"], season["moves"], season["draft"])
    rosters = season["rosters"]
    names = dict(zip(season["players"]["player_id"], season["players"]["player"]))
    names |= dict(zip(rosters["player_id"], rosters["player"]))
    weeks, effects = split_season(
        rosters, changes, season["draft"], season["weekly"], season["games"], names
    )
    trades = trade_table(changes, effects, season["weekly"], names)
    trades.insert(0, "season", weeks["season"].iloc[0])
    return weeks, trades


def summary(weeks: pd.DataFrame) -> None:
    """Points a week from each part, for Matt, with where that ranks."""
    seasons = weeks.groupby(["season", "owner"])[PARTS].mean()
    ranks = seasons.groupby("season").rank(ascending=False, method="min")
    print(f"\n{ME}, points a week against the draft left alone (place):")
    for season, row in seasons.xs(ME, level="owner").iterrows():
        parts = [
            f"{part.replace('_', ' ')} {row[part]:+.1f} "
            f"({ranks.loc[(season, ME), part]:.0f})"
            for part in PARTS
        ]
        print(f"  {season}: {', '.join(parts)}")


@step(8, "Working out what happened after the draft")
def main() -> None:
    games = pd.read_csv(MATCHUPS_CSV)
    games = games[games["game"] == "regular"]
    years = sorted(games["season"].unique().tolist())
    print("Downloading every week's rosters and pickups:")
    with ThreadPoolExecutor(len(years)) as pool:
        downloads = list(pool.map(download, years))
    rosters = pd.concat([rosters for rosters, _ in downloads])
    moves = pd.concat([moves for _, moves in downloads])
    DATA_DIR.mkdir(exist_ok=True)
    rosters.to_csv(WEEKLY_ROSTERS_CSV, index=False)
    moves.to_csv(TRANSACTIONS_CSV, index=False)
    print(f"  {len(years)} seasons, {len(moves)} players added or dropped")

    files = {
        "rosters": rosters,
        "moves": moves,
        "draft": pd.read_csv(LEAGUE_DRAFTS_CSV),
        "weekly": pd.read_csv(WEEKLY_POINTS_CSV),
        "games": games,
        "players": pd.read_csv(PLAYER_POINTS_CSV),
    }
    seasons = [
        {name: file[file["season"] == year] for name, file in files.items()}
        for year in years
    ]
    for season in seasons:  # only weeks our league has finished
        last = season["games"]["week"].max()
        for name in ("rosters", "weekly"):
            season[name] = season[name][season[name]["week"] <= last]
    with ProcessPoolExecutor() as pool:
        results = list(pool.map(split, seasons))
    weeks = pd.concat([weeks for weeks, _ in results])
    trades = pd.concat([trades for _, trades in results])
    OUTPUT_DIR.mkdir(exist_ok=True)
    weeks.to_csv(WEEKLY_SPLIT_CSV, index=False)
    trades.to_csv(TRADES_CSV, index=False)
    summary(weeks)
    print("\nSaved to data/ and output/. Next: uv run streamlit run app/main.py")


if __name__ == "__main__":
    main()
