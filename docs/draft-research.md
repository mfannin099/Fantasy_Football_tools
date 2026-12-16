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
   likely to be left at your next pick, so the tool simulates drafts rather than
   following a fixed rule such as "Zero RB".
4. Average draft position (ADP) is very hard to beat. Our tool ties with it, so
   use it to prepare and as a second opinion, not as a guaranteed edge.

## How they value players before a draft

**Value-based drafting** is the standard method. FantasyPros describes three
versions, which differ only in the player you compare against
([FantasyPros][vbd]):

| Measure | Compared with | Useful for |
|---|---|---|
| VORP | the best player left on waivers | overall worth |
| VOLS | the last starter at the position | worth to a starting lineup |
| VONA | the best player likely to be there at your next pick | deciding now or later |

`fftools/value.py` does a version of VOLS. VONA is the one that depends on your
draft slot, and it's what the simulator adds. The same article warns that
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

## How drafts are graded

`scripts/draft_grades.py` gives every team two grades per season, following the
rule above: judge the decision separately from how it turned out.

| Grade | Question it answers |
|---|---|
| **ADP grade** (the main one) | Did you get players later than they usually go? |
| **Results grade** | Did your players then beat what your picks normally return? |

1. **Put a value on every spot in the draft.** Players since 2018 show how many
   points above a free pickup each ADP rank really returns: about 107 for the
   first pick, 61 at pick 24, 28 at pick 60 and 8 at pick 160. This is why a reach
   in round 1 costs far more than the same reach in round 12.
2. **Grade each pick.** ADP gain is the value of the player's ADP rank minus the
   value of the pick used on him. Result gain is the points above a free pickup
   he really scored, minus the value of the pick. A bust counts as 0, not less.
3. **Add up each team and compare it with that year's other 11.** 5.5 is average
   and every 2 points is one standard deviation, limited to 1-10.

| Letter | A | B | C | D | F |
|---|---|---|---|---|---|
| Score | 8 or more | 6.5-7.9 | 4.5-6.4 | 3-4.4 | under 3 |

Grades compare teams within a year, so a 7 in 2024 and a 7 in 2025 mean the same
standing in the league, not the same number of points.

### What the grades show so far

**A good ADP grade has not meant a good result.** Over 60 drafts, teams with
better ADP grades had slightly worse results (correlation -0.34). Matt averages
4.1 against ADP but 7.1 on results.

Pick by pick, though, bargains did pay off a little. For QB, RB, WR and TE picks
in rounds 1-9:

| Compared with ADP | Picks | Points vs. what the pick normally returns |
|---|---|---|
| Reached by 13 or more | 90 | +1 |
| Reached by 4-12 | 103 | -10 |
| Within 3 | 170 | 0 |
| Bargain of 4-12 | 116 | +3 |
| Bargain of 13 or more | 57 | +7 |

Teams' ADP gains are only about 22 points apart, while their results are about
111 apart, so luck with players swamps the ADP grade. The negative link between
the two is most likely chance, not a reason to reach.

Limits:
- **2026 ADP was collected September 8-15**, so it may include week 1 news that
  nobody had on draft day. Treat 2026's ADP grades with some caution.
- A player with no ADP counts as going right after the last player who has one.
  That is mostly late kickers and defenses, plus a few late QB, RB, WR and TE
  picks.
- Grades ignore roster needs: a fourth quarterback at a bargain still scores well.

## Which data can be trusted

This was checked against our five real drafts. Correlations run from 0 (no
relationship) to 1 (same order).

| Source | Finding | Use it? |
|---|---|---|
| [Fantasy Football Calculator][ffc] ADP, 12-team PPR | All five seasons, from just before or around week 1. Correlates 0.92-0.95 with our real picks, typically 10-13 picks off | **Yes.** Free to use with credit |
| ESPN PPR rank | 0.96 with our picks in 2025 and 2026, but mixing it into ADP barely improved the guess of who goes when. 2022-2024 are missing or overwritten | No |
| ESPN season projections | Look like preseason numbers for 2022, 2024 and 2025. Broken for 2023; 2026 now shows only the rest of the season | Yes, if saved on draft day |
| ESPN ADP | Overwritten (everyone is 170 for 2025 and 2026) | No |

- **Our league drafts close to ADP**, so who will be left at each pick is fairly
  predictable early on. Picks stray about 2 spots from ADP in the first half of
  round 1 and about 20 by round 8.
- **Projections ranked RBs and WRs slightly better than ADP** in all three
  usable seasons, but not QBs and TEs every time. In 2025 neither source had
  any skill at QB or TE.
