# Fantasy_Football_tools

Grades every draft our league has had on ESPN (2022 on), works out what the best
possible draft would have been, tests what in a draft goes with winning, flags
the round 1-3 picks most likely to bust, and builds a draft board for planning
the next draft.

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

```bash
uv run scripts/5_winning_analysis.py
```

```bash
uv run scripts/6_early_pick_busts.py
```

```bash
uv run scripts/7_build_draft_board.py
```

| Step | What it does | Saves | Time |
|---|---|---|---|
| 1. `1_get_data.py` | Downloads every draft, every player's points (season and weekly), ADP and projections | `data/1_league_drafts.csv`, `data/1_league_player_points.csv`, `data/1_adp_and_projections.csv`, `data/1_weekly_points.csv`, and before a season starts `data/1_board_snapshots.csv` | under a minute |
| 2. `2_get_standings.py` | Downloads every season's standings and weekly scores | `data/2_league_standings.csv`, `data/2_league_matchups.csv` | under a minute |
| 3. `3_analyze_drafts.py` | Grades each draft and redrafts the league in hindsight | `output/3_draft_grades.csv`, `output/3_draft_picks.csv` | a few seconds |
| 4. `4_league_tendencies.py` | How the league drafts, which strategies each team used, and each owner's habits | `output/4_team_drafts.csv`, `output/4_owner_profiles.csv` | a few seconds |
| 5. `5_winning_analysis.py` | Tests what goes with winning: points vs schedule luck, the playoffs, every draft factor and strategy, owners, and what champions had in common | nothing: it prints | a few seconds |
| 6. `6_early_pick_busts.py` | How often round 1-3 picks bust, which warning signs before the draft go with busts, a draft-day checklist, and a watch list for the next draft | `data/6_nfl_player_seasons.csv`, `data/6_nfl_bye_weeks.csv`, `output/6_early_pick_watch_list.csv` | a few seconds |
| 7. `7_build_draft_board.py` | Every player with ADP each season: his cost, his tier, what similar players returned and how often they busted, and his warning signs. Checks itself on seasons it didn't learn from | `output/7_draft_board.csv` | a few seconds |

Every file starts with the number of the step that makes it.

