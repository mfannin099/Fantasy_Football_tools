"""Pull every draft this league has had, from the first season to the current one.

ESPN treats each season as its own League object, so this connects once per
year and reads `league.draft` from each. Which years exist comes from ESPN
itself (`league.previousSeasons` on the current season) rather than being
hard-coded, so next season gets picked up automatically.

Team names change year to year, so each pick also carries the owner's name -
that's the stable key for comparing one manager's drafts across seasons.

Output: one combined DataFrame, saved to Scratch/output/draft_history.csv.

    uv run Scratch/draft_history.py            # all seasons
    uv run Scratch/draft_history.py 2024 2025  # just these seasons
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import connect

OUTPUT_PATH = Path(__file__).resolve().parent / "output" / "draft_history.csv"


def owner_name(team) -> str | None:
    """'First Last' of the team's primary owner, or None if unknown."""
    if not team or not team.owners:
        return None
    owner = team.owners[0]
    name = f"{owner.get('firstName', '')} {owner.get('lastName', '')}".strip()
    return name or owner.get("displayName")


def season_draft_df(league) -> pd.DataFrame:
    """One row per pick for the season `league` was connected to."""
    team_count = league.settings.team_count
    rows = [
        {
            "season": league.year,
            "overall_pick": (pick.round_num - 1) * team_count + pick.round_pick,
            "round": pick.round_num,
            "round_pick": pick.round_pick,
            "player": pick.playerName,
            "player_id": pick.playerId,
            "team_name": pick.team.team_name if pick.team else None,
            "owner": owner_name(pick.team),
            "keeper": pick.keeper_status,
            "bid_amount": pick.bid_amount,
        }
        for pick in league.draft
    ]
    return pd.DataFrame(rows)


def main(requested_years: list[int]) -> None:
    current = connect()
    all_years = sorted([*current.previousSeasons, current.year])
    print(f"{current.settings.name}: ESPN has seasons {all_years}")

    years = requested_years or all_years
    missing = set(years) - set(all_years)
    if missing:
        print(f"  Skipping {sorted(missing)} - not seasons of this league")
        years = [y for y in years if y in all_years]

    frames = []
    for year in years:
        # Reuse the connection we already have for the current season.
        league = current if year == current.year else connect(year)
        df = season_draft_df(league)
        if df.empty:
            print(f"  {year}: no draft recorded")
            continue
        unnamed = (df["player"] == "").sum()
        note = f" ({unnamed} picks with no player name)" if unnamed else ""
        print(f"  {year}: {len(df)} picks, {df['round'].max()} rounds{note}")
        frames.append(df)

    if not frames:
        print("No drafts found.")
        return

    history = pd.concat(frames, ignore_index=True).sort_values(
        ["season", "overall_pick"]
    )

    OUTPUT_PATH.parent.mkdir(exist_ok=True)
    history.to_csv(OUTPUT_PATH, index=False)
    print(f"\nSaved {len(history)} picks to {OUTPUT_PATH.relative_to(Path.cwd())}")

    print("\n=== First round, every season ===")
    first_round = history[history["round"] == 1].pivot(
        index="round_pick", columns="season", values="player"
    )
    print(first_round.to_string())


if __name__ == "__main__":
    main([int(arg) for arg in sys.argv[1:]])
