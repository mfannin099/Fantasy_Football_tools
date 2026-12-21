"""Where files are saved, in the order the steps make them.

  data/    downloads: league_* from our ESPN league, adp_and_projections from
           public sites. Steps 1 and 2 write here
  output/  the finished analysis from step 3, for you to open

Both are gitignored: they hold league members' names.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "output"

# Step 1: scripts/1_get_data.py
LEAGUE_DRAFTS_CSV = DATA_DIR / "league_drafts.csv"
PLAYER_POINTS_CSV = DATA_DIR / "league_player_points.csv"
ADP_CSV = DATA_DIR / "adp_and_projections.csv"

# Step 2: scripts/2_get_standings.py
STANDINGS_CSV = DATA_DIR / "league_standings.csv"

# Step 3: scripts/3_analyze_drafts.py
PICKS_CSV = OUTPUT_DIR / "draft_picks.csv"
GRADES_CSV = OUTPUT_DIR / "draft_grades.csv"
