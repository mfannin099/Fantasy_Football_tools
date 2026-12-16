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

## Looking back at past drafts

Run `draft_history.py` first; the other two read what it saves.

| Command | What it does |
|---|---|
| `uv run scripts/draft_history.py` | Pulls every draft since 2022, plus season points for every NFL player |
| `uv run scripts/optimal_draft.py` | Finds the best possible draft in hindsight from each of the 12 slots |
| `uv run scripts/draft_strategy.py` | Shows what paid off by round and position, and compares one owner with the league |

Spreadsheets are saved in `reports/` under the script's name.

## Layout

| Folder | What's in it |
|---|---|
| `scripts/` | The tools you run |
| `fftools/` | Code the scripts share: data sources, player value, the forecast and draft simulator, spreadsheets |
| `docs/` | [workflow.md](docs/workflow.md): what to run and when. [draft-research.md](docs/draft-research.md): the research behind the draft tool, and how well it tested |
| `scratch/` | Experiments. `exploration_of_api.py` pokes at what the thinly documented `espn_api` package offers |
| `reports/` | Spreadsheets to open (gitignored) |
| `data/` | CSVs the scripts pass to each other; nothing to open (gitignored) |

`reports/` and `data/` contain league members' names, so they must never be
committed. Use Matt's name in any example in the code or docs.

Draft positions come from [Fantasy Football Calculator](https://fantasyfootballcalculator.com).
