# Fantasy_Football_tools

Grades every draft our league has had on ESPN (2022 on), works out what the best
possible draft would have been, tests what in a draft goes with winning, flags
the round 1-3 picks most likely to bust, builds a draft board for planning the
next draft, and shows what trades, pickups and lineup calls did afterwards.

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

```bash
uv run scripts/8_after_the_draft.py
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
| 8. `8_after_the_draft.py` | Splits every team's points after the draft into trades, pickups and lineup calls | `data/8_weekly_rosters.csv`, `data/8_transactions.csv`, `output/8_weekly_split.csv`, `output/8_trades.csv` | under a minute |

Every file starts with the number of the step that makes it.

`data/` holds the downloads: `*_league_*` files come from our ESPN league,
`8_*` too, `1_adp_and_projections.csv` from public sites and the `6_nfl_*` files from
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
| `output/7_draft_board.csv` | player with ADP, per season | Cost, projected rank, tier, what similar players returned, bust rate, warning signs and rookies, and how he did once the season is over |
| `output/7_mock_drafts.csv` | mock draft you saved | Your players in draft order and what to expect from them. If the season has been played, also how it went and how it compares to your real draft. Made by the app |
| `output/7_draft_plans.csv` | draft plan you saved | Everyone on the plan, and what you want in each round. Made by the app |
| `output/8_weekly_split.csv` | team and week | Its points, and how many came from the draft, trades, pickups and lineup calls |
| `output/8_trades.csv` | player and side of a trade | Who gave him and who got him, what he scored afterwards, and what the trade did for the owner's lineup |
| `data/2_league_matchups.csv` | team and week | Its score, its opponent and their score, and the result, playoffs included |

The [data dictionary](docs/data-dictionary.md) describes every column of every
file. [docs/draft-grades.md](docs/draft-grades.md) explains how the grades work,
[docs/league-tendencies.md](docs/league-tendencies.md) the strategy rules and
owner summaries, [docs/winning-analysis.md](docs/winning-analysis.md) the
statistics behind step 5, [docs/early-pick-busts.md](docs/early-pick-busts.md)
the bust rule and warning signs in step 6, and
[docs/after-the-draft.md](docs/after-the-draft.md) how step 8 splits the points. To join files, use `season` and `owner`: team names change.

Or run them all, stopping if one fails:

```bash
for s in scripts/[1-8]_*.py; do uv run "$s" || break; done
```

Or only those the draft board needs:

```bash
for s in scripts/[167]_*.py; do uv run "$s" || break; done
```

Or only those Look back needs:

```bash
for s in scripts/[1-48]_*.py; do uv run "$s" || break; done
```

Run everything the first time: step 6 also reads a file from step 2.

**When to rerun** (the app's Instructions page says this too):

| When | Run | What it gets you |
|---|---|---|
| During the season, whenever you like | Look back | The latest scores and standings |
| December to July, before you mock the next season | Draft board | The latest early ADP |
| Early January, once the season is over | Everything | Final results, and a board that has learned from them |
| May, after the NFL Draft and schedule release | Draft board | Rookies and bye weeks |
| August, weekly, and draft morning | Draft board | Final ADP and projections. ESPN overwrites its projections once games start, and each run before then saves a dated copy |
| After our draft | Everything | Our real picks, to review and to practice against |

When our league reopens on ESPN, set `ESPN_SEASON_YEAR` in `.env` to the new season.
Not sooner: step 1 fails until it's open.

Next season joins the board in December. Its ADP is Sleeper's until Fantasy
Football Calculator has some.

## The app

A local web page to look through the results. It reads the files the
steps save, so run those first: its **Instructions** page says which it needs.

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

**Look back** has five tabs:

- **Overview:** an owner's grades and results, where in the draft and at which
  positions they gain and lose ground on the league, and their best and worst picks.
- **One season:** every pick beside what that pick is expected to return, and how the
  team really scored against the draft left alone, which shows what trades, pickups and
  lineup choices added or cost.
- **After the draft:** what trades, pickups and lineup calls won or lost each season,
  every trade and what it did, and the best pickups, worst drops and costliest calls.
- **The league:** how everyone drafted that season, and how the first three rounds go
  with scoring.
- **Owner habits:** how each owner tends to draft.

**Draft board** shows which position loses the most if you wait. It has two modes, each
with short steps at the top:

- **Plan my draft:** for each round, choose the positions you want and add the
  players you like, with each one's projected points and chance of still being
  there. Two picks in a row are planned together. The page also shows which position
  is hardest to wait on at each pick. **Save this plan** adds it to
  `output/7_draft_plans.csv`, which opens in Excel.
- **Live draft:** a scoreboard of who's up, every pick so far with a full board,
  who on your plan is still there, with a button to draft him,
  then the three players the numbers suggest at your pick and up to seven more to open
  below them, with why, what players at their cost have returned, how often they
  busted and any warning signs, and the spots you still need to fill, kicker and defense included. Once your
  starters are set it suggests bench depth and points out shared bye weeks. Type part
  of each player's name in the search box as the picks are made, choose players under
  **Change a pick**, paste the list of picks, or let the page follow the draft on
  ESPN. Whether ESPN shares picks before a draft ends isn't tested yet, so try it
  in a mock draft first. At the end it sums up your team, and
  **Save this mock** adds it to `output/7_mock_drafts.csv`.

Both modes have a player list you can search by name or NFL team, and switch between
**Value**, **Last season** and **Risk**. **Compare players** puts up to four side by
side, with their last three seasons.

**Play it out**, under the suggestions in rounds 1-8, tries up to five players at your
pick, including any on your plan. For each, it finishes the draft 200 times and plays 10
seasons with every team, giving each player the real weeks of a past player who cost
about the same. It shows how many points your starters give up over a season against the
best choice, and who you'd likely get in your next three rounds. It leaves out trades, pickups that last, kickers
and defenses. Treat it as a second opinion: on our 2022-2026 drafts, from every slot, it
did about as well as the top suggestion and drafting straight by ADP, no better.

**How the suggestions are ordered:** rounds 1-2 go in ADP order, then by what passing on
each player costs. In 2018-2026 mocks, ordering the first two rounds by that cost too
lost about half a point a week to ADP. That could be luck, but it's simpler to follow ADP
where the top players are worth about the same.

**Why the suggestions go by cost, not last year's stats:** at the same cost, last
season's points, touches, targets and games missed didn't reliably tell good picks
from bad in 2018-2025, so ADP already counts them. Warning signs did: rounds 1-12
players with none busted 25% of the time, and those with four or more 57%. Letting
them change the order drafted better teams in only 5 of 8 seasons, which could be
luck, so they're shown for you to weigh.

To practice, use **Live draft** with any season and slot. **Fill in picks** has the
other teams draft as they really did in our league that year, up to your turn. Make
your pick, then press it again. If you took someone's player, that team gets the
best one left by ADP. **Start over** clears every pick for a fresh draft, and keeps
your plan.

**A season we haven't drafted yet**, like 2027 before that August, has no real picks to
copy. The other teams then follow ADP, straying from it about as much as our league
does, and fill their lineups before their benches. Each **Start over** gives you a
different draft. Press **Draft order** to say who picks where, or to shuffle it. The
names only label the teams: nobody drafts by their own habits. There's no season to play
yet either, so the page compares every team's starters by the extra points players at
their cost have returned.

Once you've made your last pick in a season we've played, the page **plays the season out**: your record,
points a week and playoff finish, beside your real draft played the same way. Every
team keeps the players it drafted, starts the ones ESPN projected highest before
each week's games, and meets on our real schedule. The record depends partly on who
you happened to play, so compare drafts on points and **fair wins**. It needs
`data/1_weekly_points.csv` and `data/2_league_matchups.csv`, and it only covers
weeks our league had finished when you last ran steps 1 and 2.

It's a guide: on our 2022-2025 drafts, always following it did about as well as
drafting straight by ADP.

The app shows league members' names, so `.streamlit/config.toml` lets only your
computer open it. Don't put it online. The fonts come from
Google Fonts, and the player photos and team logos from ESPN. Without internet the
app still works, with plain fonts and no photos.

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

## How the code works

Scripts download the data and work things out, and the app shows the results:

```
ESPN, public sites, nflverse
        |  downloaded by scripts 1, 2, 6 and 8
      data/*.csv
        |  worked out by scripts 3, 4, 6, 7 and 8
     output/*.csv
        |  read by
       app/            what you do in it goes to data/7_players_taken.json
                       and output/7_mock_drafts.csv and 7_draft_plans.csv
```

- **`scripts/`** are the steps you run. Each reads files, calls `fftools/`, prints a
  summary and saves its own files. They hold little logic of their own, apart from the
  reports steps 5 and 6 print.
- **`fftools/`** does the work: downloading, scoring and the draft logic. Nothing in it
  knows about the app.
- **`app/`** is the Streamlit pages. They never download anything, except to follow a
  live draft on ESPN.

### Which files each script reads and makes

| Script | Reads | Makes | Used by |
|---|---|---|---|
| `1_get_data.py` | ESPN, Fantasy Football Calculator, Sleeper | `1_league_drafts`, `1_league_player_points`, `1_adp_and_projections`, `1_weekly_points`, `1_board_snapshots` | every other script except 2, and the app |
| `2_get_standings.py` | ESPN | `2_league_standings`, `2_league_matchups` | steps 4, 5 and 6, and the app |
| `3_analyze_drafts.py` | step 1 | `3_draft_grades`, `3_draft_picks` | steps 4 and 5, Look back |
| `4_league_tendencies.py` | steps 1, 2 and 3 | `4_team_drafts`, `4_owner_profiles` | Look back (`4_owner_profiles`) |
| `5_winning_analysis.py` | steps 1, 2 and 3 | nothing: it prints | you |
| `6_early_pick_busts.py` | steps 1 and 2, nflverse | `6_nfl_player_seasons`, `6_nfl_bye_weeks`, `6_early_pick_watch_list` | step 7 |
| `7_build_draft_board.py` | steps 1 and 6 | `7_draft_board` | Draft board |
| `8_after_the_draft.py` | steps 1 and 2, ESPN | `8_weekly_rosters`, `8_transactions`, `8_weekly_split`, `8_trades` | Look back (After the draft) |

So **Look back needs steps 1-4 and 8**, the **Draft board needs 1, 6 and 7**, and playing out
a finished mock also needs 2. The app never needs step 5.

### The app: `app/`

| File | What it does |
|---|---|
| `main.py` | Starts the app and lists its pages |
| `home.py` | Home: where to go, what data you have, and what the words mean |
| `look_back.py` | Look back: grades, picks, the league and owner habits |
| `play_out.py` | The live draft's Play it out table |
| `season_moves.py` | Look back's After the draft tab |
| `draft_board.py` | Draft board: planning, the live draft, mocks and playing out the season |
| `instructions.py` | Instructions: which scripts to run, and when |
| `shared.py` | What the pages share: colors, player photos, wording, panels, and saving each person's plan and picks |
| `style.css` | How the app looks, on top of the theme in `.streamlit/config.toml` |

Streamlit runs a page from top to bottom on every click. So anything that has to last,
like picks and plans, is saved to `data/7_players_taken.json` as you go, and buttons
change it through small functions that run before the page redraws.

### The shared code: `fftools/`

| File | What it does | Start with |
|---|---|---|
| `paths.py` | Every file's name and folder | |
| `progress.py` | The step number, title and time each script prints | `step` |
| `lineup.py` | League rules, best lineup, and points above a free pickup. **Edit this if the rules change** | `above_replacement` |
| `league_data.py` | Our league's drafts, player points, standings, weekly scores, rosters and pickups from ESPN (steps 1, 2 and 8) | `connect` |
| `adp_projections.py` | ADP and projections from public sites, matched to ESPN's players (step 1) | `season_adp_projections` |
| `grades.py` | Draft grades (step 3) | `grade_teams` |
| `optimal.py` | The hindsight redraft (step 3) | `optimal_drafts` |
| `tendencies.py` | Draft strategies and owner habits (step 4) | `team_drafts`, `owner_profiles` |
| `winning.py` | One row per team-season, all-play luck, schedule simulations (step 5) | `team_seasons` |
| `stats.py` | Small-sample tests: rank correlation, shuffles, bootstrap, q-values (step 5) | |
| `busts.py` | The bust rule and the warning signs before a draft (steps 5, 6 and 7) | `signs` |
| `nfl_history.py` | Each NFL player's age, games and usage by season, and bye weeks, from nflverse (step 6) | `player_seasons` |
| `board.py` | The draft board: tiers, values and bust rates from similar players (step 7) | `draft_board` |
| `draft.py` | Your picks, the odds a player lasts, what waiting costs, who to take, and how other teams pick (the app) | `suggestions`, `fill_picks`, `fill_mock` |
| `simulate.py` | Finishes a draft and plays seasons many times, to compare picks (the app) | `try_picks` |
| `live_draft.py` | Reading picks during a draft, from ESPN, a pasted list or our past drafts (the app) | `espn_picks` |
| `replay.py` | Plays a drafted league through a real season, week by week (the app) | `play` |
| `after_draft.py` | Who was traded, picked up and dropped, and the points it made or cost (step 8, the app) | `split_season` |
| `mock_drafts.py` | Compares a mock's teams, and saves mocks and plans to their CSVs (the app) | `save_mock`, `save_plan` |

### Making changes

- **A new file:** add its name to `paths.py`, starting with the number of the step that
  makes it, and describe its columns in `docs/data-dictionary.md`.
- **A new page:** add a file to `app/` and list it in `main.py`.
- **Before committing:** `uv run pytest`, `uvx ruff check .` and `uvx ruff format .`

`data/` (raw downloads) and `output/` contain league members' names, so they're
gitignored and must never be committed. Use Matt's name in any example.

ADP comes from [Fantasy Football Calculator](https://fantasyfootballcalculator.com).
