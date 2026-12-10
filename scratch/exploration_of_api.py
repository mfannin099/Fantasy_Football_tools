"""Exploration: player points + draft history, for a future draft-value model.

The eventual goal is a model that predicts who's worth drafting next year.
This checks whether the two inputs that needs - season points per player,
and draft history (round/pick/team/bid) - are actually available from the
API. The connection and DataFrame-shaping logic live in utils.py at the
project root so other scripts/notebooks can reuse them.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import connect, draft_value_df, rostered_players_df


def main():
    league = connect()
    print(f"Connected: {league.settings.name} ({league.year})")
    print(f"Prior seasons on record for this league: {league.previousSeasons}")

    players_df = rostered_players_df(league)
    print(f"\n=== Rostered players: {len(players_df)} ===")
    print(
        players_df.sort_values("total_points", ascending=False)
        .head(10)
        .to_string(index=False)
    )

    draft_df = draft_value_df(league)
    print(f"\n=== Draft history: {len(draft_df)} picks ===")
    if draft_df.empty:
        print("  No draft recorded for this league/year.")
        return

    print(draft_df.head(10).to_string(index=False))

    print("\n=== Best value picks (drafted after round 5, ranked by points) ===")
    value = draft_df[draft_df["round"] > 5].sort_values("total_points", ascending=False)
    print(value.head(10).to_string(index=False))

    print("\n=== Biggest busts (drafted in first 3 rounds, ranked by points) ===")
    busts = draft_df[draft_df["round"] <= 3].sort_values("total_points")
    print(busts.head(10).to_string(index=False))


if __name__ == "__main__":
    main()
