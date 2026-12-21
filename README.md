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

| Step | What it does | Saves | Time |
|---|---|---|---|
| 1. `1_get_data.py` | Downloads every draft, every player's points, ADP and projections | `data/league_drafts.csv`, `data/league_player_points.csv`, `data/adp_and_projections.csv` | under a minute |
| 2. `2_get_standings.py` | Downloads every season's standings. Nothing reads them yet: they're kept apart, to join in later | `data/league_standings.csv` | a few seconds |
| 3. `3_analyze_drafts.py` | Grades each draft and finds the optimal ones, from step 1's files | `output/draft_grades.csv`, `output/draft_picks.csv` | a few seconds |

`data/` holds the downloads: `league_*` files come from our ESPN league,
`adp_and_projections.csv` from public sites. `output/` holds the results to
open:

| File | One row per | What's in it |
|---|---|---|
| `output/draft_picks.csv` | pick | Each real pick, with the optimal pick for that spot on the row below: year, team, player, ADP, projected and actual points |
| `output/draft_grades.csv` | team and year | Grades, and lineup points compared with the optimal draft |
| `data/league_standings.csv` | team and year | Wins, losses, ties, points for and against (regular season), regular-season place, playoffs, and final place (1 = champion; blank until the season is over) |

[docs/draft-grades.md](docs/draft-grades.md) explains every column and how the
grades work. To join files, use `season` and `owner`: team names change.

**When to rerun:** steps 1 and 3 right before each draft, because ESPN
overwrites its preseason projections once games start. All three after the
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

The cookies work like a password, so never share or commit `.env`. If ESPN says
access is denied, they've probably expired: copy fresh ones.

## Layout

| File | What it does |
|---|---|
| `scripts/` | The three steps above, numbered in the order to run them |
| `fftools/league_data.py` | Our league's drafts, player points and standings (step 1 and 2) |
| `fftools/adp_projections.py` | ADP and projections from public sites, matched to ESPN's players (step 1) |
| `fftools/lineup.py` | League rules, best lineup, and what a player is worth. Edit this if the rules change |
| `fftools/grades.py` | Draft grades (step 3) |
| `fftools/optimal.py` | Optimal drafts (step 3) |
| `fftools/paths.py` | Every file's name and folder |

`data/` (raw downloads) and `output/` contain league members' names, so they're
gitignored and must never be committed. Use Matt's name in any example.

ADP comes from [Fantasy Football Calculator](https://fantasyfootballcalculator.com).
