# Winning analysis (step 5)

`scripts/5_winning_analysis.py` asks what in a draft goes with winning. It
prints its results and saves nothing. It reads steps 1-3 (and reruns step 4's
team summary itself).

Fantasy football is mostly luck, and our league is small: 60 team-seasons
(2022-2026), 48 of them finished, and 4 champions. So the script's main job is
to keep chance from looking like a pattern. Every number comes with a test of
how easily chance alone could have produced it.

## What counts as winning

| Outcome | Seasons | Meaning |
|---|---|---|
| Points | all | Points per game, as a z-score within the season: 0 = that year's average team, +1 = one standard deviation better. Per game because 2022 had 15 weeks |
| Wins | all | Regular-season win % (ties count half) |
| Playoffs | all | In the winners' bracket |
| Finish | finished | 13 minus final place, so 12 = champion and 1 = last |
| Champion | finished | Studied on its own in section 7 |

The current season counts for points, wins and playoffs as soon as its regular
season is over. It joins the finish and champion tests once the playoffs end.

## The methods

| Method | Where | Why |
|---|---|---|
| **All-play record** | 1 | Each week, the share of the other 11 teams you outscored. Summed over a season, it's the record you'd have had playing everyone every week. Actual wins minus all-play wins is **schedule luck** |
| **Schedule simulation** | 1 | Each regular season is replayed 10,000 times with random weekly opponents, keeping every real weekly score. The share of replays in which a team finishes top 6 (by wins, then points) is its **playoff odds**. Divisions are ignored, so this is a close approximation |
| **Spearman's rho** | 3, 5 | Correlation of ranks, from -1 to +1. Ranks instead of raw values, so one huge season can't drive the result |
| **Within-season permutation p** | 3, 4, 6 | Shuffle the outcome among the 12 teams of each season 10,000 times, and count how often the shuffled data looks at least as strong as the real thing. Shuffling inside seasons keeps each year's scoring level out of it. Assumes nothing about the data's shape |
| **Bootstrap 95% range** | 3 | Resample the 60 team-seasons 2,000 times. 95% of the recomputed rhos fall in this range. A range that crosses 0 means the sign itself is uncertain |
| **q-value** (Benjamini-Hochberg) | 3, 4 | Section 3 runs 72 tests. With that many, a few p < 0.05 are expected from luck alone. The q-value adjusts p for that. `*` = q < 0.10, `**` = q < 0.05. The takeaways list only what passes q < 0.10 |
| **Leave-one-season-out R²** | 3 | Fit a ridge regression on four seasons, predict the fifth, and repeat. Above 0 means the factors predict a season they never saw better than calling every team average. This is the honest test of "can I use this on draft day?" |
| **Owner share** (intraclass correlation) | 6 | How much of the spread in a result is between owners rather than one owner's year-to-year swings. Its p shuffles owners among each season's teams. A real skill should stick. Luck shouldn't |
| **Exact rank test** | 7 | Each champion's rank on a factor within their season (12 = highest). The p counts all 12⁴ = 20,736 ways to pick one team per season and asks how many average a rank at least as far from the middle. It's exact, with no approximation |
| **Binomial test** | 2 | Whether the better seed or the better scorer wins playoff games more often than a coin flip. Rough, since one hot team can win three games |

## Draft factors

**Draft day**, the choices made on draft night:
- draft slot
- ADP score, from step 3
- how far owners reach ahead of ADP
- the round of the first QB, RB, WR, TE, and the first K or D/ST
- RBs and WRs taken in rounds 1-5
- the step 4 strategies

**Hindsight**, how those picks turned out:

| Factor | Meaning |
|---|---|
| Results score | From step 3 |
| Drafted roster's best lineup | The roster's best possible season lineup, as a z-score |
| Value gained in rounds 1-3, 4-7, 8+ | Sum of step 3's `result_gain` |
| Busts in rounds 1-3 | Early picks who finished 12+ places worse at their position than where they went in our draft (the third RB taken finishing RB15 or worse). See [early-pick-busts.md](early-pick-busts.md). Step 5 also prints "severe busts": early picks who finished below replacement level |
| Picks who beat replacement | Drafted players with points above replacement |
| Top-12 players drafted | Drafted players among the season's 12 most valuable, by points above replacement |

## Reading the results

- A factor on its own row with a `**` and a 95% range that stays on one side of
  0 is the strongest evidence this data can give. Even then, 60 team-seasons
  means a real effect can be over- or underestimated by a lot.
- No star does not mean no effect. It means this league is too small to tell
  that effect from luck. Most draft-day factors land here.
- A hindsight factor that links to winning, such as early picks hitting, says
  where seasons are won. It doesn't say how to pick those players beforehand:
  that is the prediction tool's job.
- Rerun after each season. Each new season adds 12 team-seasons, and the
  numbers will move.
