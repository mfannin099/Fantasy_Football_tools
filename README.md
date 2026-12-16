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
It's gitignored and must never be committed — see `.env.example` for how to
get the cookie values from a logged-in browser session.

## Usage

Run `draft_history.py` first; the other two read what it saves.

| Script | What it does |
|---|---|
| `uv run scripts/draft_history.py` | Pulls every draft since 2022, plus season points for every NFL player |
| `uv run scripts/optimal_draft.py` | Finds the best possible draft in hindsight from each of the 12 slots |
| `uv run scripts/draft_strategy.py` | Shows what paid off by round and position, and compares one owner with the league |

Each one saves a spreadsheet of the same name in `reports/`.

## Layout

| Folder | What's in it |
|---|---|
| `scripts/` | The tools you run |
| `fftools/` | Code the scripts share: ESPN connection, player value, spreadsheets, file locations |
| `docs/` | Research and plans. Start with [draft-research.md](docs/draft-research.md), the basis for the 2027 draft tool |
| `scratch/` | Experiments. `exploration_of_api.py` pokes at what the thinly documented `espn_api` package offers |
| `reports/` | Spreadsheets to open (gitignored) |
| `data/` | CSVs the scripts pass to each other; nothing to open (gitignored) |

`reports/` and `data/` contain league members' names, so they must never be
committed. Use Matt's name in any example in the code or docs.
