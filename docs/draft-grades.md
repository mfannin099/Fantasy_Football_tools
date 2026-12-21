# The CSVs and how drafts are graded

## Columns

### `output/3_draft_picks.csv`

Made by step 3, `scripts/3_analyze_drafts.py`. Every pick appears twice, once
for each `draft`: who the team really took, then on the next row who it should
have taken with that pick. Filter on `draft` before adding anything up.

| Column | Meaning |
|---|---|
| `season` | Year |
| `draft` | `actual` or `optimal` |
| `owner`, `team_name` | Use `owner` to follow someone across years; team names change |
| `slot` | Draft position, 1-12 |
| `round`, `overall_pick` | When the pick was made |
| `player`, `position` | Who was taken |
| `adp` | Average draft position. Blank if he wasn't being drafted |
| `adp_rank` | His place in ADP order (1 = first). Compare this with `overall_pick` |
| `projected_points` | ESPN's preseason projection. **Blank for 2023 and 2026**: ESPN has overwritten them |
| `actual_points` | Points in the weeks our league played |
| `in_best_lineup` | True if he's in the roster's best starting lineup for the season |
| `adp_gain` | Value gained (or lost) against ADP, in points. Above 0 is a bargain, below 0 a reach |
| `result_gain` | How much more (or less) he returned than the pick normally does, in points |

### `output/3_draft_grades.csv`

Also made by step 3. One row per team and season.

| Column | Meaning |
|---|---|
| `season_over` | False while results can still change |
| `adp_grade`, `adp_score`, `adp_place` | Grade against ADP: letter, 1-10, and 1st-12th that year |
| `result_grade`, `result_score`, `result_place` | The same, for how the players turned out |
| `actual_lineup_points` | Season points of the best lineup from the team's real draft |
| `optimal_lineup_points` | The same, for its optimal draft |

## How the grades work

| Grade | Question it answers |
|---|---|
| **ADP grade** (the main one) | Did you get players later than they usually go? |
| **Results grade** | Did your players then beat what your picks normally return? |

They're separate because a good decision can still turn out badly.

1. **Put a value on every spot in the draft.** Players since 2018 show how many
   points above a free pickup each ADP rank really returns: about 107 for the
   first pick, 61 at pick 24, 28 at pick 60 and 8 at pick 160. So a reach in
   round 1 costs far more than the same reach in round 12.
2. **Grade each pick.** `adp_gain` is the value of the player's ADP rank minus the
   value of the pick. `result_gain` is the points above a free pickup he really
   scored, minus the value of the pick. A bust counts as 0, not less.
3. **Add up each team and compare it with that year's other 11.** 5.5 is average
   and every 2 points is one standard deviation, limited to 1-10.

| Letter | A | B | C | D | F |
|---|---|---|---|---|---|
| Score | 8 or more | 6.5-7.9 | 4.5-6.4 | 3-4.4 | under 3 |

## How the optimal draft works

One team drafts knowing how the season turned out, while the other 11 make the
picks they really made. It can take anyone not yet picked, including players
nobody drafted, and aims for the starting lineup with the most season points.
Every team is solved on its own, so the same player can be in several optimal
drafts. It's a ceiling, not something anyone could have planned.

## What it shows so far

- **A good ADP grade hasn't meant a good result.** Over 60 drafts, teams with
  better ADP grades did slightly worse (correlation -0.34). That's most likely
  chance: results vary about five times as much as ADP gains do.
- **Single bargains did pay off a little.** In rounds 1-9, players taken 13 or more
  picks after their ADP beat the pick's usual return by 7 points. Players taken
  4-12 picks early fell 10 short.

## Limits

- 2026's ADP was collected September 8-15, so it may include week 1 news that
  nobody had on draft day.
- A player with no ADP is graded as if he went right after the last player who
  has one. Most are late kickers and defenses.
- Weekly lineups, byes, trades and waiver pickups aren't counted, and neither are
  roster needs.
