# Fantasy_Football_tools

Grades every draft our league has had on ESPN (2022 on), works out what the best
possible draft would have been, and saves both as CSVs to analyze.

The league: 12 teams, full PPR, redraft. Starters are QB, 2 RB, 2 WR, TE, FLEX,
D/ST and K.

## Run it

Run the steps in order. Each one ends by naming the next.

```bash
uv run scripts/1_get_data.py
```

```bash
uv run scripts/2_get_standings.py
```

```bash
uv run scripts/3_analyze_drafts.py
```

```bash
uv run scripts/4_league_tendencies.py
```

| Step | What it does | Saves | Time |
|---|---|---|---|
| 1. `1_get_data.py` | Downloads every draft, every player's points, ADP and projections | `data/1_league_drafts.csv`, `data/1_league_player_points.csv`, `data/1_adp_and_projections.csv` | under a minute |
| 2. `2_get_standings.py` | Downloads every season's standings | `data/2_league_standings.csv` | a few seconds |
| 3. `3_analyze_drafts.py` | Grades each draft and finds the optimal ones | `output/3_draft_grades.csv`, `output/3_draft_picks.csv` | a few seconds |
| 4. `4_league_tendencies.py` | How the league drafts, which strategies each team used, and each owner's habits | `output/4_league_by_round.csv`, `output/4_team_drafts.csv`, `output/4_owner_profiles.csv` | a few seconds |

Every file starts with the number of the step that makes it.

`data/` holds the downloads: `*_league_*` files come from our ESPN league,
`1_adp_and_projections.csv` from public sites. `output/` holds the results to
open:

| File | One row per | What's in it |
|---|---|---|
| `output/3_draft_picks.csv` | pick | Each real pick, with the optimal pick for that spot on the row below: year, team, player, ADP, projected and actual points |
| `output/3_draft_grades.csv` | team and year | Grades, and lineup points compared with the optimal draft |
| `output/4_league_by_round.csv` | round and position | How often each position goes in each round, and how far from ADP |
| `output/4_team_drafts.csv` | team and year | Opening picks, strategies (Zero RB, Late QB...), when each position was first taken, and results |
| `output/4_owner_profiles.csv` | owner with 2+ seasons | Habits, results, and a one-line summary |
| `data/2_league_standings.csv` | team and year | Wins, losses, ties, points for and against (regular season), regular-season place, playoffs, and final place (1 = champion; blank until the season is over) |

The [data dictionary](docs/data-dictionary.md) describes every column of every
file. [docs/draft-grades.md](docs/draft-grades.md) explains how the grades work,
and [docs/league-tendencies.md](docs/league-tendencies.md) the strategy rules
and owner summaries. To join files, use `season` and `owner`: team names change.

**When to rerun:** steps 1 and 3 right before each draft, because ESPN
overwrites its preseason projections once games start. All four after the
playoffs end, for final results.

## Setup

1. Install with [uv](https://docs.astral.sh/uv/):

   ```bash
   uv sync
   ```

2. Create your settings file, then fill it in:

   ```bash
   cp .env.example .env
   ```

   | Setting | Where to find it |
   |---|---|
   | `ESPN_LEAGUE_ID` | The number after `leagueId=` in your league's web address |
   | `ESPN_SEASON_YEAR` | The newest season your league has on ESPN. Earlier ones are found automatically |
   | `ESPN_S2`, `ESPN_SWID` | Log in to ESPN in a browser, open its developer tools, and find the cookies for `espn.com` named `espn_s2` and `SWID`. Keep the curly brackets on `SWID` |
   | `OWNER_ALIASES` | Optional. Owners who share one team, written `Name To Replace=Name To Keep` (more pairs separated by `;`). They count as one owner in every file. Kept in `.env` so other members' names stay off GitHub |

The cookies work like a password, so never share or commit `.env`. If ESPN says
access is denied, they've probably expired: copy fresh ones.

## Layout

| File | What it does |
|---|---|
| `scripts/` | The four steps above, numbered in the order to run them |
| `fftools/league_data.py` | Our league's drafts, player points and standings (step 1 and 2) |
| `fftools/adp_projections.py` | ADP and projections from public sites, matched to ESPN's players (step 1) |
| `fftools/lineup.py` | League rules, best lineup, and what a player is worth. Edit this if the rules change |
| `fftools/grades.py` | Draft grades (step 3) |
| `fftools/optimal.py` | Optimal drafts (step 3) |
| `fftools/tendencies.py` | Draft strategies and owner habits (step 4) |
| `fftools/paths.py` | Every file's name and folder |

`data/` (raw downloads) and `output/` contain league members' names, so they're
gitignored and must never be committed. Use Matt's name in any example.

ADP comes from [Fantasy Football Calculator](https://fantasyfootballcalculator.com).
