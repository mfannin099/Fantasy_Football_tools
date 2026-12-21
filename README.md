# Fantasy_Football_tools

Grades every draft our league has had on ESPN (2022 on), works out what the best
possible draft would have been, and saves both as CSVs to analyze.

The league: 12 teams, full PPR, redraft. Starters are QB, 2 RB, 2 WR, TE, FLEX,
D/ST and K.

## Run it

```bash
uv run scripts/get_data.py
```

```bash
uv run scripts/analyze_drafts.py
```

| Step | What it does | Time |
|---|---|---|
| 1. `get_data.py` | Downloads every draft from ESPN, every player's points, ADP and projections | under a minute |
| 2. `analyze_drafts.py` | Grades each draft, finds the optimal ones, saves the CSVs | a few seconds |

Then open:

| File | One row per | What's in it |
|---|---|---|
| `output/draft_picks.csv` | pick | Actual **and** optimal drafts: year, team, player, ADP, projected and actual points |
| `output/draft_grades.csv` | team and year | Grades, and lineup points compared with the optimal draft |

[docs/draft-grades.md](docs/draft-grades.md) explains every column and how the
grades work.

**When to rerun both:** right before each draft, because ESPN overwrites its
preseason projections once games start, and after week 17, for final results.

### Standings

Kept apart from the draft analysis, to join in later:

```bash
uv run scripts/get_standings.py
```

It saves `data/standings.csv`, one row per team and year: `wins`, `losses`,
`ties`, `points_for` and `points_against` (regular season),
`regular_season_place`, `made_playoffs` and `final_place` (1 = champion; blank
until the season is over). Join it to the drafts on `season` and `owner`,
because team names change. Rerun it once the playoffs end.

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
| `scripts/` | The commands above |
| `fftools/espn.py` | Our league's drafts, player points and standings |
| `fftools/market.py` | ADP and projections, matched to ESPN's players |
| `fftools/lineup.py` | League rules, best lineup, and what a player is worth. Edit this if the rules change |
| `fftools/grades.py` | Draft grades |
| `fftools/optimal.py` | Optimal drafts |
| `fftools/storage.py` | Where files are saved |

`data/` (raw downloads) and `output/` contain league members' names, so they're
gitignored and must never be committed. Use Matt's name in any example.

ADP comes from [Fantasy Football Calculator](https://fantasyfootballcalculator.com).
