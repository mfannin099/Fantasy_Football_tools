# How drafts are graded (step 3)

Every column of `output/3_draft_grades.csv` and `output/3_draft_picks.csv` is
described in the [data dictionary](data-dictionary.md). This page explains how
the grades and optimal drafts are worked out.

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

One team redrafts knowing how the season turned out, while the other 11 make
the picks they really made. It aims for the starting lineup with the most
season points. At each of its picks a player counts as an option if:

- he was still on the board in the real draft, and
- his ADP rank is no more than one round (12 picks) after the pick, so it
  wouldn't have been a wild reach. Players who fell past their ADP count too.

Players with no ADP count only in the last round. Kickers and defenses have no
ADP limit. The player the team really took is always an option at that pick,
so the optimal draft is never worse than the real one.

The result is `optimal_pick` in `3_draft_picks.csv`, one per real pick. Every
team is solved on its own, so the same player can be in several optimal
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
