"""What was known about players before each draft, and how they then did.

Three public sources, none needing a login:
  - Fantasy Football Calculator: average draft position (ADP) in 12-team PPR
    mock drafts from around the start of each season. https://fantasyfootballcalculator.com
  - ESPN's standard PPR game: season projections and weekly points since 2018.
    For QB, RB, WR and TE it scores the same way our league does.
  - Sleeper: RotoWire's PPR season projections, to stand in for ESPN's when those
    were overwritten, and early ADP for a coming season the first two don't have yet.
"""

import json
import re
from functools import cache

import numpy as np
import pandas as pd
import requests
from espn_api.football.constant import PRO_TEAM_MAP

FIRST_SEASON = 2018  # ESPN's public game data starts here
ADP_URL = "https://fantasyfootballcalculator.com/api/v1/adp/ppr"
ESPN_URL = (
    "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{year}"
    "/segments/0/leaguedefaults/3"
)
SLEEPER_URL = "https://api.sleeper.app/projections/nfl/{year}"
# Sleeper's older projections were updated during the season: past what ADP says,
# they match the results far better than ESPN's preseason ones (correlations of 0.5
# to 0.6 in 2022-2024, against 0.1 to 0.2). From 2025 on they don't.
FIRST_ROTOWIRE_SEASON = 2025
ESPN_POSITIONS = {1: "QB", 2: "RB", 3: "WR", 4: "TE", 5: "K", 16: "D/ST"}
ADP_POSITIONS = {"PK": "K", "DEF": "D/ST"}
# Sleeper lists a fullback, and a two-way player, by his other position.
SLEEPER_POSITIONS = {"DEF": "D/ST", "FB": "RB", "DB": "WR"}
EARLY_ADP_PLAYERS = 200  # about as many as Fantasy Football Calculator lists...
EARLY_ADP_KICKERS = 20  # ...plus enough kickers and defenses for every team
NFLVERSE_TEAMS = {"LAR": "LA", "JAC": "JAX", "WSH": "WAS"}  # where they differ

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

# A defense's ESPN id is this minus its NFL team's number.
DEFENSE_ID = -16000


def name_key(name: str) -> str:
    """A spelling-proof key: 'Odell Beckham Jr.' and 'Odell Beckham' match."""
    words = re.sub(r"[^a-z ]", "", name.lower()).split()
    while len(words) > 2 and words[-1] in {"jr", "sr", "ii", "iii", "iv", "v"}:
        words.pop()
    key = "".join(words)
    return SAME_PLAYER.get(key, key)


def defense_key(team: str) -> str:
    """Defenses go by team: one site says 'Denver Defense', ESPN 'Broncos D/ST'."""
    team = team.lower()
    return {"was": "wsh"}.get(team, team)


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
    players["key"] = [
        defense_key(team) if position == "D/ST" else name_key(name)
        for name, position, team in zip(
            players["name"], players["position"], players["team"]
        )
    ]
    # His team today, even for an old season, so only the newest one can use it.
    players["nfl_team"] = players["team"].replace(NFLVERSE_TEAMS)
    return players[["key", "name", "position", "adp", "nfl_team"]]


def fetch_early_adp(year: int) -> pd.DataFrame:
    """Sleeper's PPR ADP, out months before Fantasy Football Calculator's.

    Has the same columns as fetch_adp. For 2026 the two ranked players much alike
    (a correlation of 0.94). Empty if Sleeper has none either.
    """
    response = requests.get(
        SLEEPER_URL.format(year=year),
        params={
            "season_type": "regular",
            "position[]": ["QB", "RB", "WR", "TE", "K", "DEF"],
        },
        timeout=60,
    )
    response.raise_for_status()
    rows = []
    for row in response.json():
        adp = row["stats"].get("adp_ppr")
        if not adp or adp >= 999:  # 999 means nobody drafts him
            continue
        player, team = row["player"], row["team"] or ""
        position = SLEEPER_POSITIONS.get(player["position"], player["position"])
        name = f"{player['first_name']} {player['last_name']}"
        rows.append(
            {
                "key": defense_key(team) if position == "D/ST" else name_key(name),
                "name": name,
                "position": position,
                "adp": adp,
                "nfl_team": NFLVERSE_TEAMS.get(team, team),
            }
        )
    players = pd.DataFrame(rows, columns=["key", "name", "position", "adp", "nfl_team"])
    players = players.sort_values("adp").drop_duplicates(["key", "position"])
    last = players["position"].isin(["K", "D/ST"])
    spare = last & (players.groupby("position").cumcount() < EARLY_ADP_KICKERS)
    return players[(np.arange(len(players)) < EARLY_ADP_PLAYERS) | spare]


@cache
def _espn_players(year: int) -> list[dict]:
    """ESPN's entry for every player. Empty if it hasn't opened the season yet."""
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
        return []
    response.raise_for_status()
    return [
        entry["player"]
        for entry in response.json()["players"]
        if entry["player"]["defaultPositionId"] in ESPN_POSITIONS
    ]


