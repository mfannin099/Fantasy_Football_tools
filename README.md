# Fantasy_Football_tools
Tools to help me dominate in fantasy football, for next season Full PPR - Redraft

## Setup

Dependencies are managed with [uv](https://docs.astral.sh/uv/).

```bash
uv sync
```

Copy `.env.example` to `.env` and fill in your own values:

```bash
cp .env.example .env
```

`.env` holds your ESPN session cookies (`ESPN_S2`, `ESPN_SWID`) and league info.
It's gitignored and must never be committed. [workflow.md](docs/workflow.md)
explains where to find each value.

**New here, or back after a while?** [workflow.md](docs/workflow.md) lists what to
run, in what order, from setup through draft day.

## Where things stand

| Step | Status |
|---|---|
| 1. Pull our league's draft history | Done: `draft_history.py` |
| 2. Grade every team's draft, every season | Done: `draft_grades.py` |
| 3. Find the best possible draft for every season | Done: `optimal_draft.py` |
| 4. Show grades and best drafts on a website | Not started. Steps 2 and 3 already save its data in `site_data/` |

There is also a [tool for the next draft](#draft-tool).

## Looking back at past drafts

Run the first two commands first; the others read what they save.

| Command | What it does |
|---|---|
| `uv run scripts/draft_history.py` | Pulls every draft since 2022, plus season points for every NFL player |
| `uv run scripts/get_draft_data.py` | Saves draft positions (ADP), projections and past results |
| `uv run scripts/draft_grades.py` | Grades every team's draft 1-10 and A-F: once against ADP, once on results |
| `uv run scripts/optimal_draft.py` | Finds the best possible draft in hindsight from each of the 12 slots |
| `uv run scripts/draft_strategy.py` | Shows what paid off by round and position, and compares one owner with the league |

Spreadsheets are saved in `reports/` under the script's name.
[draft-research.md](docs/draft-research.md#how-drafts-are-graded) explains the grades.

## Draft tool

On draft day, in this order:

| Command | What it does |
|---|---|
| `uv run scripts/get_draft_data.py` | Saves draft positions (ADP), projections and past results. Run it **before** the season starts: ESPN overwrites its projections |
| `uv run scripts/draft_plan.py` | A round-by-round plan with fallbacks for each of the 12 slots |
| `uv run scripts/draft_day.py 7` | Live advice from slot 7: type each pick as it happens |

To practice, add a past season: `uv run scripts/draft_day.py 7 2025`.

In tests on past drafts the tool did about as well as following ADP, not
reliably better. [draft-research.md](docs/draft-research.md) has the numbers.
`uv run scripts/test_draft_planner.py` repeats the test on our league's drafts
(run `draft_history.py` first).

## Layout

| Folder | What's in it |
|---|---|
| `scripts/` | The tools you run |
| `fftools/` | Code the scripts share: league rules, data sources, player value, grades, the forecast and draft simulator, saving files |
| `docs/` | [workflow.md](docs/workflow.md): what to run and when. [draft-research.md](docs/draft-research.md): the research behind the draft tool, and how well it tested |
| `scratch/` | Experiments. `exploration_of_api.py` pokes at what the thinly documented `espn_api` package offers |
| `reports/` | Spreadsheets to open (gitignored) |
| `site_data/` | JSON for the future website: `draft_grades.json` and `optimal_draft.json` (gitignored) |
| `data/` | CSVs the scripts pass to each other; nothing to open (gitignored) |

`reports/`, `site_data/` and `data/` contain league members' names, so they must
never be committed. Use Matt's name in any example in the code or docs.

Draft positions come from [Fantasy Football Calculator](https://fantasyfootballcalculator.com).
