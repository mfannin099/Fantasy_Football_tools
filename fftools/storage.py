"""Where files are saved.

  data/    raw data from get_data.py, for analyze_drafts.py to read,
           and standings from get_standings.py
  output/  the finished CSVs, for you to open

Both are gitignored: they hold league members' names.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "output"

DRAFTS_CSV = DATA_DIR / "draft_history.csv"
PLAYERS_CSV = DATA_DIR / "all_players.csv"
MARKET_CSV = DATA_DIR / "market.csv"
STANDINGS_CSV = DATA_DIR / "standings.csv"

PICKS_CSV = OUTPUT_DIR / "draft_picks.csv"
GRADES_CSV = OUTPUT_DIR / "draft_grades.csv"
