# After the draft (step 8)

`scripts/8_after_the_draft.py` asks where each team gained or lost points once the
draft was over. Look back's **After the draft** tab shows the results. Every column of
its files is in the [data dictionary](data-dictionary.md).

## How the points are split

Each regular-season week, every team's lineup is worked out four ways:

| Lineup | Players | Who starts |
|---|---|---|
| 1. The draft, left alone | Those the team drafted | ESPN's highest projected |
| 2. With trades | The same, with its trades made | ESPN's highest projected |
| 3. The real roster | Everyone it had that week, except on injured reserve | ESPN's highest projected |
| 4. The real lineup | Those it started | The owner's choice |

- **Trades** are lineup 2 minus lineup 1.
- **Pickups and drops** are 3 minus 2.
- **Lineup calls** are 4 minus 3.
- **Score changes** are ESPN's score minus lineup 4. Nine weeks differ, by 2 to 20
  points: probably changes the commissioner made.

The four add up to the gap between the real score and the draft left alone. In lineups
1 to 3, a spot nobody can fill goes to the free agent ESPN projected highest, for that
week only.

## What counts as a trade

ESPN's trade records often leave out the players, and list trades that were vetoed. So
trades come from the rosters: a player who went straight from one team to another, with
no pickup on record, was traded. Trades an owner made in the same week are counted
together, and a player who passed through two teams that week counts as going from the
first to the last. One dropped the week he arrived isn't seen as traded.

**Lineup effect** is what a week's trades added to the owner's lineups over the rest of
the regular season, on top of any earlier trades. It can be a loss even if the player
he got scored more: it depends which weeks he would have started, and whose place he
took.

## Pickups and drops

A pickup is judged by the weeks he started for that team, and a drop by every game he
played in the rest of the regular season. Both are ranked by points above what a free
pickup at the position scores in as many games.

## Limits

- It shows how things turned out, not whether a move looked right at the time. Losing
  a player to injury costs the owner who has him.
- One trade can swing a season, and no single part clearly carries over from one year to
  the next.
- Regular season only.
- Who started whom goes by ESPN's projections, so an owner who does better than they do
  gains from lineup calls.
