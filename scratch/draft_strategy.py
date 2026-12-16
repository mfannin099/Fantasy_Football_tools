"""What has actually paid off in our drafts, by round and position - and how one
owner's picks compare with the rest of the league.

Raw points can't be compared across positions (an ordinary QB outscores a good
RB), so every pick is judged on two things:
  value - points above a replacement-level player at that position that season
          (see utils.replacement_points), never below 0, because a bust gets
          dropped for someone off waivers.
  hit   - the player beat replacement level, i.e. was worth starting in a
          12-team league.

A season still in progress counts with the points scored so far, so its values
run a little low.

Output: the tables below, plus scratch/output/draft_strategy.xlsx with every
pick's value. Run draft_history.py first; this reads the CSVs it saves.

    uv run scratch/draft_strategy.py                     # MY_NAME vs the league
    uv run scratch/draft_strategy.py "Seth Quimzon"      # someone else
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from draft_history import CSV_PATH, OUTPUT_DIR, PLAYERS_PATH
from utils import replacement_points

XLSX_PATH = OUTPUT_DIR / "draft_strategy.xlsx"
MY_NAME = "Matt Fannin"

# Single rounds have too few picks per position to trust, so group them.
STAGES = {"1-2": 2, "3-4": 4, "5-6": 6, "7-9": 9, "10-14": 14}
POSITIONS = ["RB", "WR", "QB", "TE", "D/ST", "K"]
MIN_PICKS = 8  # hide averages built on fewer picks than this


def add_value(history: pd.DataFrame, all_players: pd.DataFrame) -> pd.DataFrame:
    """Add stage, value, hit, and value compared with others in that round."""
    replacement = {
        (season, pos): points
        for season, players in all_players.groupby("season")
        for pos, points in replacement_points(players).items()
    }
    picks = history.copy()
    picks["replacement"] = [
        replacement[key] for key in zip(picks["season"], picks["position"])
    ]
    above = picks["season_points"] - picks["replacement"]
    picks["value"] = above.clip(lower=0)
    picks["hit"] = above > 0
    picks["stage"] = pd.cut(
        picks["round"], [0, *STAGES.values()], labels=list(STAGES)
    )
    same_round = picks.groupby(["season", "round"])["value"]
    picks["vs_round_avg"] = picks["value"] - same_round.transform("mean")
    return picks


def by_stage_and_position(picks: pd.DataFrame, column: str) -> pd.DataFrame:
    """Average of `column` per stage and position; blank where too few picks."""
    grouped = picks.groupby(["stage", "position"], observed=True)[column]
    table = grouped.mean().where(grouped.size() >= MIN_PICKS).unstack()
    return table.reindex(columns=POSITIONS)


def show(table: pd.DataFrame, title: str, note: str = "") -> None:
    print(f"\n=== {title} ===")
    if note:
        print(f"({note})")
    text = table.map(lambda v: "-" if pd.isna(v) else f"{v:.0f}")
    print(text.to_string())


def main(owner: str) -> None:
    if not (CSV_PATH.exists() and PLAYERS_PATH.exists()):
        sys.exit("No saved data yet - run `uv run scratch/draft_history.py` first.")
    picks = add_value(pd.read_csv(CSV_PATH), pd.read_csv(PLAYERS_PATH))
    mine = picks[picks["owner"] == owner]
    if mine.empty:
        sys.exit(f"No picks by {owner!r}. Owners: {sorted(picks['owner'].unique())}")

    seasons = f"{picks['season'].min()}-{picks['season'].max()}"
    print(f"{len(picks)} picks, {seasons}. '-' means fewer than {MIN_PICKS} picks.")

    counts = pd.crosstab(picks["stage"], picks["position"])[POSITIONS]
    value = by_stage_and_position(picks, "value")
    hits = by_stage_and_position(picks, "hit") * 100
    show(value, "Average value of a pick", "points above replacement, by round")
    show(hits, "Hit rate %", "how often the player was worth starting")
    show(counts, "Number of picks behind those averages")

    # vs_round_avg is zero on average across the league by construction, so
    # positive means better than what others got in the same rounds.
    others = picks[picks["owner"] != owner]
    compare = pd.DataFrame(
        {
            "picks": mine.groupby("stage", observed=True).size(),
            "my value": mine.groupby("stage", observed=True)["value"].mean(),
            "others' value": others.groupby("stage", observed=True)["value"].mean(),
            "my hit %": mine.groupby("stage", observed=True)["hit"].mean() * 100,
            "others' hit %": others.groupby("stage", observed=True)["hit"].mean() * 100,
        }
    )
    show(compare, f"{owner} vs. the rest of the league, by round")

    mix = pd.DataFrame(
        {
            f"{who} {stage}": group[group["stage"] == stage]["position"].value_counts(
                normalize=True
            )
            * 100
            for stage in ["1-2", "3-4", "5-6", "7-9"]
            for who, group in [("me", mine), ("others", others)]
        }
    ).reindex(POSITIONS[:4])
    show(mix.fillna(0), "% of picks spent on each position")

    totals = picks.groupby(["season", "owner"])["value"].sum().rename("value")
    ranks = totals.groupby("season").rank(ascending=False).rename("rank of 12")
    by_season = pd.concat([totals, ranks], axis=1).xs(owner, level="owner")
    show(by_season, f"{owner}: total draft value each season")

    columns = ["season", "round", "player", "position", "season_points", "vs_round_avg"]
    ranked = mine.sort_values("vs_round_avg", ascending=False)[columns].round(0)
    print(f"\n=== {owner}: best picks for the round ===")
    print(ranked.head(5).to_string(index=False))
    print(f"\n=== {owner}: worst picks for the round ===")
    print(ranked.tail(5).iloc[::-1].to_string(index=False))

    with pd.ExcelWriter(XLSX_PATH, engine="openpyxl") as writer:
        value.round(1).to_excel(writer, sheet_name="Value by round")
        hits.round(0).to_excel(writer, sheet_name="Hit rate by round")
        compare.round(1).to_excel(writer, sheet_name="Me vs league")
        picks.round(1).to_excel(writer, sheet_name="Every pick", index=False)
        for sheet in writer.sheets.values():
            sheet.freeze_panes = "A2"
            for column in "ABCDEFGHIJKLMNOPQ":
                sheet.column_dimensions[column].width = 16
        every_pick = writer.sheets["Every pick"]
        every_pick.auto_filter.ref = every_pick.dimensions
    print(f"\nSaved {XLSX_PATH}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else MY_NAME)
