"""Save what the draft planner learns from: ADP, projections and results.

Covers every season since 2018 (see fftools/market.py for the sources) in
data/market.csv.

Run it right before the draft. ESPN overwrites its preseason projections once
games start, so if a season already saved here has good ones and ESPN's are
now gone, the saved ones are kept.

    uv run scripts/get_draft_data.py         # every season
    uv run scripts/get_draft_data.py 2027    # refresh just this one
"""

import sys
from datetime import date

import pandas as pd

from fftools.forecast import usable_projections
from fftools.market import FIRST_SEASON, season_market
from fftools.storage import DATA_DIR, MARKET_CSV, keep_other_seasons


def keep_saved_projections(new: pd.DataFrame, saved: pd.DataFrame) -> pd.DataFrame:
    """Use the saved preseason projections if ESPN has since overwritten them."""
    if saved.empty or not usable_projections(saved) or usable_projections(new):
        return new
    before = saved.dropna(subset=["player_id"]).set_index("player_id")["projection"]
    return new.assign(projection=new["player_id"].map(before))


def main(requested_years: list[int]) -> None:
    years = requested_years or range(FIRST_SEASON, date.today().year + 1)
    saved = pd.read_csv(MARKET_CSV) if MARKET_CSV.exists() else None
    frames = []
    for year in years:
        season = season_market(year)
        if season.empty:
            print(f"  {year}: not published yet, skipping")
            continue
        if saved is not None:
            season = keep_saved_projections(season, saved[saved["season"] == year])
        drafted = season["adp"].notna().sum()
        projections = "yes" if usable_projections(season) else "NO"
        print(f"  {year}: {drafted} players with ADP, preseason projections: {projections}")
        frames.append(season)

    if not frames:
        sys.exit("Nothing to save.")
    DATA_DIR.mkdir(exist_ok=True)
    market = keep_other_seasons(pd.concat(frames, ignore_index=True), MARKET_CSV)
    # Simulated drafts depend on the row order, so always break ADP ties the same way.
    market = market.sort_values(["season", "adp", "player_id"])
    market.to_csv(MARKET_CSV, index=False)
    print(f"Saved {MARKET_CSV}")


if __name__ == "__main__":
    main([int(arg) for arg in sys.argv[1:]])
