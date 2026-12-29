"""Where files are saved. Each file starts with the number of the step that
makes it.

  data/    downloads: *_league_* from our ESPN league (steps 1 and 2),
           1_adp_and_projections, 1_weekly_points and 1_board_snapshots from
           public sites,
           6_nfl_player_seasons and 6_nfl_bye_weeks from nflverse,
           8_weekly_rosters and 8_transactions from our ESPN league
  output/  the finished analysis from steps 3, 4, 6, 7 and 8, for you to open
           (step 5 only prints)

Both are gitignored: they hold league members' names.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "output"

# Step 1: scripts/1_get_data.py
LEAGUE_DRAFTS_CSV = DATA_DIR / "1_league_drafts.csv"
PLAYER_POINTS_CSV = DATA_DIR / "1_league_player_points.csv"
ADP_CSV = DATA_DIR / "1_adp_and_projections.csv"
WEEKLY_POINTS_CSV = DATA_DIR / "1_weekly_points.csv"
BOARD_SNAPSHOTS_CSV = DATA_DIR / "1_board_snapshots.csv"

# Step 2: scripts/2_get_standings.py
STANDINGS_CSV = DATA_DIR / "2_league_standings.csv"
MATCHUPS_CSV = DATA_DIR / "2_league_matchups.csv"

# Step 3: scripts/3_analyze_drafts.py
PICKS_CSV = OUTPUT_DIR / "3_draft_picks.csv"
GRADES_CSV = OUTPUT_DIR / "3_draft_grades.csv"

# Step 4: scripts/4_league_tendencies.py
TEAM_DRAFTS_CSV = OUTPUT_DIR / "4_team_drafts.csv"
PROFILES_CSV = OUTPUT_DIR / "4_owner_profiles.csv"

# Step 6: early-pick bust vetting
NFL_SEASONS_CSV = DATA_DIR / "6_nfl_player_seasons.csv"
BYE_WEEKS_CSV = DATA_DIR / "6_nfl_bye_weeks.csv"
WATCH_LIST_CSV = OUTPUT_DIR / "6_early_pick_watch_list.csv"

# Step 7: scripts/7_build_draft_board.py
DRAFT_BOARD_CSV = OUTPUT_DIR / "7_draft_board.csv"
# The app: finished mock drafts you saved, to compare.
MOCK_DRAFTS_CSV = OUTPUT_DIR / "7_mock_drafts.csv"
# The app: draft plans you saved.
DRAFT_PLANS_CSV = OUTPUT_DIR / "7_draft_plans.csv"
# The app: your slot and the players taken, so a refresh mid-draft keeps them.
TAKEN_JSON = DATA_DIR / "7_players_taken.json"

# Step 8: scripts/8_after_the_draft.py
WEEKLY_ROSTERS_CSV = DATA_DIR / "8_weekly_rosters.csv"
TRANSACTIONS_CSV = DATA_DIR / "8_transactions.csv"
WEEKLY_SPLIT_CSV = OUTPUT_DIR / "8_weekly_split.csv"
TRADES_CSV = OUTPUT_DIR / "8_trades.csv"