def weekly_points(year: int) -> pd.DataFrame:
    """One row per player per week: points, and ESPN's projection before the game.

    A week he didn't play and wasn't expected to is left out.
    """
    rows = {}
    for player in _espn_players(year):
        for stats in player.get("stats", []):
            if stats["seasonId"] != year or stats["statSplitTypeId"] != 1:
                continue
            if stats["scoringPeriodId"] < 1:  # some seasons have an empty week 0
                continue
            row = rows.setdefault((player["id"], stats["scoringPeriodId"]), {})
            kind = "projected" if stats["statSourceId"] == 1 else "points"
            row[kind] = stats.get("appliedTotal", 0.0)
            row["position"] = ESPN_POSITIONS[player["defaultPositionId"]]
    weeks = pd.DataFrame(
        [
            {"season": year, "week": week, "player_id": player_id, **row}
            for (player_id, week), row in rows.items()
        ],
        columns=["season", "week", "player_id", "position", "projected", "points"],
    ).fillna({"projected": 0.0, "points": 0.0})
    weeks = weeks[weeks["projected"].ne(0) | weeks["points"].ne(0)]
    return weeks.round(2).sort_values(["week", "player_id"])


def fetch_espn(year: int) -> pd.DataFrame:
    """Every player's projected and actual points for one season.

    Empty if ESPN hasn't opened the season yet.
    """
    rows = []
    for player in _espn_players(year):
        position = ESPN_POSITIONS[player["defaultPositionId"]]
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
        if position == "D/ST":
            key = defense_key(PRO_TEAM_MAP[DEFENSE_ID - player["id"]])
        else:
            key = name_key(player["fullName"])
        rows.append(
            {
                "player_id": player["id"],
                "player": player["fullName"],
                "position": position,
                "projected_points": projection,
                "actual_points": round(total - late, 2),
                "weeks": weeks,
                "key": key,
            }
        )
    return pd.DataFrame(rows)


def fetch_rotowire(year: int) -> pd.DataFrame:
    """RotoWire's projected points for the season, from Sleeper."""
    response = requests.get(
        SLEEPER_URL.format(year=year),
        params={"season_type": "regular", "position[]": ["QB", "RB", "WR", "TE"]},
        timeout=60,
    )
    response.raise_for_status()
    rows = [
        {
            "key": name_key(
                f"{row['player']['first_name']} {row['player']['last_name']}"
            ),
            "position": row["player"]["position"],
            "rotowire_points": row["stats"]["pts_ppr"],
        }
        for row in response.json()
        if row["stats"].get("pts_ppr")
    ]
    players = pd.DataFrame(rows, columns=["key", "position", "rotowire_points"])
    return players.sort_values("rotowire_points", ascending=False).drop_duplicates(
        ["key", "position"]
    )


def usable_projections(season: pd.DataFrame) -> bool:
    """False once ESPN has overwritten a season's preseason projections.

    During the season they shrink to "points still to come", and for 2023 they
    were never restored. Real ones average over 200 for early picks.
    """
    early = season[season["adp"] <= 100]
    return bool(early["projected_points"].mean() > 150)


def season_adp_projections(
    year: int, saved: pd.DataFrame | None = None
) -> pd.DataFrame:
    """One row per player: ADP, projected points and actual points.

    Empty if nobody has ADP for the season yet. A coming season can come before
    ESPN opens it: then the players are last season's, with nothing projected. If ESPN has overwritten its preseason
    projections, the ones in `saved` (an earlier copy of this table) are used,
    and if there are none they're left blank. RotoWire's are likewise kept from
    `saved` once games have started, so a later update can't change them.
    """
    espn = fetch_espn(year)
    adp, source = fetch_adp(year), "Fantasy Football Calculator"
    if adp.empty:
        adp, source = fetch_early_adp(year), "Sleeper"
    if adp.empty:
        return pd.DataFrame()
    unopened = espn.empty
    if unopened:
        espn = fetch_espn(year - 1)
    # Two players can share a name; the better-scoring one is who got drafted.
    espn = espn.sort_values("actual_points", ascending=False).drop_duplicates(
        ["key", "position"]
    )
    if unopened:
        espn = espn.assign(projected_points=np.nan, actual_points=0.0, weeks=0)
    season = espn.merge(adp, on=["key", "position"], how="outer")
    season["adp_source"] = source
    season["player"] = season["player"].fillna(season["name"])
    # The rank, not the ADP itself, is what compares with a pick number: ADPs are
    # averages, so they bunch up, and nobody's is exactly 1. Ties share a rank.
    season["adp_rank"] = season["adp"].rank(method="min")
    before = pd.DataFrame(columns=["projected_points", "rotowire_points"])
    if saved is not None:
        rows = saved[(saved["season"] == year) & saved["player_id"].notna()]
        before = rows.set_index("player_id").reindex(columns=before.columns)
    if not usable_projections(season):
        season["projected_points"] = season["player_id"].map(before["projected_points"])
    started = season["actual_points"].fillna(0).ne(0).any()
    if started and before["rotowire_points"].notna().any():
        season["rotowire_points"] = season["player_id"].map(before["rotowire_points"])
    elif year >= FIRST_ROTOWIRE_SEASON:
        season = season.merge(fetch_rotowire(year), on=["key", "position"], how="left")
    else:
        season["rotowire_points"] = float("nan")
    season.insert(0, "season", year)
    season["season_over"] = season["weeks"].max() > last_week(year)
    return season.drop(columns=["key", "name", "weeks"]).sort_values(
        ["adp", "player_id"]
    )
