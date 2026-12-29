"""Step 6 of 8: which round 1-3 picks bust, and the warning signs before the draft.

A bust is an early pick (top 36 by ADP) who finished 12 or more places worse at
his position than he was drafted: drafted as RB6, finished RB18 or worse.

Prints:
  1. How often early picks bust, by position and round, and why (injury or play)
  2. Each warning sign: bust rate with and without it, and whether that's chance
  3. Bust rate by number of warning signs, and whether the signs predict
     seasons they never saw
  4. A checklist for draft day
  5. The watch list for the next draft (saved to output/6_early_pick_watch_list.csv)

Learns from every finished season of ESPN/FFC ADP since 2018 (step 1), with age,
games and usage from nflverse (saved to data/6_nfl_player_seasons.csv). Also saves
each NFL team's bye weeks for step 7 (data/6_nfl_bye_weeks.csv).
docs/early-pick-busts.md explains each sign and test.

    uv run scripts/6_early_pick_busts.py    # under a minute
"""

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import rankdata

from fftools.busts import (
    GREEN_FLAGS,
    RED_FLAGS,
    SHORT,
    early_picks,
    league_picks,
    watch_list,
)
from fftools.nfl_history import bye_weeks, player_seasons
from fftools.paths import (
    ADP_CSV,
    BYE_WEEKS_CSV,
    LEAGUE_DRAFTS_CSV,
    NFL_SEASONS_CSV,
    PLAYER_POINTS_CSV,
    STANDINGS_CSV,
    WATCH_LIST_CSV,
)
from fftools.progress import step
from fftools.stats import group_difference, q_values

WIDTH = 78
HINT_P = 0.25  # p below this with a higher bust rate = tiebreaker sign


def heading(title: str) -> None:
    print(f"\n{'=' * WIDTH}\n{title}\n{'=' * WIDTH}")


def pct(x: float) -> str:
    return "  -" if pd.isna(x) else f"{x:.0%}"


def load() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    adp = pd.read_csv(ADP_CSV)
    newest = int(adp["season"].max())
    print("  NFL player stats and ages...", flush=True)
    nfl = player_seasons(newest)
    NFL_SEASONS_CSV.parent.mkdir(exist_ok=True)
    nfl.to_csv(NFL_SEASONS_CSV, index=False)
    print("  Bye weeks...", flush=True)
    bye_weeks(newest).to_csv(BYE_WEEKS_CSV, index=False)
    print(f"  Saved data/{NFL_SEASONS_CSV.name} and data/{BYE_WEEKS_CSV.name}")
    return adp, nfl, early_picks(adp, nfl)


def only_preseason(done: pd.DataFrame) -> pd.DataFrame:
    """The finished picks, with the projection sign blank unless it used ESPN's.

    RotoWire's 2026 projections were first saved that December, so they may show
    injuries from the season. The board shows them, but they aren't evidence.
    """
    done = done.copy()
    has_espn = done.groupby("season")["projected_points"].transform("count") > 0
    done["red_flags"] -= done["proj_lower"].where(~has_espn).fillna(0).astype(int)
    done["proj_lower"] = done["proj_lower"].where(has_espn)
    return done


def base_rates(done: pd.DataFrame) -> None:
    seasons = f"{done['season'].min()}-{done['season'].max()}"
    heading(f"1. HOW OFTEN EARLY PICKS BUST ({len(done)} top-36 picks, {seasons})")
    busts = done[done["bust"]]
    injured = (busts["cause"] == "injury").mean()
    print(
        f"{done['bust'].mean():.0%} of early picks busted: about {done['bust'].mean() * 36:.0f}"
        f" of the 36 players taken in rounds 1-3 each year."
    )
    print(
        f"{injured:.0%} of busts missed 4+ games (injury); the other {1 - injured:.0%}"
        f" played and fell short."
    )
    print(
        f"A typical bust finished {(busts['finish_rank'] - busts['adp_pos_rank']).median():.0f}"
        " places below his cost at his position."
    )
    table = pd.concat(
        [
            done.groupby("position")["bust"].agg(picks="size", bust_rate="mean"),
            done.groupby("round")["bust"]
            .agg(picks="size", bust_rate="mean")
            .rename(index=lambda r: f"round {r}"),
        ]
    )
    table["bust_rate"] = table["bust_rate"].map(pct)
    print("\n" + table.to_string())
    print("(QB and TE have fewer starters, so their bust rates rest on few picks.)")


