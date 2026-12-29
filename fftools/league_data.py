"""Connecting to the ESPN league and shaping its data into DataFrames."""

import os
from functools import cache

import pandas as pd
from dotenv import load_dotenv
from espn_api.football import League

NOT_STARTING = {20: "bench", 21: "injured reserve"}  # ESPN's numbers for the slots
PICKUPS = {"WAIVER": "waivers", "FREEAGENT": "free agent"}


def connect(year: int | None = None) -> League:
    """Connect to the league for `year`, defaulting to ESPN_SEASON_YEAR.

    Each ESPN season is a separate League object, so past seasons
    (draft, rosters, standings) need their own connection.
    """
    load_dotenv()
    return League(
        league_id=int(os.environ["ESPN_LEAGUE_ID"]),
        year=year or int(os.environ["ESPN_SEASON_YEAR"]),
        espn_s2=os.environ["ESPN_S2"],
        swid=os.environ["ESPN_SWID"],
    )


@cache
def owner_aliases() -> dict[str, str]:
    """Owners who share one team, from OWNER_ALIASES in .env.

    The format is "Name To Replace=Name To Keep", with more pairs separated by
    ";". Names are kept out of the code because the repo is public.
    """
    aliases = {}
    for pair in os.environ.get("OWNER_ALIASES", "").split(";"):
        if "=" in pair:
            replace, keep = (" ".join(name.split()) for name in pair.split("=", 1))
            aliases[replace.lower()] = keep
    return aliases


def owner_name(team) -> str | None:
    """'First Last' of the team's primary owner, or None if unknown.

    Owners listed in OWNER_ALIASES come back as the owner they share a team
    with, so a team keeps one owner across seasons.
    """
    if not team or not team.owners:
        return None
    owner = team.owners[0]
    name = f"{owner.get('firstName', '')} {owner.get('lastName', '')}"
    name = " ".join(name.split()) or owner.get("displayName")
    return owner_aliases().get(name.lower(), name)


def fantasy_season_points(player, league: League) -> float:
    """A player's points in the weeks our league actually played.

    ESPN's total_points covers the whole NFL season, but since 2023 the league
    has ended in week 17, so week 18 shouldn't count. We subtract the late
    weeks rather than add up the earlier ones because ESPN sometimes leaves a
    week out for players traded mid-season; the total is still right.
    """
    late = sum(
        stats.get("points", 0)
        for week, stats in player.stats.items()
        if week > league.finalScoringPeriod
    )
    return round(player.total_points - late, 2)


def player_points_df(league: League) -> pd.DataFrame:
    """Season points for every NFL player ESPN has a card for that year,
    including players nobody in the league drafted."""
    # player_map is two-way (id -> name and name -> id); keep just the ids.
    ids = [key for key in league.player_map if isinstance(key, int)]
    rows = {}
    for start in range(0, len(ids), 500):
        players = league.player_info(playerId=ids[start : start + 500])
        if not isinstance(players, list):  # ESPN gives a lone player on his own
            players = [players] if players else []
        for player in players:
            rows[player.playerId] = {
                "season": league.year,
                "player_id": player.playerId,
                "player": player.name,
                "position": player.position,
                "actual_points": fantasy_season_points(player, league),
            }
    return pd.DataFrame(rows.values())


def season_draft_df(league: League, players: pd.DataFrame) -> pd.DataFrame:
    """One row per pick in the league's draft that season. `players` is that
    season's player_points_df, for their positions and points."""
    team_count = league.settings.team_count
    picks = pd.DataFrame(
        [
            {
                "season": league.year,
                "round": pick.round_num,
                "overall_pick": (pick.round_num - 1) * team_count + pick.round_pick,
                "owner": owner_name(pick.team),
                "team_name": pick.team.team_name,
                "player_id": pick.playerId,
                "player": pick.playerName,
            }
            for pick in league.draft
        ]
    )
    details = players[["player_id", "position", "actual_points"]]
    return picks.merge(details, on="player_id", how="left")


def standings_df(league: League) -> pd.DataFrame:
    """One row per team: its regular-season record and where it finished.

    Join it to the drafts on season and owner, as team names change.
    final_place stays blank until ESPN has a final result for every team.
    """
    teams = league.teams
    over = all(team.final_standing for team in teams)
    in_playoffs = playoff_teams(league)
    return pd.DataFrame(
        [
            {
                "season": league.year,
                "season_over": over,
                "owner": owner_name(team),
                "team_name": team.team_name,
                "wins": team.wins,
                "losses": team.losses,
                "ties": team.ties,
                "points_for": round(team.points_for, 2),
                "points_against": team.points_against,
                "regular_season_place": team.standing,
                "made_playoffs": team.team_id in in_playoffs,
                "final_place": team.final_standing if over else None,
            }
            for team in teams
        ]
    ).sort_values("regular_season_place")


