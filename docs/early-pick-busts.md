# Early-pick busts (step 6)

Step 5 found that how a team's round 1-3 picks turn out goes with points and
wins, and nothing chosen on draft night does. Step 6 asks: which early picks
bust, and can you see it coming?

## What a bust is

A **bust** is an early pick who finished **12 or more places worse at his
position than he was drafted**. Drafted as RB6, he busts if he finishes RB18 or
worse; drafted as WR20, if he finishes WR32 or worse. It measures a player
against what he cost, so a first-rounder who finishes RB13 busts while a
third-rounder who finishes RB30 doesn't.

- **Early pick**: the top 36 by ADP, rounds 1-3 of a 12-team draft. In our
  league, rounds 1-3 of our draft.
- **Cost**: his place at his position by ADP (the 6th RB by ADP = RB6). In our
  league, the order players went in our draft (the third RB taken = RB3).
- **Finish**: his place at his position by full-PPR points over the season.
- **Cause**: an *injury* bust missed 4 or more games; a *play* bust was there
  and fell short.

Step 5 also shows **severe busts**: early picks who finished below replacement
level (worse than what was on waivers). They are rarer and cost more.

## The data

- **Early picks**: every top-36 player by ADP since 2018 (Fantasy Football
  Calculator ADP and ESPN points, from step 1). Finished seasons only: 288
  picks through 2025.
- **History**: age, games, usage and team by season from
  [nflverse](https://github.com/nflverse), joined on ESPN's player id.

## The warning signs

Each sign is fixed in advance, not tuned to the data, and uses only what's known
before the draft.

| Sign | Rule |
|---|---|
| Past his prime | Age on 1 September at least RB 28, WR 30, TE 30, QB 35 |
| Rookie | His first NFL season |
| Missed 4+ games last season | Season games minus games played |
| Missed 8+ games over two seasons | The last two seasons together |
| Costs above last season's finish | His cost is 6+ places better than last season's points-per-game place (6+ games) |
| Career year | Last season's points per game were 25%+ above the season before |
| Changed teams | Different team in week 1 than last season |
| 300+ touches | RB with 300+ carries plus catches last season |
| Projected below cost | His preseason projection ranks him 6+ places below his cost |
| *Proven (green)* | Finished at or above his cost last season, in 14+ games |

**Projected below cost** uses ESPN's last preseason projection, which includes news
up to the season's start (a player hurt in late August is projected at 0). Step 6
prints the result without those players too. On draft day, use the projection from
that day.

For a season with none of ESPN's, the watch list and the draft board use RotoWire's.
The test leaves those seasons out: RotoWire's 2026 projections were first saved that
December, so they may already show injuries from the season.

## The tests

- **Bust rate with vs without** each sign, among finished seasons.
- **p**: the bust results shuffled 10,000 times within each season; how often
  the gap is as big by chance.
- **q**: p adjusted for testing ten signs at once (Benjamini-Hochberg).
- **Checklist**: *mark down* if q < 0.10; *tiebreaker* if p < 0.25 and the sign
  goes with more busts; otherwise no clear evidence.
- **Do they add up?** The bust rate by number of red flags, and a ridge logistic
  model on every flag and position, fit with one season left out and tested on
  it, season by season. It's scored by how often it ranks a bust above a non-bust
  (AUC: 50% is a coin flip) and against guessing the average bust rate (Brier
  skill: 0% is no better).

## What it found (2018-2025)

- A third of early picks bust, about 12 a year, and about seven in ten busts are
  injuries.
- A projection ranking a player well below his ADP is the one sign that
  clears the bar: most of those players busted.
- Age past the prime, an RB's heavy workload, and a cost above last season's
  finish each go with more busts, but could be chance.
- Missing games last season, being a rookie, changing teams and coming off a
  career year don't go with more busts.
- Together the signs sort busts from non-busts only a little better than a coin
  flip. Injuries are most of the busts and are hard to see coming. Use the signs
  to choose between players at the same ADP, not to fade a player outright.

Rerun step 6 when step 1 has the new season's ADP (late summer) for the full
watch list, and after each season to add 36 more picks.
