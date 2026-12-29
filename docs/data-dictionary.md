# Data dictionary

Every file the steps write, in the order they make them. Each file name starts
with the number of the step that makes it. `data/` holds the downloads (steps 1,
2, 6 and 8); `output/` holds the analysis (steps 3, 4, 6, 7 and 8). Step 5 only prints. Both
folders are gitignored because they hold league members' names.

How the grades, strategies and winning analysis are worked out is in
[draft-grades.md](draft-grades.md), [league-tendencies.md](league-tendencies.md),
[winning-analysis.md](winning-analysis.md),
[early-pick-busts.md](early-pick-busts.md) and
[after-the-draft.md](after-the-draft.md).

## Terms used in several files

| Term | Meaning |
|---|---|
| **owner** | The team's main owner on ESPN, as "First Last". Owners who run the same team are merged into one, using `OWNER_ALIASES` in `.env`. Use `owner`, not `team_name`, to follow a team across seasons: names change |
| **Joining files** | Teams: `season` + `owner`. Players: `season` + `player_id` (`3_draft_picks.csv` has no `player_id`; use `season` + `player`) |
| **Points** | Full PPR, in the weeks our league's season covered. The current season's points keep changing until it's over |
| **ADP** | Average draft position in 12-team PPR mock drafts at [Fantasy Football Calculator](https://fantasyfootballcalculator.com), from around the start of each season |
| **ADP rank** | A player's place in that season's ADP order: 1 = drafted first. Players with the same ADP share a rank |
| **Picks before ADP** | ADP rank minus the pick a player went at. Above 0: taken earlier than ADP (a reach). Below 0: later (a wait). Blank or left out for players with no ADP, mostly kickers and defenses |
| **Points above replacement** | A player's points minus those of the best player at his position who wasn't a league starter that season (roughly what was free on waivers) |
| **Blank** | Unknown or not yet decided. Each column below says when it's blank |

---

## Step 1: `scripts/1_get_data.py`

### `data/1_league_drafts.csv`

Every pick in every draft our league has had on ESPN (2022 on). **One row per
pick.**

| Column | Type | Meaning |
|---|---|---|
| `season` | year | The season the draft was for |
| `round` | number | Round of the pick: 1-13 in 2022-23, 1-14 from 2024 |
| `overall_pick` | number | Pick number across the whole draft: 1 to 156 or 168 |
| `owner` | text | Who made the pick (see **owner** above) |
| `team_name` | text | The team's name that season |
| `player_id` | number | ESPN's id for the player. Defenses have negative ids |
| `player` | text | Player's name |
| `position` | text | QB, RB, WR, TE, K or D/ST |
| `actual_points` | number | His points that season (see **Points**) |

### `data/1_league_player_points.csv`

Every NFL player ESPN had that season, drafted or not. Used to find replacement
level and the optimal drafts. **One row per player per season.**

| Column | Type | Meaning |
|---|---|---|
| `season` | year | Season |
| `player_id` | number | ESPN's id for the player |
| `player` | text | Player's name |
| `position` | text | QB, RB, WR, TE, K or D/ST |
| `actual_points` | number | His points that season (see **Points**). Can be below 0, mostly for defenses |

### `data/1_adp_and_projections.csv`

What was known about each player before the draft, and how he did, from public
sources since 2018. Covers more seasons than our league, to have more history
to learn from. **One row per player per season.**

| Column | Type | Meaning |
|---|---|---|
| `season` | year | Season, 2018 on |
| `player_id` | number | ESPN's id. Blank if a player in the ADP list couldn't be matched to ESPN |
| `player` | text | Player's name |
| `position` | text | QB, RB, WR, TE, K or D/ST |
| `projected_points` | number | ESPN's preseason points projection. **Blank for 2023 and 2026** (ESPN overwrote them) and for players ESPN didn't project |
| `rotowire_points` | number | RotoWire's projected PPR points, from Sleeper. **2025 on only**: the older ones were updated during the season, so they show some of what happened. Kept as first saved once games start. **2025's and 2026's were first saved in December 2026**, so they may show some of what happened too |
| `actual_points` | number | Points in ESPN's public PPR game through week 17 (week 16 before 2021). Scored like our league for QB, RB, WR and TE |
| `adp` | number | Average draft position (see **ADP**). Blank if he wasn't being drafted |
| `adp_source` | text | Whose ADP it is: `Fantasy Football Calculator`, or `Sleeper` for a coming season the first has nothing for yet |
| `adp_rank` | number | His place in ADP order (see **ADP rank**). Blank if no ADP |
| `nfl_team` | text | His NFL team **on the day step 1 ran**, even for old seasons, so use it only for the newest one. Blank if no ADP |
| `season_over` | true/false | True once the season's fantasy weeks are all played, so points are final |

### `data/1_weekly_points.csv`

Points by week, for playing a mock draft through a season in the app. **One row per
player per week, for each season our league has drafted.** Weeks he neither played
nor was projected for are left out.

| Column | Type | Meaning |
|---|---|---|
| `season`, `week` | number | Season and NFL week |
| `player_id` | number | ESPN's id |
| `position` | text | QB, RB, WR, TE, K or D/ST |
| `projected` | number | ESPN's projection for that week, before the game. 0 if he was off or out |
| `points` | number | Points he scored. 0 for weeks not played yet |

### `data/1_board_snapshots.csv`

Dated copies of the coming season's ADP and projections, so the board can
be rebuilt as it stood on draft day. Each run of step 1 adds one before that
season's games start; a second run on the same day replaces that day's copy.
Starts with 2027: earlier seasons can't be recovered. **One row per player per
copy.**

| Column | Type | Meaning |
|---|---|---|
| `season`, `player_id`, `player`, `position`, `adp`, `adp_rank`, `projected_points`, `rotowire_points` | | As in `1_adp_and_projections.csv`, on the day of the copy |
| `snapshot_date` | date | The day step 1 made the copy |

---

## Step 2: `scripts/2_get_standings.py`

### `data/2_league_standings.csv`

How every team finished. **One row per team per season.**

| Column | Type | Meaning |
|---|---|---|
| `season` | year | Season |
| `season_over` | true/false | True once ESPN has a final place for every team |
| `owner` | text | Team's owner (see **owner**) |
| `team_name` | text | The team's name that season |
| `wins`, `losses`, `ties` | number | Regular-season record. 15 games in 2022, 14 since |
| `points_for` | number | Fantasy points the team scored in the regular season |
| `points_against` | number | Fantasy points scored against it in the regular season |
| `regular_season_place` | number | ESPN's playoff seed at the end of the regular season, 1-12 |
| `made_playoffs` | true/false | True if the team played in the winners' bracket. Taken from the bracket, not the seed: in 2025 ESPN seeded a consolation team 6th and the team that really got in 7th. Before the playoffs start, the top 6 seeds |
| `final_place` | number | Place after the playoffs, 1-12. 1 = champion. Blank until `season_over` |

### `data/2_league_matchups.csv`

Every game, playoffs included. **One row per team per week**, so each game
appears twice: once from each side. A week still being played is left out.

| Column | Type | Meaning |
|---|---|---|
| `season` | year | Season |
| `week` | number | ESPN's matchup week. The regular season is weeks 1-15 in 2022, 1-14 since |
| `game` | text | `regular`, `playoffs` (the winners' bracket) or `consolation` (every other playoff-week game, including 3rd and 5th place) |
| `owner` | text | Team's owner (see **owner**) |
| `team_name` | text | The team's name that season |
| `points` | number | The team's score that week. Blank on a bye |
| `opponent` | text | The opposing team's owner. Blank on a bye |
| `opponent_points` | number | The opponent's score. Blank on a bye |
| `result` | text | `W`, `L`, `T`, or `bye` (a top seed's first playoff week) |

Its regular-season weeks add up to the wins and points in
`2_league_standings.csv`.

---

## Step 3: `scripts/3_analyze_drafts.py`

### `output/3_draft_grades.csv`

Each team's draft grades. **One row per team per season**, by season, then
ADP place.

| Column | Type | Meaning |
|---|---|---|
| `season` | year | Season |
| `season_over` | true/false | False while points, and so results, can still change |
| `owner` | text | Team's owner (see **owner**) |
| `team_name` | text | The team's name that season |
| `slot` | number | Draft position, 1-12 (the team's first overall pick) |
| `adp_grade` | text | A-F: did the team get players later than ADP says they go? |
| `adp_score` | number | The same grade as 1-10. 5.5 is that season's average; every 2 points is one standard deviation |
| `adp_place` | number | Rank among that season's 12 teams on the ADP grade. 1 = best |
| `result_grade` | text | A-F: did its players score more than those picks normally return? |
| `result_score` | number | The same grade as 1-10, scaled like `adp_score` |
| `result_place` | number | Rank among that season's 12 teams on the results grade. 1 = best |
| `actual_lineup_points` | number | Season points of the best starting lineup (QB, 2 RB, 2 WR, TE, FLEX, D/ST, K) the team could make from the players it drafted, using full-season totals |
| `optimal_lineup_points` | number | The same for the team's roster in the league-wide hindsight redraft (its `optimal_pick` players). Every team redrafts, so this can be below `actual_lineup_points` |

### `output/3_draft_picks.csv`

Every real pick, with the optimal pick at that spot beside it. **One row per
pick**, by season, then overall pick. The `optimal_` columns come from
redrafting the whole league in hindsight: see **How the optimal draft works** in
[draft-grades.md](draft-grades.md).

| Column | Type | Meaning |
|---|---|---|
| `season` | year | Season |
| `owner` | text | Team's owner (see **owner**) |
| `team_name` | text | The team's name that season |
| `slot` | number | Draft position, 1-12 |
| `round`, `overall_pick` | number | When the pick was made |
| `player` | text | Who the team took |
| `position` | text | His position |
| `adp` | number | His ADP. Blank if he wasn't being drafted |
| `adp_rank` | number | His place in ADP order. Compare it with `overall_pick` |
| `projected_points` | number | ESPN's preseason projection. Blank for 2023 and 2026, and for players without one |
| `actual_points` | number | His points that season |
| `in_best_lineup` | true/false | True if he's in the best starting lineup of that roster (see `actual_lineup_points`) |
| `value` | number | His points above replacement that season, 0 at worst: a bust gets dropped for someone off waivers |
| `pick_value` | number | The usual value of the pick: what players taken around there have returned above replacement since 2018 |
| `adp_gain` | number | Points gained or lost against ADP: the usual value of his ADP rank minus that of the pick used on him. Above 0 is a bargain, below 0 a reach. A player with no ADP counts as going just after the last one with ADP |
| `result_gain` | number | `value` minus `pick_value`. Above 0, he returned more than the pick normally does |
| `optimal_pick` | text | Who the team should have taken at this pick in the league-wide hindsight redraft. Each player goes once |
| `optimal_position` | text | His position |
| `optimal_points` | number | His points that season |

---

## Step 4: `scripts/4_league_tendencies.py`

League-wide numbers (positions by round, when positions go, reaches against
ADP, common openings, how each strategy did) are printed when it runs, not
saved.

### `output/4_team_drafts.csv`

The shape of each draft, and how it turned out. **One row per team per
season.**

| Column | Type | Meaning |
|---|---|---|
| `season` | year | Season |
| `owner` | text | Team's owner (see **owner**) |
| `team_name` | text | The team's name that season |
| `slot` | number | Draft position, 1-12 |
| `opening` | text | Positions of the first four picks in order, e.g. `WR-RB-RB-WR` |
| `strategies` | text | Every strategy the draft matches, separated by `;` (rules in [league-tendencies.md](league-tendencies.md)). Blank if none |
| `first_qb_round`, `first_rb_round`, `first_wr_round`, `first_te_round`, `first_k_round`, `first_dst_round` | number | Round the team took its first player at that position |
| `qbs`, `rbs`, `wrs`, `tes` | number | How many players it drafted at that position |
| `picks_before_adp` | number | The median picks before ADP of its QB, RB, WR and TE picks. Above 0: it reached |
| `adp_score`, `result_score` | number | Its 1-10 grades, from `3_draft_grades.csv` |
| `lineup_points` | number | `actual_lineup_points` from `3_draft_grades.csv` |
| `wins` | number | Regular-season wins, from `2_league_standings.csv` |
| `made_playoffs` | true/false | From `2_league_standings.csv` |
| `final_place` | number | 1 = champion. Blank until the season is over |

### `output/4_owner_profiles.csv`

Each owner's habits across seasons. **One row per owner** with drafts in two or
more seasons. Owners with one season are left out, but are still in the other
step 4 files. Averages are over the owner's seasons, so a current season that
isn't over is included.

| Column | Type | Meaning |
|---|---|---|
| `owner` | text | The owner (see **owner**) |
| `seasons` | number | How many seasons they drafted in |
| `usual_start` | text | Their most common first two picks, and in how many seasons, e.g. `WR-RB (3 of 5)` |
| `strategies` | text | Each strategy their drafts matched and in how many seasons, most often first, e.g. `Late QB 3/5; Early TE 1/5`. Blank if none ever matched |
| `first_qb_round` ... `first_dst_round` | number | Average round of their first pick at each position |
| `qbs`, `rbs`, `wrs`, `tes` | number | Average number drafted at each position per season |
| `picks_before_adp` | number | The median picks before ADP of all their QB, RB, WR and TE picks, all seasons together. Above 0: they reach; below 0: they wait |
| `repeat_players` | text | Up to three QB, RB, WR or TE they drafted in more than one season, with how many, e.g. `Travis Etienne Jr. (3)`. Blank if none |
| `adp_score`, `result_score` | number | Average 1-10 grades |
| `wins` | number | Average regular-season wins (2022 had one more game) |
| `playoffs` | text | Seasons they made the playoffs, e.g. `2 of 5` |
| `titles` | number | Championships won |
| `summary` | text | Their clearest habits in one line, e.g. *"waits on QB (round 7); reaches about 3 picks ahead of ADP"*. What makes it in is in [league-tendencies.md](league-tendencies.md) |

---

## Step 6: `scripts/6_early_pick_busts.py`

How often early picks bust, the warning signs, and the checklist are printed,
not saved. A **bust** is a round 1-3 pick (top 36 by ADP) who finished 12 or
more places worse at his position than he was drafted: drafted as RB6, finished
RB18 or worse ([early-pick-busts.md](early-pick-busts.md)).

### `data/6_nfl_player_seasons.csv`

Each NFL player's regular season, from [nflverse](https://github.com/nflverse),
2016 on. **One row per player per season.** Rewritten every run. The current
season's numbers keep changing until it's over.

| Column | Type | Meaning |
|---|---|---|
| `season` | year | NFL season |
| `gsis_id` | text | nflverse's player id |
| `name` | text | Player |
| `position` | text | nflverse's position (can differ from ESPN's, e.g. `FB`) |
| `first_team`, `team` | text | His team in his first game that season, and the team he played the most games for |
| `games` | number | Regular-season games he played |
| `ppr_points` | number | Full-PPR points (nflverse's scoring, close to ESPN's) |
| `carries`, `receptions`, `targets` | number | Season totals |
| `target_share` | number | Average share of his team's targets per game, 0-1 |
| `season_games` | number | The most games any team played that season (16 before 2021, then 17) |
| `ppg` | number | `ppr_points` per game played |
| `espn_id` | number | ESPN's player id: joins `player_id` in the step 1 files. Blank if nflverse has no match |
| `birth_date` | date | Birth date |
| `rookie_season` | year | His first NFL season |

### `data/6_nfl_bye_weeks.csv`

From nflverse's NFL schedule. **One row per NFL team per season.**

| Column | Type | Meaning |
|---|---|---|
| `season` | year | NFL season, 2016 on |
| `nfl_team` | text | Team, as nflverse writes it (the Rams are LA) |
| `bye` | number | The week the team is off |

### `output/6_early_pick_watch_list.csv`

Players likely to go in rounds 1-3 of the next draft, with their warning signs.
**One row per player.** Before that season's ADP exists, it's last season's top
36 by ADP plus last season's starters by points per game (QB12, RB24, WR24,
TE12), and the signs that need a draft cost are left out. Once step 1 has the new
season's ADP, it's that season's top 36.

| Column | Type | Meaning |
|---|---|---|
| `season` | year | The draft it's for |
| `player_id` | number | ESPN's player id |
| `player`, `position` | text | Player and ESPN position |
| `adp_rank` | number | His ADP rank for this draft. Only once step 1 has this season's ADP |
| `last_adp_rank` | number | His ADP rank last season. Blank if he wasn't in the top 36 |
| `age` | number | Age on 1 September of the season |
| `last_season_ppg_rank` | number | Last season's place at his position by points per game, among players with 6+ games. Blank if he played fewer |
| `games_last_season` | number | Games he played last season |
| `games_missed_last_two` | number | Games he missed over the last two seasons |
| `red_flags` | number | How many warning signs he has |
| `key_signs` | number | How many of his signs are ones that went with more busts in the past (the "mark down" and "tiebreaker" signs step 6 prints) |
| `warning_signs` | text | Every warning sign he has, separated by `;` |

---

## Step 7: `scripts/7_build_draft_board.py`

### `data/7_players_taken.json`

Written by the app's Draft board page, not by a step, so a refresh mid-draft
doesn't lose anything: your draft slot (`slot`, and `slots` by season), whether
you're in Live draft, the season you chose (`season`, blank for the newest), and each
season's picks: a list of who went at each pick, from pick 1, blank where nobody
is marked yet. Yours are the ones that fall to your slot. `follow` is whether the
page follows ESPN's picks, and `league` the ESPN league it reads (blank = ours).
**Clear all** on the page empties a season's picks. `undo` holds the picks before
each of your last 20 changes, by season. `plan` holds your plan by season and
round: the `positions` you want (empty for no choice) and the `players` you want,
favorite first. Two picks in a row are saved under the first one's round.

### `output/7_draft_board.csv`

The app's Draft board page reads this. **One row per player with ADP, per
season**, by season then ADP rank.

What a player might return comes from **similar players**: those at his position
with a nearby ADP in other finished seasons, within 3 places at his position, or
30% of his place if that's wider (RB15 is compared with RB11-RB19). It uses only
cost and position, so a rookie is judged the same way a veteran is. A season is
always left out of its own values, so the 2024 board doesn't know how 2024 went.
Values are points above a free pickup, 0 at worst, on today's 17-week scale.
Kickers and defenses have a cost but no values: ESPN's public scoring doesn't
match ours for them.

| Column | Type | Meaning |
|---|---|---|
| `season` | year | The draft it's for |
| `season_over` | true/false | True once the season's points are final. The results columns are blank until then |
| `player_id` | number | ESPN's player id |
| `player`, `position` | text | Player and ESPN position |
| `bye` | number | His bye week, from the team he started the season with. Blank for past seasons if he didn't play, and for defenses |
| `adp`, `adp_rank` | number | See **ADP** and **ADP rank** |
| `adp_source` | text | As in `1_adp_and_projections.csv` |
| `round` | number | The round his ADP rank falls in, in a 12-team draft |
| `adp_pos_rank` | number | His place at his position by ADP: 6 = RB6. His **cost** |
| `projected_points` | number | ESPN's preseason projection. Blank for 2023 and 2026 |
| `rotowire_points` | number | RotoWire's projection, 2025 on. The app shows it for a season with none of ESPN's |
| `last_year_points` | number | His points the season before. Blank for rookies and for 2018 |
| `proj_rank` | number | His place at his position by projection, among everyone projected: ESPN's, or RotoWire's for a season with none of ESPN's (2026). Blank for 2023 |
| `proj_vs_cost` | number | `proj_rank` minus `adp_pos_rank`. 6 or more means he's projected well below his cost, the one warning sign that went with busts |
| `tier` | number | His tier at his position, 1 = best. A tier holds players within 20 points of the best `value_avg` in it. Past players in the same tier were close to a coin flip against each other (54%) |
| `value_avg` | number | Average value of similar players, smoothed so a cheaper player at a position is never worth more than a dearer one |
| `value_high` | number | High end: the 90th percentile of similar players, smoothed the same way |
| `useful_rate` | number | Share of similar players who beat a free pickup, 0-1 |
| `bust_rate` | number | Share of similar players who busted (finished 12+ places below their cost at their position), 0-1 |
| `similar_players` | number | How many players those numbers come from |
| `rookie` | true/false | His first NFL season. Before a season's games, a player with no NFL stats at all counts as a rookie |
| `age` | number | Age on 1 September of the season |
| `red_flags` | number | How many of step 6's warning signs he has |
| `warning_signs` | text | Those signs, short, separated by `,` |
| `proj_lower`, `proven` | 1/0 | Two signs on their own: he's projected 6+ places below his cost, and he finished at or above his cost last season in 14+ games. Blank where unknown |
| `actual_points` | number | His points that season |
| `value` | number | His points above a free pickup that season, 0 at worst, on the same scale |
| `finish_rank` | number | His place at his position by points |
| `bust` | true/false | True if he finished 12+ places below his cost at his position |

### `output/7_mock_drafts.csv`

One row per mock draft you saved from the app's live draft. Saving the same team again
replaces its row. The columns from `wins` on are blank for a season that hasn't been
played.

| Column | Type | Meaning |
|---|---|---|
| `saved_at` | date and time | When you saved it |
| `owner`, `season`, `slot` | text, year, number | Whose mock it is, the draft's season and the draft slot |
| `note` | text | Your note |
| `players` | JSON list | Your team in draft order |
| `expected_extra_points` | number | Extra points your starters are expected to bring, by what players at their cost have returned |
| `expected_place` | number | Where that ranks among the 12 teams. Not a forecast: the suggestions aim for the same number |
| `wins`, `losses`, `ties` | number | Your record with this team on our real schedule |
| `points_for`, `points_against`, `points_per_week` | number | Regular season points, and your average a week |
| `fair_wins` | number | Wins to expect from an average schedule |
| `place`, `finish` | number, text | Regular season place, and how the playoffs ended |
| `weeks_played` | number | The last week counted |
| `real_draft_points_per_week`, `vs_real_draft` | number | The same for your real draft, and how much better this mock did |
| `picks_marked_by_hand` | number | Other teams' picks you changed from what they really did |

### `output/7_draft_plans.csv`

One row per plan you saved from the app's planning screen. Saving the same plan again
replaces its row.

| Column | Type | Meaning |
|---|---|---|
| `saved_at`, `owner`, `season`, `slot`, `note` | | As in `7_mock_drafts.csv` |
| `players` | JSON list | Everyone on the plan, in round order, favorite first |
| `round_1` to `round_14` | text | What you want in that round: positions, then players. Two picks in a row are planned together, so both rounds say the same |

---

## Step 8: `scripts/8_after_the_draft.py`

Regular season only. How the split works is in [after-the-draft.md](after-the-draft.md).

### `data/8_weekly_rosters.csv`

**One row per player per team per week.**

| Column | Type | Meaning |
|---|---|---|
| `season`, `week` | number | Season and week |
| `owner` | text | Who had him when the week ended |
| `player_id`, `player` | number, text | ESPN's id and his name |
| `slot` | text | `starter`, `bench` or `injured reserve` |
| `points` | number | Points he scored that week, started or not |

### `data/8_transactions.csv`

**One row per player added or dropped.** Trades aren't here: ESPN often lists them
without the players.

| Column | Type | Meaning |
|---|---|---|
| `season`, `week` | number | Season, and the week ESPN filed it under |
| `owner` | text | Who made the move |
| `move` | text | `add` or `drop` |
| `how` | text | `waivers` or `free agent` |
| `player_id` | number | ESPN's id |

### `output/8_weekly_split.csv`

**One row per team per week.** `drafted` + `trades` + `pickups` + `lineup_calls` +
`adjustment` = `points`.

| Column | Type | Meaning |
|---|---|---|
| `season`, `week`, `owner` | | Season, week and owner |
| `drafted` | number | What the players it drafted would have scored, starting those ESPN projected highest |
| `trades` | number | Points its trades added |
| `pickups` | number | Points its pickups and drops added |
| `lineup_calls` | number | Points from who the owner started, against ESPN's projections |
| `adjustment` | number | ESPN's score minus the starters' points. Almost always 0; probably the commissioner's changes |
| `points` | number | What the team really scored |
| `best_lineup` | number | The best its roster could have scored, knowing the results |
| `started` | text | Players started that the projections would have sat, with their points. Blank if none |
| `espn_had` | text | Who the projections would have started instead. Blank if none |

### `output/8_trades.csv`

**One row per player per side of a trade**, so each traded player has two.

| Column | Type | Meaning |
|---|---|---|
| `season`, `week` | number | Season, and the first week he was on the new team |
| `owner`, `partner` | text | Whose side this row is, and the other team |
| `side` | text | `got` or `gave` |
| `player_id`, `player`, `position` | | The player |
| `points_after` | number | What he scored in the rest of the regular season, for anyone |
| `lineup_effect` | number | Points all the owner's trades that week added to the team's lineups over the rest of the regular season. The same on every row of that owner and week, so don't add it up by player |
