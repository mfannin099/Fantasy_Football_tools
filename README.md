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

```bash
uv run scratch/exploration_of_api.py
```

This connects to your league and pulls two things into pandas DataFrames:
rostered players' season points, and draft history (round/pick/team/bid)
enriched with each drafted player's season totals. It's the groundwork for
a model that predicts who's worth drafting next year - draft capital spent
vs. points actually scored.

## Scratch

`scratch/exploration_of_api.py` is exploratory work against the `espn_api`
package, whose own docs are thin - it's for poking at what data is
actually available before building anything on top of it.

The draft scripts build on each other, so run `draft_history.py` first. Each
one saves a spreadsheet to `scratch/output/` (gitignored):

| Script | What it does |
|---|---|
| `scratch/draft_history.py` | Pulls every draft since 2022, plus season points for every NFL player |
| `scratch/optimal_draft.py` | Finds the best possible draft in hindsight from each of the 12 slots |
| `scratch/draft_strategy.py` | Shows what paid off by round and position, and compares one owner with the league |
