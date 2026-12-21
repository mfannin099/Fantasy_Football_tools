# League tendencies (step 4)

`scripts/4_league_tendencies.py` reads steps 1-3 and saves three CSVs. It also
prints a short summary: when each position goes, the most common first two
picks, how each strategy turned out, the most-drafted players, and a line per
owner.

**Picks before ADP** appears in every file: a player's ADP rank minus the pick he
went at. Above 0 means he was taken earlier than ADP (a reach), below 0 later.
Players with no ADP, mostly kickers and defenses, are left out of it.

## `output/4_league_by_round.csv`

One row per round and position, all seasons together.

| Column | Meaning |
|---|---|
| `picks` | How many players at that position went in that round |
| `share_of_round` | Their share of the round's picks |
| `picks_before_adp` | The typical (median) reach. Above 0, the league takes this position earlier than ADP |
| `typical_miss` | How far a pick typically lands from ADP, either way. Small means predictable |

## `output/4_team_drafts.csv`

One row per team and season.

| Column | Meaning |
|---|---|
| `slot` | Draft position, 1-12 |
| `opening` | Positions of the first four picks, e.g. `WR-RB-RB-WR` |
| `strategies` | Every strategy below that the draft matches, separated by `;` |
| `first_qb_round` ... `first_dst_round` | The round the team took its first player at each position |
| `qbs`, `rbs`, `wrs`, `tes` | How many it drafted at each position |
| `picks_before_adp` | The team's typical reach on QB, RB, WR and TE picks |
| `adp_score`, `result_score`, `lineup_points` | From step 3 |
| `wins`, `made_playoffs`, `final_place` | From step 2. `final_place` is blank until the season ends |

### Strategies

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

## `output/4_owner_profiles.csv`

One row per owner with drafts in two or more seasons. Averages are over their
drafts.

| Column | Meaning |
|---|---|
| `usual_start` | Their most common first two picks, and how often |
| `strategies` | How many of their drafts matched each strategy |
| `first_qb_round` ... `first_dst_round` | Average round of their first pick at each position |
| `qbs`, `rbs`, `wrs`, `tes` | Average number drafted at each position |
| `picks_before_adp` | Their typical reach on QB, RB, WR and TE picks |
| `repeat_players` | Up to three players they drafted in more than one season |
| `adp_score`, `result_score`, `wins` | Averages from steps 2 and 3 |
| `playoffs`, `titles` | How often they made the playoffs and won |
| `summary` | Their clearest habits in one line, for example *"Matt Fannin: waits on QB (round 7); reaches about 3 picks ahead of ADP"* |

A habit makes the summary if it showed up in at least half their drafts (and at
least twice), or is clearly apart from the league: first QB, TE or K at least
1.5 rounds earlier or later than average, an extra RB or WR (half an extra QB
or TE) a year, or reaching for one position 5+ picks more than the league does.

## Limits

- Five seasons is about 70 picks per owner: enough to spot habits, not to be
  sure of them. Strategy results rest on 0-19 drafts each (nobody has drafted
  Zero RB), so they're hints.
- 2026's ADP was collected in early September, so its reaches are less exact.
- Draft slot shapes the opening: a team picking 1st or 12th gets two picks in a
  row at the turn.
