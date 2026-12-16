"""Where files are saved, and reading back what draft_history.py pulled.

  data/     CSVs the scripts pass to each other. Nothing to open here.
  reports/  Spreadsheets meant for reading.

Both are gitignored: they hold league members' names, and the scripts can
rebuild them at any time.
"""

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REPORTS_DIR = ROOT / "reports"

DRAFTS_CSV = DATA_DIR / "draft_history.csv"
PLAYERS_CSV = DATA_DIR / "all_players.csv"
MARKET_CSV = DATA_DIR / "market.csv"


def load_saved() -> tuple[pd.DataFrame, pd.DataFrame]:
    """(every draft pick, every player's season points), for all saved seasons."""
    if not (DRAFTS_CSV.exists() and PLAYERS_CSV.exists()):
        sys.exit("No saved data yet - run `uv run scripts/draft_history.py` first.")
    return pd.read_csv(DRAFTS_CSV), pd.read_csv(PLAYERS_CSV)


def keep_other_seasons(new: pd.DataFrame, path: Path) -> pd.DataFrame:
    """Add the seasons already saved at `path` that `new` doesn't replace."""
    if not path.exists():
        return new
    saved = pd.read_csv(path)
    others = saved[~saved["season"].isin(new["season"])]
    return pd.concat([others, new], ignore_index=True) if len(others) else new