- **Projections run high.** In 2024 and 2025, drafted RBs and WRs scored 12-28%
  less than projected on average, so the tool scales them down.
- **ESPN's public game data goes back to 2018**, with the same QB/RB/WR/TE
  scoring as our league. The tool learns from those extra seasons.

## The draft tool

1. **Value** (`fftools/forecast.py`). Expected points from ADP and ESPN's
   projection, learned from past seasons. The range of outcomes comes from how
   far similar players really finished from their forecast.
2. **Availability** (`fftools/simulate.py`). 300 simulated drafts in which the
   other teams stray from ADP as much as our league does.
3. **Decision** (`fftools/advisor.py`). Take the best player left by ADP, unless
   the simulator expects another position to add at least 10 points.
4. **Use.** `draft_plan.py` prints a plan for every slot before the draft, and
   `draft_day.py` gives live advice as picks come in.

### Does it work?

**It ties with simply drafting by ADP.** It isn't a proven edge.

Replaying our real drafts from all 12 slots, knowing only what was known then
(`scripts/test_draft_planner.py`), average lineup points were:

| Season | Tool | ADP list | Our real teams |
|---|---|---|---|
| 2022 | 1630 | 1590 | 1554 |
| 2023 | 1679 | 1652 | 1580 |
| 2024 | 1546 | 1602 | 1622 |
| 2025 | 1470 | 1499 | 1575 |
| 2026 (in progress) | 1384 | 1314 | 1307 |
| **Average** | **1542** | **1531** | **1528** |

From Matt's own five slots: tool 1542, ADP list 1551, **Matt's real teams 1582**.

Small things move these numbers. Just listing players with the same ADP in a
different order changed the tool's average from Matt's slots from 1566 to 1542,
so don't read anything into gaps that small.

Two larger one-off tests used simulated opponents over 2018-2026, with each
season scored by a forecast that hadn't seen it. The "±" is how far luck alone
could plausibly move the average (one standard error over nine seasons).

| Approach | Points vs. ADP list |
|---|---|
| Simulator decides every pick | -3 ± 19, then +11 ± 21 in a second run |
| **Simulator needs a 10-point gain (what the tool uses)** | **+8 ± 11** |
| Simulator needs a 25-point gain | -2 ± 1 |
| Simulator, at most 1 TE | -15 ± 16 |
| Simulator, at most 1 QB and 1 TE | -36 ± 7 |
| Most points above replacement, no look-ahead | -33 ± 16 |

What to take from that:
- **ADP is very hard to beat.** It already contains most of what projections
  know. Drafting straight down a points-above-replacement list did worse.
- **Nine seasons can't separate approaches this close.** Tuning further against
  the same seasons would only fit their luck.
- **The 10-point rule was chosen for steadiness**, not for its average: its worst
  season cost 42 points, against 87 when the simulator decided everything.

### What it leaves out

Weekly lineups, byes, waiver pickups beyond a fixed "free player" level,
trades, and news after ADP was collected. Kickers and defenses are always the
last two picks.

### For the 2027 draft

1. The day of the draft, run `uv run scripts/get_draft_data.py 2027`. Check that
   it says preseason projections: **yes**. ESPN overwrites them once games start.
2. Run `uv run scripts/draft_plan.py` to prepare.
3. Run `uv run scripts/draft_day.py <your slot>` during the draft.

`scripts/optimal_draft.py` stays useful as the ceiling: the best draft with
perfect hindsight, which no plan can reach.

[vbd]: https://www.fantasypros.com/2025/06/fantasy-football-draft-strategy-value-based-drafting-vorp-vols-vona
[clay]: https://www.espn.com/fantasy/football/story/_/id/49473842/2026-fantasy-football-draft-strategy-how-draft
[fbg]: https://www.footballguys.com/article/2026-comprehensive-guide-to-dominate-your-league-fantasy-football-guide
[ds]: https://www.draftsharks.com/article/fantasy-football-draft-guide
[pff]: https://www.pff.com/news/fantasy-football-season-in-review-what-nathan-jahnke-got-right-and-wrong-2025
[rb]: https://www.thefantasyfootballers.com/articles/are-we-good-at-drafting-mid-rounds-rbs-fantasy-football/
[qb]: https://www.thefantasyfootballers.com/articles/fantasy-football-studying-the-positional-draft-value-of-qbs/
[zrb]: https://www.fantasypros.com/2025/06/best-ball-draft-strategy-advice-zero-rb-fantasy-football
[ffc]: https://help.fantasyfootballcalculator.com/article/42-adp-rest-api