def sign_tests(done: pd.DataFrame) -> pd.DataFrame:
    heading(
        "2. WARNING SIGNS (bust rate with vs without; chance tested within seasons)"
    )
    rows = []
    for key, label in (RED_FLAGS | GREEN_FLAGS).items():
        known = done[done[key].notna()]
        flag = known[key].astype(bool)
        diff, p = group_difference(flag, known["bust"].astype(float), known["season"])
        rows.append(
            {
                "key": key,
                "sign": label,
                "kind": "red" if key in RED_FLAGS else "green",
                "picks": int(flag.sum()),
                "with": known.loc[flag, "bust"].mean(),
                "without": known.loc[~flag, "bust"].mean(),
                "diff": diff,
                "p": p,
            }
        )
    tests = pd.DataFrame(rows)
    tests["q"] = q_values(tests["p"])
    show = tests.copy()
    for col in ["with", "without"]:
        show[col] = show[col].map(pct)
    show["diff"] = show["diff"].map(lambda d: f"{d:+.0%}")
    show["p"] = show["p"].map(lambda p: f"{p:.3f}")
    show["q"] = show["q"].map(lambda q: f"{q:.2f}")
    print(
        show[["sign", "picks", "with", "without", "diff", "p", "q"]].to_string(
            index=False
        )
    )
    print(
        "with/without = share of those picks that busted. p = how often random luck"
        "\nlooks this strong; q = p adjusted for testing every sign at once."
        "\n(The projection sign leaves out 2023 and 2026, which have no ESPN projections"
        "\nfrom before the season.)"
    )
    flagged = done[done["proj_lower"] == 1]
    healthy = flagged[flagged["projection"] > 0]
    print(
        f"\nCaveat on the projection sign: these are the last preseason projections, so they"
        f"\ninclude late-August news (a player hurt just before the season is projected"
        f"\nat 0). Leaving those out, {int(healthy['bust'].sum())} of {len(healthy)}"
        f" still busted. On draft day, use that day's projection."
    )
    return tests


def _logistic(x: np.ndarray, y: np.ndarray, penalty: float = 1.0) -> np.ndarray:
    """Ridge logistic regression weights (first weight is the intercept)."""
    x1 = np.column_stack([np.ones(len(x)), x])

    def loss(w: np.ndarray) -> float:
        z = x1 @ w
        return np.sum(np.logaddexp(0, z) - y * z) + penalty * np.sum(w[1:] ** 2)

    return minimize(loss, np.zeros(x1.shape[1]), method="L-BFGS-B").x


