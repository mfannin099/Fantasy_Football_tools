"""What was known about players before each draft, and how they then did.

Two public sources, neither needing a login:
  - Fantasy Football Calculator: average draft position (ADP) in 12-team PPR
    mock drafts from the days before each season. https://fantasyfootballcalculator.com
  - ESPN's standard PPR game: season projections and weekly points since 2018.
    For QB, RB, WR and TE it scores the same way our league does.
"""

import json
import re

import pandas as pd
import requests

FIRST_SEASON = 2018  # ESPN's public game data starts here
ADP_URL = "https://fantasyfootballcalculator.com/api/v1/adp/ppr"
ESPN_URL = (
    "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{year}"
    "/segments/0/leaguedefaults/3"
)
ESPN_POSITIONS = {1: "QB", 2: "RB", 3: "WR", 4: "TE", 5: "K", 16: "D/ST"}
ADP_POSITIONS = {"PK": "K", "DEF": "D/ST"}

# The two sites call some players different things.
SAME_PLAYER = {
    "hollywoodbrown": "marquisebrown",
    "chigokonkwo": "chigoziemokonkwo",
    "gabedavis": "gabrieldavis",
    "joshpalmer": "joshuapalmer",
    "mitchtrubisky": "mitchelltrubisky",
    "robbiechosen": "robbieanderson",
    "robbyanderson": "robbieanderson",
    "williamfuller": "willfuller",
    "kennygainwell": "kennethgainwell",
}


def name_key(name: str, position: str) -> str:
    """A spelling-proof key: 'Odell Beckham Jr.' and 'Odell Beckham' match."""
    if position == "D/ST":  # 'Denver Defense' vs. 'Broncos D/ST': not needed
        return name.lower()
    words = re.sub(r"[^a-z ]", "", name.lower()).split()
    while len(words) > 2 and words[-1] in {"jr", "sr", "ii", "iii", "iv", "v"}:
        words.pop()
    key = "".join(words)
    return SAME_PLAYER.get(key, key)


def last_week(year: int) -> int:
    """The last week of a normal fantasy season (the NFL added a week in 2021)."""
    return 17 if year >= 2021 else 16


def fetch_adp(year: int) -> pd.DataFrame:
    """Empty if this season's ADP isn't out yet."""
    response = requests.get(ADP_URL, params={"teams": 12, "year": year}, timeout=30)
    if response.status_code == 400:  # how the site answers for a future season
        return pd.DataFrame()
    response.raise_for_status()
    players = pd.DataFrame(response.json().get("players", []))
    if players.empty:
        return players
    players["position"] = players["position"].replace(ADP_POSITIONS)
    players["key"] = [name_key(*p) for p in zip(players["name"], players["position"])]
    return players[["key", "name", "position", "adp"]]


def fetch_espn(year: int) -> pd.DataFrame:
    """Every player's projection, ESPN rank and points for one season.

    Empty if ESPN hasn't opened the season yet.
    """
    player_filter = {
        "players": {
            "limit": 2500,
            "sortPercOwned": {"sortPriority": 1, "sortAsc": False},
        }
    }
    response = requests.get(
        ESPN_URL.format(year=year),
        params={"view": "kona_player_info", "scoringPeriodId": 0},
        headers={"x-fantasy-filter": json.dumps(player_filter)},
        timeout=60,
    )
    if response.status_code == 404:
        return pd.DataFrame()
    response.raise_for_status()
    rows = []
    for entry in response.json()["players"]:
        player = entry["player"]
        position = ESPN_POSITIONS.get(player["defaultPositionId"])
        if position is None:
            continue
        projection, total, late, weeks = None, 0.0, 0.0, 0
        for stats in player.get("stats", []):
            if stats["seasonId"] != year:
                continue
            kind = (stats["statSourceId"], stats["statSplitTypeId"])
            points = stats.get("appliedTotal", 0.0)
            if kind == (1, 0):
                projection = points
            elif kind == (0, 0):
                total = points
            elif kind == (0, 1):
                weeks = max(weeks, stats["scoringPeriodId"])
                if stats["scoringPeriodId"] > last_week(year):
                    late += points
        ranks = player.get("draftRanksByRankType", {})
        rows.append(
            {
                "player_id": player["id"],
                "player": player["fullName"],
                "position": position,
                "projection": projection,
                "espn_rank": ranks.get("PPR", {}).get("rank"),
                "points": round(total - late, 2),
                "last_week_played": weeks,
            }
        )
    players = pd.DataFrame(rows)
    players["key"] = [name_key(*p) for p in zip(players["player"], players["position"])]
    return players


def season_market(year: int) -> pd.DataFrame:
    """One row per QB, RB, WR and TE: ADP, projection, ESPN rank and points.

    Kickers and defenses are left out: the plan is always to take them last.
    Empty if the season isn't open yet.
    """
    espn = fetch_espn(year)
    if espn.empty:
        return espn
    espn = espn[espn["position"].isin(["QB", "RB", "WR", "TE"])]
    # Two players can share a name; the better-scoring one is who got drafted.
    espn = espn.sort_values("points", ascending=False).drop_duplicates(
        ["key", "position"]
    )
    adp = fetch_adp(year)
    if adp.empty:
        espn["adp"] = None
    else:
        adp = adp[adp["position"].isin(["QB", "RB", "WR", "TE"])]
        espn = espn.merge(adp, on=["key", "position"], how="outer")
        espn["player"] = espn["player"].fillna(espn["name"])
        espn = espn.drop(columns="name")
    espn.insert(0, "season", year)
    return espn.sort_values("adp").reset_index(drop=True)
