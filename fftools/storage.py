"""Where files are saved, and reading back what the two fetch scripts saved.

  data/       CSVs the scripts pass to each other. Nothing to open here.
  reports/    Spreadsheets meant for reading.
  site_data/  JSON for the future website, one file per script.

All are gitignored: they hold league members' names, and the scripts can
rebuild them at any time.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REPORTS_DIR = ROOT / "reports"
SITE_DIR = ROOT / "site_data"

DRAFTS_CSV = DATA_DIR / "draft_history.csv"
PLAYERS_CSV = DATA_DIR / "all_players.csv"
MARKET_CSV = DATA_DIR / "market.csv"


def load_saved() -> tuple[pd.DataFrame, pd.DataFrame]:
    """(every draft pick, every player's season points), for all saved seasons."""
    if not (DRAFTS_CSV.exists() and PLAYERS_CSV.exists()):
        sys.exit("No saved data yet - run `uv run scripts/draft_history.py` first.")
    return pd.read_csv(DRAFTS_CSV), pd.read_csv(PLAYERS_CSV)


def load_market(positions: list[str] | None = None) -> pd.DataFrame:
    """ADP, projections and results, for all positions or just some."""
    if not MARKET_CSV.exists():
        sys.exit("No data yet - run `uv run scripts/get_draft_data.py` first.")
    market = pd.read_csv(MARKET_CSV)
    return market[market["position"].isin(positions)] if positions else market


def keep_other_seasons(new: pd.DataFrame, path: Path) -> pd.DataFrame:
    """Add the seasons already saved at `path` that `new` doesn't replace."""
    if not path.exists():
        return new
    saved = pd.read_csv(path)
    others = saved[~saved["season"].isin(new["season"])]
    return pd.concat([others, new], ignore_index=True) if len(others) else new


def records(table: pd.DataFrame) -> list[dict]:
    """A table as JSON-ready rows, with blanks and infinity as null."""
    return json.loads(table.to_json(orient="records", double_precision=2))


def save_for_site(name: str, seasons: list[dict]) -> Path:
    """Write site_data/<name>.json: when it was made, then a list of seasons."""
    SITE_DIR.mkdir(exist_ok=True)
    path = SITE_DIR / f"{name}.json"
    made = datetime.now().astimezone().isoformat(timespec="seconds")
    content = {"generated_at": made, "seasons": seasons}
    path.write_text(json.dumps(content, indent=2, ensure_ascii=False, allow_nan=False))
    return path
