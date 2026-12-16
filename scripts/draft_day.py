"""Advice during a live draft. Type each pick as it happens.

    uv run scripts/draft_day.py 7         # you draft 7th
    uv run scripts/draft_day.py 7 2026    # practice on a past season

At each prompt, type:
  part of a name   that player was picked ("jefferson")
  k                a kicker or defense was picked
  ?                someone who isn't on the list was picked
  undo             take back the last pick
  quit             stop; running the same command again carries on

Picks are saved as you go in data/draft_day.json.
Run get_draft_data.py just before the draft.
"""

import json
import sys

from fftools.advisor import advise
from fftools.forecast import load_season_to_draft
from fftools.market import name_key
from fftools.simulate import LATE_PICKS, ROUNDS, DraftSimulator, snake_picks
from fftools.storage import DATA_DIR
from fftools.value import TEAMS

SAVE_PATH = DATA_DIR / "draft_day.json"
NOBODY = -1  # a pick that doesn't affect ours: kicker, defense or unlisted


def show_advice(simulator, picks: list[int], my_picks: list[int]) -> None:
    players = simulator.players
    pick = len(picks) + 1
    taken = {i for i in picks if i != NOBODY}
    mine = [picks[p - 1] for p in my_picks if p < pick and picks[p - 1] != NOBODY]
    advice = advise(simulator, taken, mine, pick, my_picks)
    later = [p for p in my_picks if p > pick]
    chance = simulator.chance_left(later[0], 1) if later else None

    names = [f"{players.at[i, 'player']} ({players.at[i, 'position']})" for i in mine]
    print(f"\nYour team: {', '.join(names) or 'empty'}")
    print(f">>> TAKE {players.at[advice.pick, 'player']}")
    print(f"    {'best at each position':30} {'ADP':>5} {'vs ADP pick':>12} {'back next turn':>15}")
    for option in advice.options.itertuples():
        player = players.loc[option.player]
        label = f"{player['player']} ({option.position})"
        back = f"{chance[option.player]:.0%}" if later else "-"
        print(f"    {label:30} {player['adp']:5.0f} {option.gain:+8.0f} pts {back:>15}")


def find_player(text: str, players, taken: set[int]) -> int | None:
    """The player meant by `text`, asking if there's more than one."""
    wanted = name_key(text, "").replace(" ", "")
    matches = [
        i
        for i, name in players["player"].items()
        if i not in taken and wanted and wanted in name_key(name, "")
    ]
    if not matches:
        print("  Nobody left by that name. Type ? if he isn't on the list.")
        return None
    if len(matches) == 1:
        return matches[0]
    matches = matches[:9]
    for number, i in enumerate(matches, start=1):
        print(f"  {number}. {players.at[i, 'player']} ({players.at[i, 'position']})")
    answer = input("  Which number? ").strip()
    if answer.isdigit() and 1 <= int(answer) <= len(matches):
        return matches[int(answer) - 1]
    return None


def main(slot: int, year: int | None) -> None:
    year, forecast, players = load_season_to_draft(year)
    simulator = DraftSimulator(players, forecast, ROUNDS)
    players = simulator.players
    all_my_picks = snake_picks(slot, ROUNDS)
    my_picks = all_my_picks[: ROUNDS - LATE_PICKS]

    # Saved by player id, because row numbers change when the data is refreshed.
    row_of = {int(pid): i for i, pid in enumerate(players["player_id"])}
    picks: list[int] = []
    if SAVE_PATH.exists():
        saved = json.loads(SAVE_PATH.read_text())
        if saved["slot"] == slot and saved["year"] == year and saved["picks"]:
            answer = input(f"Carry on after pick {len(saved['picks'])}? (y/n) ")
            if answer.strip().lower().startswith("y"):
                picks = [row_of.get(pid, NOBODY) for pid in saved["picks"]]

    def save() -> None:
        ids = [NOBODY if i == NOBODY else int(players.at[i, "player_id"]) for i in picks]
        SAVE_PATH.write_text(json.dumps({"slot": slot, "year": year, "picks": ids}))

    print(f"{year} draft from slot {slot}. Your picks: {all_my_picks}")
    advised_at = None
    while len(picks) < ROUNDS * TEAMS:
        pick = len(picks) + 1
        if pick in all_my_picks and pick != advised_at:
            if pick in my_picks:
                show_advice(simulator, picks, my_picks)
            else:
                print("\n>>> TAKE a defense or kicker, whichever you still need")
            advised_at = pick
        who = "YOUR PICK" if pick in all_my_picks else "picked"
        try:
            text = input(f"#{pick} {who}: ").strip()
        except EOFError:
            text = "quit"
        if text.lower() == "quit":
            return
        if text.lower() == "undo":
            if picks:
                picks.pop()
            advised_at = None
        elif text.lower() in {"k", "?"}:
            picks.append(NOBODY)
        elif text:
            found = find_player(text, players, set(picks))
            if found is None:
                continue
            picks.append(found)
        save()
    print("Draft done.")


if __name__ == "__main__":
    if len(sys.argv) < 2 or not 1 <= int(sys.argv[1]) <= TEAMS:
        sys.exit(f"Say which slot you draft from, 1-{TEAMS}: uv run scripts/draft_day.py 7")
    main(int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else None)