`data/` holds the downloads: `*_league_*` files come from our ESPN league,
`1_adp_and_projections.csv` from public sites and the `6_nfl_*` files from
[nflverse](https://github.com/nflverse). `output/` holds the results to
open:

| File | One row per | What's in it |
|---|---|---|
| `output/3_draft_picks.csv` | pick | Each real pick (year, team, player, ADP, projected and actual points), with who should have gone there in a hindsight redraft of the league |
| `output/3_draft_grades.csv` | team and year | Grades, and lineup points compared with the redraft |
| `output/4_team_drafts.csv` | team and year | Opening picks, strategies (Zero RB, Late QB...), when each position was first taken, and results |
| `output/4_owner_profiles.csv` | owner with 2+ seasons | Habits, results, and a one-line summary |
| `data/2_league_standings.csv` | team and year | Wins, losses, ties, points for and against (regular season), regular-season place, playoffs, and final place (1 = champion; blank until the season is over) |
| `output/6_early_pick_watch_list.csv` | player likely to go in rounds 1-3 next draft | Age, last season's finish and games missed, and every warning sign |
| `output/7_draft_board.csv` | player with ADP, per season | Cost, ESPN's rank, tier, what similar players returned, bust rate, warning signs and rookies, and how he did once the season is over |
| `output/7_mock_drafts.csv` | mock draft you saved | Your players in draft order, how that season went, and how it compares to your real draft. Made by the app |
| `data/2_league_matchups.csv` | team and week | Its score, its opponent and their score, and the result, playoffs included |

The [data dictionary](docs/data-dictionary.md) describes every column of every
file. [docs/draft-grades.md](docs/draft-grades.md) explains how the grades work,
[docs/league-tendencies.md](docs/league-tendencies.md) the strategy rules and
owner summaries, [docs/winning-analysis.md](docs/winning-analysis.md) the
statistics behind step 5, and [docs/early-pick-busts.md](docs/early-pick-busts.md)
the bust rule and warning signs in step 6. To join files, use `season` and `owner`: team names change.

**When to rerun:** step 1 a few times in August and on draft morning, then
steps 3 and 7: ESPN overwrites its preseason projections once games start, and
each run before the season saves a dated copy of the board. All seven after the
playoffs end, for final results. Steps 6 and 7 again once step 1 has the new
season's ADP (late summer), for the full watch list and the new board.

## The app

A local web page to look through the results. It reads the files the
steps save, so run those first.

```bash
uv run streamlit run app/main.py
```

It opens in your browser on **Home**, which says what the app does and what its words
mean. Choose your name under **Who are you?** on the left: the app then shows your
drafts and your season. Everyone's plan and picks are saved apart, so anyone in the
league can use it on this computer. Point at a column's name in any table to see what
it means.

Players are compared by **extra points**: points above a free pickup at the same
position. A pick that beats what its spot usually returns paid off.

**Look back** has four tabs:

- **Overview:** an owner's grades and results, and where in the draft they gain and
  lose ground on the league.
- **One season:** every pick beside what that pick is expected to return.
- **The league:** how everyone drafted that season, and how the first three rounds go
  with scoring.
- **Owner habits:** how each owner tends to draft.

**Draft board** shows which position loses the most if you wait. It has two modes, each
with short steps at the top:

- **Plan my draft:** for each round, choose the positions you want and add the
  players you like, with each one's projected points and chance of still being
  there. Two picks in a row are planned together. The page also shows which position
  is hardest to wait on at each pick.
- **Live draft:** a scoreboard of who's up, every pick so far with a full board,
  who on your plan is still there, with a button to draft him,
  then three players the numbers suggest at your pick, with why and any warning
  signs, and the spots you still need to fill, kicker and defense included. Once your
  starters are set it suggests bench depth and points out shared bye weeks. Type part
  of each player's name in the search box as the picks are made, choose players under
  **Change a pick**, paste the list of picks, or let the page follow the draft on
  ESPN. Whether ESPN shares picks before a draft ends isn't tested yet, so try it
  in a mock draft first. At the end it sums up your team, and
  **Save this mock** adds it to `output/7_mock_drafts.csv`.

To practice, use **Live draft** with any season and slot. **Fill in picks** has the
other teams draft as they really did in our league that year, up to your turn. Make
your pick, then press it again. If you took someone's player, that team gets the
best one left by ADP. **Start over** clears every pick for a fresh draft, and keeps
your plan.

Once you've made your last pick, the page **plays the season out**: your record,
points a week and playoff finish, beside your real draft played the same way. Every
team keeps the players it drafted, starts the ones ESPN projected highest before
each week's games, and meets on our real schedule. The record depends partly on who
you happened to play, so compare drafts on points and **fair wins**. It needs
`data/1_weekly_points.csv` and `data/2_league_matchups.csv`, and it only covers
weeks our league had finished when you last ran steps 1 and 2.

It's a guide: on our 2022-2025 drafts, always following it did about as well as
drafting straight by ADP.

The app shows league members' names, so `.streamlit/config.toml` lets only your
computer open it. Don't put it online. The heading font comes from Google
Fonts; without internet the app uses a plain one.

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
| `scripts/` | The seven steps above, numbered in the order to run them |
| `app/` | The app: `main.py` starts it, each page is its own file (`home.py`, `look_back.py`, `draft_board.py`), and `shared.py` holds the colors, wording and saved picks they share |
| `fftools/league_data.py` | Our league's drafts, player points, standings and weekly scores (step 1 and 2) |
| `fftools/adp_projections.py` | ADP and projections from public sites, matched to ESPN's players (step 1) |
| `fftools/lineup.py` | League rules, best lineup, and what a player is worth. Edit this if the rules change |
| `fftools/grades.py` | Draft grades (step 3) |
| `fftools/optimal.py` | The hindsight redraft (step 3) |
| `fftools/tendencies.py` | Draft strategies and owner habits (step 4) |
| `fftools/winning.py` | One row per team-season, all-play luck, schedule simulations (step 5) |
| `fftools/stats.py` | Small-sample tests: rank correlation, shuffles, bootstrap, q-values (step 5) |
| `fftools/busts.py` | The bust rule and the warning signs before a draft (steps 5 and 6) |
| `fftools/nfl_history.py` | Each NFL player's age, games and usage by season, and bye weeks, from nflverse (step 6) |
| `fftools/board.py` | The draft board: tiers, values and bust rates from similar players (step 7) |
| `fftools/draft.py` | Your picks, the odds a player lasts, what waiting costs, and who to take (the app) |
| `fftools/live_draft.py` | Reading picks during a draft, from ESPN, a pasted list or our past drafts (the app) |
| `fftools/replay.py` | Plays a drafted league through a real season, week by week (the app) |
| `fftools/paths.py` | Every file's name and folder |

`data/` (raw downloads) and `output/` contain league members' names, so they're
gitignored and must never be committed. Use Matt's name in any example.

ADP comes from [Fantasy Football Calculator](https://fantasyfootballcalculator.com).
