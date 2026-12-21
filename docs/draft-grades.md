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

The whole league redrafts in the real draft order, every team knowing how the
season turned out. Each player can be taken only once, so it reads like a real
draft: what should have happened.

At each pick, the team on the clock takes the player who adds the most to its
starting lineup (QB, 2 RB, 2 WR, TE, FLEX, D/ST, K). Value is points above
replacement, so a 300-point RB counts for more than a 300-point QB. If nobody
improves the lineup, it fills an empty starting spot, or else takes the most
valuable RB, WR or TE left for the bench. With its last picks it fills any
starting spot still empty.

There's no ADP limit: anyone left can go at any pick. The one exception is
kickers and defenses, which can't go before round 10, since no league takes
them sooner. (A one-round ADP limit was tried: in a full redraft it left each
pick with only the busts nobody wanted, and early slots beat late ones by
about 400 lineup points.)

The result is `optimal_pick` in `3_draft_picks.csv`, one per real pick. Every
team drafts smarter, not only yours, so a team's redraft can score less than
its real draft did. Each team takes the best player for it now, rather than
planning its later picks.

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
