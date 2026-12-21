# League tendencies (step 4)

`scripts/4_league_tendencies.py` reads steps 1-3 and saves two CSVs: one row per
team and season (`4_team_drafts.csv`) and one per owner (`4_owner_profiles.csv`).
League-wide context is printed instead of saved: the share of each round's
picks by position, when each position goes, how far the league reaches against
ADP, the most common first two picks, how each strategy turned out, the
most-drafted players, and a line per owner.

Every column of its two files is described in the
[data dictionary](data-dictionary.md). This page explains the strategy rules and
how each owner's summary is written.

## Strategies

Common draft strategies, as rules. A draft can match more than one, or none.

| Strategy | Rule |
|---|---|
| Zero RB | No RB in rounds 1-4 |
| Hero RB | Exactly one RB in rounds 1-2, then none in rounds 3-5 |
| Robust RB | 3+ RBs in rounds 1-5 |
| WR heavy | 3+ WRs in rounds 1-4 |
| Early QB / Late QB | First QB in rounds 1-4 / round 8 or later |
| Early TE / Late TE | First TE in rounds 1-3 / round 9 or later |
| Early K or D/ST | Either taken in round 10 or earlier |

To change a rule, edit `STRATEGIES` in `fftools/tendencies.py`.

## Owner summaries

The `summary` column of `output/4_owner_profiles.csv` lists an owner's clearest
habits, for example *"Matt Fannin: waits on QB (round 7); reaches about 3 picks
ahead of ADP"*.

It's built from these rules, in this order. "A habit" means it showed up in
at least half their drafts, and at least twice.

| Part | When it's included |
|---|---|
| "opens WR-RB in 3 of 5" | Their most common first two picks are a habit |
| "Hero RB in 2 of 4" | An RB or WR strategy is a habit. QB, TE and kicker strategies are covered by the next row instead |
| "early QB (round 4)" or "waits on QB (round 7)" | Their first QB, TE or K comes at least 1.5 rounds earlier or later than the league average |
| "drafts extra WRs (5.8 a year)" | At least one more RB or WR, or half a QB or TE more, per season than the league average |
| "reaches about 3 picks ahead of ADP", "waits about 3 picks past ADP" or "drafts close to ADP" | Always. Reaches or waits mean their picks before ADP is 3 or more either way |
| "reaches for QBs 7 picks more than the league" | The position they reach for most, compared with the league, if it's 5 picks or more |

To change these, edit `_summary` in `fftools/tendencies.py`.

## Limits

- Five seasons is about 70 picks per owner: enough to spot habits, not to be
  sure of them. Strategy results rest on 0-19 drafts each (nobody has drafted
  Zero RB), so they're hints.
- 2026's ADP was collected in early September, so its reaches are less exact.
- Draft slot shapes the opening: a team picking 1st or 12th gets two picks in a
  row at the turn.