def _bracket(league: League, week: int) -> dict[int, str]:
    """Team id -> "playoffs" or "consolation" for one playoff week."""
    games = {}
    for box in league.box_scores(week):
        game = "playoffs" if box.matchup_type == "WINNERS_BRACKET" else "consolation"
        for team in (box.home_team, box.away_team):
            if hasattr(team, "team_id"):  # the empty side of a bye is 0
                games[team.team_id] = game
    return games


def playoff_teams(league: League) -> set[int]:
    """Ids of the teams in the winners' bracket.

    Taken from the bracket itself, not ESPN's seed: the seed has once put a
    team in 6th that really played in the consolation games. Before the
    playoffs start, the top seeds stand in.
    """
    first = league.settings.reg_season_count + 1
    if league.currentMatchupPeriod < first:
        cut = league.settings.playoff_team_count
        return {team.team_id for team in league.teams if team.standing <= cut}
    bracket = _bracket(league, first)
    return {team_id for team_id, game in bracket.items() if game == "playoffs"}


def matchups_df(league: League) -> pd.DataFrame:
    """One row per team per week played: its score, its opponent's and the
    result. `game` says whether the week was regular season, playoffs or
    consolation. A week still being played is left out."""
    regular = league.settings.reg_season_count
    by_id = {team.team_id: team for team in league.teams}
    weeks = len(league.teams[0].schedule)
    brackets = {
        week: _bracket(league, week)
        for week in range(regular + 1, weeks + 1)
        if week <= league.currentMatchupPeriod
    }
    rows = []
    for team in league.teams:
        games = zip(team.schedule, team.scores, team.outcomes, strict=True)
        for week, (opponent, points, outcome) in enumerate(games, start=1):
            bye = opponent.team_id == team.team_id
            if outcome == "U" and not (bye and week in brackets):
                continue
            rows.append(
                {
                    "season": league.year,
                    "week": week,
                    "game": (
                        "regular" if week <= regular else brackets[week][team.team_id]
                    ),
                    "owner": owner_name(team),
                    "team_name": team.team_name,
                    "points": None if bye else points,
                    "opponent": None if bye else owner_name(opponent),
                    "opponent_points": (
                        None if bye else by_id[opponent.team_id].scores[week - 1]
                    ),
                    "result": "bye" if bye else outcome,
                }
            )
    if not rows:  # the season hasn't started
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values(["week", "game", "owner"])


def weekly_rosters_df(league: League) -> pd.DataFrame:
    """One row per player per team per regular-season week played: who had him, and
    the lineup slot he was in when the week ended."""
    owners = {team.team_id: owner_name(team) for team in league.teams}
    rows = []
    for week in _regular_weeks(league):
        data = league.espn_request.league_get(
            params={"view": ["mMatchup", "mMatchupScore"], "scoringPeriodId": week}
        )
        for game in data["schedule"]:
            for side in ("home", "away"):
                team = game.get(side, {})
                roster = team.get("rosterForCurrentScoringPeriod", {})
                for entry in roster.get("entries", []):
                    slot = entry["lineupSlotId"]
                    player = entry["playerPoolEntry"]
                    rows.append(
                        {
                            "season": league.year,
                            "week": week,
                            "owner": owners[team["teamId"]],
                            "player_id": entry["playerId"],
                            "player": player["player"]["fullName"],
                            "slot": NOT_STARTING.get(slot, "starter"),
                            "points": round(player.get("appliedStatTotal", 0), 2),
                        }
                    )
    return pd.DataFrame(rows)


def transactions_df(league: League) -> pd.DataFrame:
    """One row per player added or dropped, off waivers or as a free agent.

    Trades are left out: ESPN often lists them without the players.
    """
    owners = {team.team_id: owner_name(team) for team in league.teams}
    rows = []
    for week in _regular_weeks(league):
        data = league.espn_request.league_get(
            params={"view": "mTransactions2", "scoringPeriodId": week}
        )
        for move in data.get("transactions", []):
            # Some have no status, all of them trades.
            if move.get("status") != "EXECUTED" or move["type"] not in PICKUPS:
                continue
            for item in move.get("items", []):
                rows.append(
                    {
                        "season": league.year,
                        "week": week,
                        "owner": owners[move["teamId"]],
                        "move": item["type"].lower(),
                        "how": PICKUPS[move["type"]],
                        "player_id": item["playerId"],
                    }
                )
    return pd.DataFrame(rows)


def _regular_weeks(league: League) -> range:
    """The regular-season weeks so far, the one under way included."""
    last = min(league.settings.reg_season_count, league.currentMatchupPeriod)
    return range(1, last + 1)
