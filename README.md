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
uv run Scratch/espn_connect.py
```

This connects to your league and prints basic league info, to confirm the
credentials work.

## Scratch

`Scratch/` is exploratory work against the `espn_api` package, whose own
docs are thin - these scripts are for poking at what data is actually
available.

- `espn_session.py` - shared `connect()` helper used by the other scripts.
- `espn_connect.py` - sanity check: connects and prints basic league info.
- `explore_dataframe.py` - pulls team standings and rostered players into
  pandas DataFrames.
- `explore_visualize.py` - charts points for/against and weekly scores,
  saved as PNGs in this folder (gitignored).

```bash
uv run Scratch/explore_dataframe.py
uv run Scratch/explore_visualize.py
```
