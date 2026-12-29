"""Step 4 of 8: how our league drafts, and each owner's habits.

  output/4_team_drafts.csv     one row per team and season: opening picks,
                               strategies, when each position was first
                               taken, and results
  output/4_owner_profiles.csv  one row per owner with 2+ seasons: habits,
                               results and a one-line summary

League-wide context (positions by round, when positions go, reaches against
ADP, common openings, how each strategy did) is printed, not saved.

docs/data-dictionary.md explains every column. Needs steps 1-3 first.

    uv run scripts/4_league_tendencies.py    # a few seconds
"""

import sys

import pandas as pd

from fftools.paths import (
    ADP_CSV,
    GRADES_CSV,
    LEAGUE_DRAFTS_CSV,
    OUTPUT_DIR,
    PROFILES_CSV,
    STANDINGS_CSV,
    TEAM_DRAFTS_CSV,
)
from fftools.progress import step
from fftools.tendencies import (
    SKILL,
    STRATEGIES,
    add_adp,
    owner_profiles,
    positions_by_round,
    team_drafts,
)


def when_positions_go(picks: pd.DataFrame) -> pd.DataFrame:
    """Average overall pick of the 1st, 6th and 12th player taken at a position."""
    picks = picks.sort_values("overall_pick")
    picks["nth"] = picks.groupby(["season", "position"]).cumcount() + 1
    wanted = picks[picks["nth"].isin([1, 6, 12])]
    table = wanted.pivot_table(
        index="position", columns="nth", values="overall_pick", aggfunc="mean"
    )
    table.columns = [f"{n}{'st' if n == 1 else 'th'} taken" for n in table.columns]
    return table.reindex(["QB", "TE", "K", "D/ST"]).round(0)


def strategy_results(teams: pd.DataFrame) -> pd.DataFrame:
    """How drafts with each strategy turned out."""
    rows = {"All drafts": teams}
    for name in STRATEGIES:
        rows[name] = teams[teams["strategies"].str.contains(name, regex=False)]
    return pd.DataFrame(
        {
            name: {
                "drafts": len(group),
                "result_score": group["result_score"].mean(),
                "wins": group["wins"].mean(),
                "playoffs": (
                    f"{group['made_playoffs'].mean():.0%}" if len(group) else "-"
                ),
                "titles": int((group["final_place"] == 1).sum()),
            }
            for name, group in rows.items()
        }
    ).T


def show(title: str, table: pd.DataFrame | pd.Series) -> None:
    print(f"\n=== {title} ===")
    print(table.to_string(float_format="{:.1f}".format))


@step(4, "Working out how each owner drafts")
def main() -> None:
    needed = (LEAGUE_DRAFTS_CSV, ADP_CSV, STANDINGS_CSV, GRADES_CSV)
    if not all(path.exists() for path in needed):
        sys.exit("Missing data - run steps 1-3 first.")
    picks = add_adp(pd.read_csv(LEAGUE_DRAFTS_CSV), pd.read_csv(ADP_CSV))
    grades = pd.read_csv(GRADES_CSV)
    standings = pd.read_csv(STANDINGS_CSV)

    teams = team_drafts(picks, grades, standings)
    profiles = owner_profiles(teams, picks)

    show("Share of each round's picks by position (%)", positions_by_round(picks))
    show("When positions go (average overall pick)", when_positions_go(picks))
    skill = picks[picks["position"].isin(SKILL) & (picks["round"] <= 10)]
    show(
        "Picks before ADP, rounds 1-10 (above 0 = the league reaches)",
        skill.groupby("position")["picks_before_adp"].median(),
    )
    show(
        "Most common first two picks",
        teams["opening"].str.split("-").str[:2].str.join("-").value_counts().head(5),
    )
    show(
        "Strategies and results (2026 has no final places yet)",
        strategy_results(teams),
    )
    seasons_drafted = picks.groupby("player")["season"].nunique()
    show(
        "Drafted in the most seasons",
        seasons_drafted.sort_values(ascending=False).head(8),
    )
    print("\n=== Owners ===")
    for owner in profiles.itertuples():
        print(f"  {owner.owner}: {owner.summary}")

    OUTPUT_DIR.mkdir(exist_ok=True)
    teams.to_csv(TEAM_DRAFTS_CSV, index=False)
    profiles.to_csv(PROFILES_CSV, index=False)
    print("\nSaved output/4_team_drafts.csv and output/4_owner_profiles.csv")
    print("Next: uv run scripts/5_winning_analysis.py")


if __name__ == "__main__":
    main()
