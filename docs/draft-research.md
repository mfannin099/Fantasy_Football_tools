# How the pros analyze drafts, and what that means for a 2027 draft tool

Researched December 2026. The goal is a tool that gives Matt the best draft
plan from any of the 12 slots in 2027.

**League settings** (from ESPN, the same every season since 2022): 12 teams,
full PPR, QB, 2 RB, 2 WR, TE, FLEX (RB/WR/TE), D/ST, K. 14 rounds since 2024.

## The short version

1. Judge a player by points above a free replacement at his position, not by
   total points.
2. Judge a pick against what that draft spot normally returns, and keep the
   quality of the decision separate from how it turned out.
3. No position strategy wins every year. The best plan depends on who is
   likely to be left at your next pick, so the tool should simulate drafts
   rather than follow a fixed rule such as "Zero RB".

## How they value players before a draft

**Value-based drafting** is the standard method. FantasyPros describes three
versions, which differ only in the player you compare against
([FantasyPros][vbd]):

| Measure | Compared with | Useful for |
|---|---|---|
| VORP | the best player left on waivers | overall worth |
| VOLS | the last starter at the position | worth to a starting lineup |
| VONA | the best player likely to be there at your next pick | deciding now or later |

`fftools/value.py` already does a version of VOLS. **VONA is the missing piece**,
and it is the one that depends on your draft slot. The same article warns that
projections are middle-of-the-road guesses, so they undersell players with a
high ceiling.

**What analysts recommended for 2026:**

| | ESPN, [Mike Clay][clay] | [Footballguys][fbg] | [Draft Sharks][ds] (12-team PPR, our lineup) |
|---|---|---|---|
| RB | At least one in rounds 1-2; wary from round 5 | Don't force one early; buy in rounds 5-8 | RB or WR in round 1 depending on slot |
| WR | The top names cost a first-round pick; useful depth lasts past round 7 | Prioritize early | WRs lead rounds 2-5 from the first few slots |
| QB | Rounds 5-6, or wait until 8-9 | Wait | Rounds 6-9 |
| K, D/ST | Last two picks | - | Last rounds |

They openly disagree about middle-round running backs. Footballguys and Draft
Sharks are partly paywalled, so those columns are incomplete.

## How they look back on a draft

- **Against expectation, not raw finish.** PFF's Nathan Jahnke grades his own
  calls only where he differed from average draft position (ADP). He uses
  points per game, because injuries are hard to predict, and doesn't credit
  himself for a breakout caused by someone else's injury ([PFF][pff]).
- **Hit and bust rates by round.** The Fantasy Footballers compare finish with
  draft cost. In their 2016-2020 study of RBs from rounds 3-7, more than half
  finished below their cost ([RB study][rb]).
- **Strategy win rates.** Best-ball analysts track how often each roster type
  advances. Zero RB teams with 5-7 RBs advanced 23-25% of the time in 2022 but
  only 8-9% in 2024, against an average of 16.7% ([FantasyPros][zrb]). That is
  half PPR with no waivers, so it shows how much strategies swing from year to
  year, not what to do in our league.

### How our league compares

From `scripts/draft_strategy.py`, 2022-2026 (2026 still in progress). "Hit"
means the player was worth starting; "value" is points above replacement.

| Rounds | RB hit | WR hit | RB value | WR value | QB value | TE value |
|---|---|---|---|---|---|---|
| 1-2 | 84% | 81% | 86 | 79 | - | - |
| 3-4 | 58% | 67% | 36 | 39 | 58 | 43 |
| 5-6 | 47% | 57% | 27 | 27 | 19 | 28 |
| 7-9 | 31% | 43% | 16 | 17 | 25 | 24 |
| 10-14 | 12% | 27% | 5 | 9 | 23 | 17 |

- **QB: early or late, not the middle.** Rounds 5-6 returned less than rounds
  10-14. The Fantasy Footballers reached the same conclusion in 2018 from
  different drafts ([QB study][qb]).
