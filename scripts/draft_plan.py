"""A draft plan for each of the 12 slots.

Walks through a typical draft from every slot: the other teams pick in ADP
order and we follow the advice in fftools/advisor.py. For each round it shows
a target, two fallbacks, and each one's chance of still being there.

Real drafts drift from this quickly, so use it to prepare and use
draft_day.py during the draft.

Output: reports/draft_plan.xlsx. Run get_draft_data.py first.

    uv run scripts/draft_plan.py          # the newest season with ADP
    uv run scripts/draft_plan.py 2027
"""

import sys

import pandas as pd

from fftools.advisor import advise
from fftools.forecast import load_season_to_draft
from fftools.league import ROUNDS, TEAMS
from fftools.simulate import LATE_PICKS, DraftSimulator, snake_picks
from fftools.storage import REPORTS_DIR

XLSX_PATH = REPORTS_DIR / "draft_plan.xlsx"


def plan_slot(simulator: DraftSimulator, slot: int) -> pd.DataFrame:
    players = simulator.players
    my_picks = snake_picks(slot, ROUNDS)[: ROUNDS - LATE_PICKS]
    simulator.start([], [], 1)
    chances = [simulator.chance_left(pick, i) for i, pick in enumerate(my_picks)]

    by_adp = players["adp"].sort_values().index.tolist()
    taken, mine, rows = set(by_adp[: slot - 1]), [], []

    def describe(i: int, turn: int) -> str:
        player = players.loc[i]
        chance = chances[turn][i]
        return f"{player['player']} ({player['position']}, {chance:.0%})"

    for turn, pick in enumerate(my_picks):
        advice = advise(simulator, taken, mine, pick, my_picks)
        # Fallbacks: the next two by ADP at positions the simulator rates best.
        good = advice.options["position"].iloc[:2].tolist()
        fallbacks = [
            i
            for i in by_adp
            if i not in taken
            and i != advice.pick
            and players.at[i, "position"] in good
        ][:2]
        rows.append(
            {
                "round": turn + 1,
                "pick": pick,
                "target": describe(advice.pick, turn),
                "fallback 1": describe(fallbacks[0], turn),
                "fallback 2": describe(fallbacks[1], turn),
            }
        )
        mine.append(advice.pick)
        taken.add(advice.pick)
        # The other teams pick in ADP order until we're up again.
        if turn + 1 < len(my_picks):
            others = simulator.gone_by(my_picks[turn + 1], 1)
            taken.update([i for i in by_adp if i not in taken][:others])
    for late in range(LATE_PICKS):
        rnd = ROUNDS - LATE_PICKS + late + 1
        rows.append(
            {
                "round": rnd,
                "pick": snake_picks(slot, ROUNDS)[rnd - 1],
                "target": "Defense" if late == 0 else "Kicker",
            }
        )
    return pd.DataFrame(rows).fillna("")


def main(year: int | None) -> None:
    year, forecast, players = load_season_to_draft(year)
    simulator = DraftSimulator(players, forecast, ROUNDS)
    REPORTS_DIR.mkdir(exist_ok=True)
    with pd.ExcelWriter(XLSX_PATH, engine="openpyxl") as writer:
        for slot in range(1, TEAMS + 1):
            plan = plan_slot(simulator, slot)
            print(f"\n=== {year} plan from slot {slot} ===")
            print(plan.to_string(index=False))
            plan.to_excel(writer, sheet_name=f"Slot {slot}", index=False)
            sheet = writer.sheets[f"Slot {slot}"]
            sheet.freeze_panes = "A2"
            for column in "CDE":
                sheet.column_dimensions[column].width = 34
    print("\n(%) is the chance he's still there at that pick.")
    print(f"Saved {XLSX_PATH}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else None)
