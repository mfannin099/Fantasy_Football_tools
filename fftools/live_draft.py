"""Reading a draft's picks while it's running: from ESPN, or from a pasted list."""

import os
import re
import unicodedata

import pandas as pd
import requests
from dotenv import load_dotenv

from fftools.adp_projections import name_key
from fftools.draft import snake_picks

ESPN_URL = (
    "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{year}"
    "/segments/0/leagues/{league_id}"
)
NOT_PICKED = {None, 0, -1}  # defenses have ids below -16000, so not just "negative"


def find_players(search: str, players: pd.DataFrame) -> pd.DataFrame:
    """Players with a name part starting with each word typed.

    Capitals, accents and punctuation don't matter: "jamarr", "ja'marr" and "chase"
    all find Ja'Marr Chase. Typos find nobody, so a search can't mark the wrong man.
    """
    typed = _words(search)
    if not typed:
        return players.iloc[0:0]
    return players[
        [
            all(any(part.startswith(word) for part in _words(name)) for word in typed)
            for name in players["player"]
        ]
    ]


def _words(name: str) -> set[str]:
    """The name's words in plain letters. "Amon-Ra" gives amonra, amon and ra."""
    plain = unicodedata.normalize("NFKD", name).lower()
    parts = {*plain.split(), *re.split(r"[\s-]+", plain)}
    return {re.sub(r"[^a-z0-9]", "", part) for part in parts} - {""}


def espn_picks(year: int, league_id: str = "") -> list[tuple[int, int]]:
    """(team id, player id) for each pick made so far, in order.

    espn-api only gives picks once a draft has finished, so this asks ESPN
    itself. A blank `league_id` means our league.
    """
    load_dotenv()
    response = requests.get(
        ESPN_URL.format(
            year=year, league_id=int(league_id or os.environ["ESPN_LEAGUE_ID"])
        ),
        params={"view": "mDraftDetail"},
        cookies={"espn_s2": os.environ["ESPN_S2"], "SWID": os.environ["ESPN_SWID"]},
        timeout=8,
    )
    response.raise_for_status()
    picks = response.json().get("draftDetail", {}).get("picks", [])
    picks = sorted(picks, key=lambda pick: pick["overallPickNumber"])
    return [
        (pick["teamId"], pick["playerId"])
        for pick in picks
        if pick.get("playerId") not in NOT_PICKED
    ]


def marks_from_espn(
    picks: list[tuple[int, int]], players: pd.DataFrame, slot: int
) -> dict:
    """The page's marks for these picks. Your team is the one that picked at `slot`."""
    labels = players.dropna(subset=["player_id"])
    labels = dict(zip(labels["player_id"].astype(int), labels["label"]))
    you = picks[slot - 1][0] if len(picks) >= slot else None
    return _marks([(labels.get(player), team == you) for team, player in picks])


def marks_from_list(
    text: str, players: pd.DataFrame, slot: int
) -> tuple[dict, list[str]]:
    """The page's marks for a pasted list, one pick per line from pick 1.

    A line can hold more than the name, such as his team. Also returns the lines
    that match nobody on the board: kickers, defenses and typos.
    """
    keys = [
        (name_key(name), label) for name, label in players[["player", "label"]].values
    ]
    yours = set(snake_picks(slot))
    picks, unknown, used = [], [], set()
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for number, line in enumerate(lines, start=1):
        letters = re.sub(r"[^a-z]", "", line.lower())
        found = [
            (len(key), label)
            for key, label in keys
            if label not in used and (key in letters or key == name_key(line))
        ]
        label = max(found)[1] if found else None
        if label:
            used.add(label)
        else:
            unknown.append(line)
        picks.append((label, number in yours))
    return _marks(picks), unknown


def _marks(picks: list[tuple[str | None, bool]]) -> dict:
    """Sort (label, is it yours) pairs into the page's three kinds of mark."""
    return {
        "mine": [label for label, yours in picks if label and yours],
        "taken": [label for label, yours in picks if label and not yours],
        "other": sum(label is None for label, _ in picks),
    }