- **RB and WR are worth about the same through round 9.** After round 2, RBs
  miss more often, but their hits are bigger.
- These groups are small (11-26 picks each for QB and TE), so treat them as
  hints.

## Which data can be trusted

This was checked against our five real drafts. Correlations run from 0 (no
relationship) to 1 (same order).

| Source | Finding | Use it? |
|---|---|---|
| [Fantasy Football Calculator][ffc] ADP, 12-team PPR | All five seasons, from just before or around week 1. Correlates 0.92-0.95 with our real picks, typically 10-13 picks off | **Yes.** Free to use with credit |
| ESPN PPR rank | 0.96 with our picks in 2025 and 2026; 2022-2024 are missing or overwritten | Yes, if saved on draft day |
| ESPN season projections | Look like preseason numbers for 2022, 2024 and 2025. Broken for 2023; 2026 now shows only the rest of the season | Yes, if saved on draft day |
| ESPN ADP | Overwritten (everyone is 170 for 2025 and 2026) | No |

- **Our league drafts very close to ESPN's list**, so who will be left at each
  pick is fairly predictable.
- **Projections ranked RBs and WRs slightly better than ADP** in all three
  usable seasons, but not QBs and TEs every time. In 2025 neither source had
  any skill at QB or TE.
- **Projections run high.** In 2024 and 2025, drafted RBs and WRs scored 12-28%
  less than projected on average, so the tool must scale them down.

## Proposed tool

1. **Value.** Start from projections, scale them to what players at that
   position and draft range really scored, and convert to points above
   replacement. Keep the spread of outcomes, not just the average.
2. **Availability.** Simulate the other 11 teams picking from ADP with its
   normal spread, nudged toward ESPN's list.
3. **Decision.** At each of Matt's picks, try each sensible option, simulate
   the rest of the draft many times, and keep the one whose final starting
   lineup scores best on average.
4. **Output.** For each slot 1-12: a round-by-round plan with a main target,
   fallbacks, and the chance each is still there. Later, a live mode that
   updates as real picks come in.

**Prove it before trusting it.** Replay 2022-2026 using only what was known
before each draft. Compare the tool with Matt's real teams, the league average,
and simply taking the best ADP available. If it can't beat the ADP approach,
it isn't adding anything. Five seasons is a small test, so a narrow win won't
prove much.

`scripts/optimal_draft.py` stays useful as the ceiling: it shows the best
draft with perfect hindsight, which no plan can reach.

**Timing**
- *Now:* build and test on past seasons.
- *Summer 2027:* load 2027 ADP and projections.
- *Draft day 2027:* save ESPN's ranks and projections **before** the draft.
  ESPN overwrites them during the season, and they can't be recovered.

[vbd]: https://www.fantasypros.com/2025/06/fantasy-football-draft-strategy-value-based-drafting-vorp-vols-vona
[clay]: https://www.espn.com/fantasy/football/story/_/id/49473842/2026-fantasy-football-draft-strategy-how-draft
[fbg]: https://www.footballguys.com/article/2026-comprehensive-guide-to-dominate-your-league-fantasy-football-guide
[ds]: https://www.draftsharks.com/article/fantasy-football-draft-guide
[pff]: https://www.pff.com/news/fantasy-football-season-in-review-what-nathan-jahnke-got-right-and-wrong-2025
[rb]: https://www.thefantasyfootballers.com/articles/are-we-good-at-drafting-mid-rounds-rbs-fantasy-football/
[qb]: https://www.thefantasyfootballers.com/articles/fantasy-football-studying-the-positional-draft-value-of-qbs/
[zrb]: https://www.fantasypros.com/2025/06/best-ball-draft-strategy-advice-zero-rb-fantasy-football
[ffc]: https://help.fantasyfootballcalculator.com/article/42-adp-rest-api