def _auc(score: np.ndarray, y: np.ndarray) -> float:
    ranks = rankdata(score)
    n1 = y.sum()
    n0 = len(y) - n1
    return (ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def predictive_check(done: pd.DataFrame) -> dict:
    heading("3. DO THE SIGNS ADD UP? (bust rate by number of red flags)")
    counts = done.groupby(done["red_flags"].clip(upper=3))["bust"].agg(
        picks="size", bust_rate="mean"
    )
    counts.index = [f"{n}{'+' if n == 3 else ''} flags" for n in counts.index]
    counts["bust_rate"] = counts["bust_rate"].map(pct)
    print(counts.to_string())

    features = list(RED_FLAGS)
    x = done[features].fillna(0).to_numpy(float)
    positions = [
        (done["position"] == pos).to_numpy(float) for pos in ["RB", "QB", "TE"]
    ]
    x = np.column_stack([x, *positions])
    y = done["bust"].to_numpy(float)
    seasons = done["season"].to_numpy()
    model = np.empty(len(y))
    base = np.empty(len(y))
    for s in np.unique(seasons):
        test = seasons == s
        w = _logistic(x[~test], y[~test])
        model[test] = 1 / (1 + np.exp(-(w[0] + x[test] @ w[1:])))
        base[test] = y[~test].mean()
    brier_model = np.mean((model - y) ** 2)
    brier_base = np.mean((base - y) ** 2)
    result = {
        "count_auc": _auc(done["red_flags"].to_numpy(float), y),
        "model_auc": _auc(model, y),
        "skill": 1 - brier_model / brier_base,
    }
    print(
        f"\nRanking picks by flag count sorts busts from non-busts {result['count_auc']:.0%}"
        " of the time (50% = coin flip, 100% = perfect)."
    )
    print(
        "A model weighing every flag and position, fit without each season and"
        f" tested on it,\nsorts them {result['model_auc']:.0%} of the time and is"
        f" {result['skill']:+.0%} better than guessing the average bust rate."
    )
    return result


def checklist(tests: pd.DataFrame, check: dict) -> None:
    heading("4. DRAFT-DAY CHECKLIST FOR ROUNDS 1-3")
    red = tests[tests["kind"] == "red"].sort_values("diff", ascending=False)
    groups = {
        "Mark him down (a real difference, unlikely to be chance)": red[
            red["q"] < 0.10
        ],
        "Use as a tiebreaker (a hint, could still be chance)": red[
            (red["q"] >= 0.10) & (red["p"] < HINT_P) & (red["diff"] > 0)
        ],
        "No clear evidence it matters (could be chance either way)": red[
            (red["q"] >= 0.10) & ((red["p"] >= HINT_P) | (red["diff"] <= 0))
        ],
    }
    for title, group in groups.items():
        print(f"\n{title}:")
        if group.empty:
            print("  (none)")
        for _, row in group.iterrows():
            print(
                f"  - {row['sign']}: {pct(row['with'])} bust vs {pct(row['without'])}"
            )
    green = tests[tests["kind"] == "green"].iloc[0]
    print(
        f"\nSafer sign: {green['sign'].lower()} ({pct(green['with'])} bust vs"
        f" {pct(green['without'])})."
    )
    if check["skill"] <= 0:
        print(
            "\nHonest limit: together the signs don't beat the plain bust rate on seasons"
            "\nthey haven't seen. Most busts are injuries, which these signs barely predict."
            "\nTreat the list as a way to break ties between players at the same ADP."
        )


def league_check(
    drafts: pd.DataFrame, points: pd.DataFrame, standings: pd.DataFrame
) -> None:
    picks = league_picks(drafts, points)
    early = picks[(picks["round"] <= 3)].merge(
        standings[["season", "owner", "season_over"]], on=["season", "owner"]
    )
    done = early[early["season_over"]]
    print(
        f"\nIn our league ({done['season'].min()}-{done['season'].max()}),"
        f" {done['bust'].mean():.0%} of round 1-3 picks busted by the same rule"
        " (cost = where he went in our draft)."
    )


def next_draft(adp: pd.DataFrame, nfl: pd.DataFrame, tests: pd.DataFrame) -> None:
    newest = int(adp["season"].max())
    started = adp.loc[adp["season"] == newest, "actual_points"].fillna(0).gt(0).any()
    season = newest + 1 if started else newest
    board = watch_list(adp, nfl, season)
    heading(f"5. WATCH LIST FOR THE {season} DRAFT ({len(board)} players)")
    if started:
        print(
            f"No {season} ADP yet, so this is {newest}'s top 36 by ADP plus {newest}'s"
            f"\nstarters by points per game. Signs that need a cost are left blank: rerun"
            f"\nafter step 1 pulls the {season} ADP (late summer) for the full check."
        )
    strong = tests.loc[
        (tests["kind"] == "red") & (tests["p"] < HINT_P) & (tests["diff"] > 0), "key"
    ]
    board["warning_signs"] = board.apply(
        lambda r: "; ".join(RED_FLAGS[k] for k in RED_FLAGS if r[k] == 1), axis=1
    )
    board["key_signs"] = (
        board[list(strong)].fillna(0).sum(axis=1).astype(int) if len(strong) else 0
    )
    out = board.assign(
        player_id=board["player_id"].astype("Int64"),
        age=board["age"].round(1),
        last_season_ppg_rank=board["ppg_rank_last"],
        games_last_season=board["games_last"],
        games_missed_last_two=(
            board["missed_games_last"].fillna(0)
            + board["missed_games_two_ago"].fillna(0)
        ),
    )
    cols = [
        "season",
        "player_id",
        "player",
        "position",
        "age",
        "last_season_ppg_rank",
        "games_last_season",
        "games_missed_last_two",
        "red_flags",
        "key_signs",
        "warning_signs",
    ]
    if "last_adp_rank" in out:
        cols.insert(4, "last_adp_rank")
    if "adp_rank" in out:
        cols.insert(4, "adp_rank")
    out = out[cols].sort_values(["key_signs", "red_flags"], ascending=False)
    WATCH_LIST_CSV.parent.mkdir(exist_ok=True)
    out.to_csv(WATCH_LIST_CSV, index=False)
    out = out.copy()
    out["key"] = board.loc[out.index].apply(
        lambda r: ", ".join(SHORT[k] for k in strong if r[k] == 1), axis=1
    )
    out["other"] = board.loc[out.index].apply(
        lambda r: ", ".join(
            SHORT[k] for k in RED_FLAGS if r[k] == 1 and k not in set(strong)
        ),
        axis=1,
    )
    show = (
        out[out["key_signs"] > 0]
        .head(20)
        .rename(
            columns={
                "last_season_ppg_rank": "ppg_rank",
                "games_missed_last_two": "missed_2yr",
                "key": "key signs",
                "other": "other signs",
            }
        )
    )
    print(
        "\nPlayers with key warning signs (the 'mark down' and 'tiebreaker' signs above):"
    )
    print(
        show[
            [
                "player",
                "position",
                "age",
                "ppg_rank",
                "missed_2yr",
                "key signs",
                "other signs",
            ]
        ].to_string(index=False)
    )
    clean = out[out["red_flags"] == 0]
    print(f"\nNo warning signs at all ({len(clean)}): " + ", ".join(clean["player"]))
    print(
        f"\nAll {len(out)} players with every flag: {WATCH_LIST_CSV.relative_to(WATCH_LIST_CSV.parents[1])}"
    )


@step(6, "Downloading NFL history and finding warning signs")
def main() -> None:
    adp, nfl, picks = load()
    done = only_preseason(picks[picks["season_over"]])
    base_rates(done)
    league_check(
        pd.read_csv(LEAGUE_DRAFTS_CSV),
        pd.read_csv(PLAYER_POINTS_CSV),
        pd.read_csv(STANDINGS_CSV),
    )
    tests = sign_tests(done)
    check = predictive_check(done)
    checklist(tests, check)
    next_draft(adp, nfl, tests)
    print("\nNext: uv run scripts/7_build_draft_board.py")


if __name__ == "__main__":
    main()
