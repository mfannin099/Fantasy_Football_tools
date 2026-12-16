# Start to finish: what to run, and when

Run every command from the project's main folder.

## The whole flow

```mermaid
flowchart TD
    ESPN[Your ESPN league<br>needs .env] --> DH[1. draft_history.py]
    PUB[Public ADP and ESPN data<br>no login] --> GD[2. get_draft_data.py]

    DH --> HIST[(data/draft_history.csv<br>data/all_players.csv)]
    GD --> MARKET[(data/market.csv)]

    HIST --> GR[3. draft_grades.py]
    MARKET --> GR
    HIST --> OD[4. optimal_draft.py]
    HIST --> DS[5. draft_strategy.py]
    HIST --> TEST[6. test_draft_planner.py]
    MARKET --> TEST
    MARKET --> PLAN[7. draft_plan.py]
    MARKET --> DAY[8. draft_day.py]

    GR --> SITE[(site_data/*.json<br>for the future website)]
    OD --> SITE
```

Steps 1 and 2 fetch data. Everything else only reads what they saved, so it
works offline and can be rerun in any order. There are two separate paths:

- **Looking back** (3-5) needs step 1. The grades also need step 2, for ADP.
- **Drafting** (7, 8) needs step 2. It doesn't use your ESPN login at all.
- **Testing the tool** (6) needs both.

## One-time setup

1. Install the project:

   ```bash
   uv sync
   ```

2. Create your settings file:

   ```bash
   cp .env.example .env
   ```

3. Fill in `.env`:

   | Setting | Where to find it |
   |---|---|
   | `ESPN_LEAGUE_ID` | The number after `leagueId=` in your league's web address |
   | `ESPN_SEASON_YEAR` | The newest season your league has on ESPN |
   | `ESPN_S2`, `ESPN_SWID` | Log in to ESPN in a browser, open its developer tools, and find the cookies for `espn.com` named `espn_s2` and `SWID`. Keep the curly brackets on `SWID` |

   The two cookies work like a password. Never share or commit them. `.env` is
   already gitignored.

## First run, in order

| Step | Command | What you get | Time |
|---|---|---|---|
| 1 | `uv run scripts/draft_history.py` | Every league draft, and every player's points. Open `reports/draft_history.xlsx` | under a minute |
| 2 | `uv run scripts/get_draft_data.py` | ADP, projections and results since 2018. Nothing to open | under a minute |
| 3 | `uv run scripts/draft_grades.py` | Every team's draft graded 1-10 and A-F. `reports/draft_grades.xlsx` | seconds |
| 4 | `uv run scripts/optimal_draft.py` | The best possible draft in hindsight from each slot. `reports/optimal_draft.xlsx` | seconds |
| 5 | `uv run scripts/draft_strategy.py` | What paid off by round and position, and you vs. the league. `reports/draft_strategy.xlsx` | seconds |
| 6 | `uv run scripts/test_draft_planner.py` | How the draft tool would have done in your real drafts. `reports/draft_planner_test.xlsx` | under a minute |
| 7 | `uv run scripts/draft_plan.py` | A round-by-round plan for all 12 slots. `reports/draft_plan.xlsx` | about 20 seconds |
| 8 | `uv run scripts/draft_day.py 7` | Live advice from slot 7 | as long as your draft |

Only 1 and 2 have to come first. Steps 3-6 look back, so skip them if you only
want to prepare for a draft.

## Through the year

### After the season (early January, once week 17 is over)

Save the final results, so next year's forecast can learn from them:

```bash
uv run scripts/draft_history.py 2026
```

```bash
uv run scripts/get_draft_data.py 2026
```

Then rerun `draft_grades.py` and `optimal_draft.py` for the final results grades
and best drafts, and `draft_strategy.py` to see how your own draft turned out. The forecast
ignores a season until it's finished, so skipping this means 2026 isn't used.

### Summer: practice

Draft against a past season to get used to the live helper. 2025 is the best
one to use because its projections are complete:

```bash
uv run scripts/draft_day.py 7 2025
```

### Draft week

1. Once your league exists for 2027, set `ESPN_SEASON_YEAR=2027` in `.env`.
   Only the looking-back scripts need this.
2. Get the 2027 data. Until it's published you'll see "not published yet":

   ```bash
   uv run scripts/get_draft_data.py 2027
   ```

3. Make the plans, and read the tab for your slot:

   ```bash
   uv run scripts/draft_plan.py 2027
   ```

### Draft day

1. **Run step 2 above again**, so you have the latest ADP. It must say
   `preseason projections: yes`. ESPN overwrites them once games start, and
   they can't be recovered. A good copy you've already saved is kept.
2. Start the helper with your slot:

   ```bash
   uv run scripts/draft_day.py 7 2027
   ```

3. Type every pick as it happens, including your own:

   | Type | When |
   |---|---|
   | part of a name, like `jefferson` | that player was picked |
   | `k` | a kicker or defense was picked |
   | `?` | someone not on the list was picked |
   | `undo` | you made a mistake |
   | `quit` | you want to stop; the same command carries on later |

   On your turn it shows who to take, the best player at each position, how
   many points better or worse each is than the ADP pick, and the chance he's
   still there on your next turn. Your last two picks are always a defense and
   a kicker.

The tool scored about the same as following ADP in tests, so overrule it when
you know something it doesn't, such as an injury that day. See
[draft-research.md](draft-research.md).

## How a recommendation is made

| Order | File | What it does |
|---|---|---|
| 1 | `fftools/market.py` | Fetches ADP, projections and results, and matches player names between the two sites |
| 2 | `fftools/forecast.py` | Learns from past seasons how many points an ADP and projection are really worth, and how widely results vary |
| 3 | `fftools/simulate.py` | Plays out the rest of the draft 300 times to see who will be left and which plan scores best |
| 4 | `fftools/advisor.py` | Takes the best player by ADP, unless the simulation expects at least 10 more points elsewhere |

Supporting files: `fftools/league.py` (the league's rules), `fftools/value.py`
(free-pickup level), `fftools/espn.py` (your league's data),
`fftools/grades.py` (draft grades), `fftools/storage.py` (file locations) and
`fftools/spreadsheets.py` (spreadsheet layouts).

**If the league's rules change,** these are the places to edit:

| Change | Where |
|---|---|
| Starting lineup or number of teams | `STARTERS` and `TEAMS` in `fftools/league.py`, and `lineup_points` in `fftools/simulate.py` if the flex changes |
| Number of rounds | `ROUNDS` in `fftools/league.py` |
| Scoring | `ESPN_URL` in `fftools/market.py` uses ESPN's standard full PPR, which matches the league today |

## If something goes wrong

| Message | What to do |
|---|---|
| `No saved data yet` | Run `draft_history.py` |
| `No data yet` | Run `get_draft_data.py` |
| `not published yet` | The season's data isn't out. Try again closer to the draft |
| `No ADP for [...]` from `draft_grades.py` | Run `get_draft_data.py` |
| `No ADP for 2027` | Run `get_draft_data.py 2027` first |
| `no preseason projections for ...` | It still works, using ADP alone. Normal for 2023 and 2026 |
| ESPN says access is denied or the league can't be found | Your cookies have probably expired. Copy fresh ones into `.env`, and check the league ID and year |
