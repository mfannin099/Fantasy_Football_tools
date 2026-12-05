"""Exploratory: survey what the espn_api League object actually returns.

The package's own docs are thin, so this calls most of the public League
methods against the real league and prints a sample of each, to see what
shape of data is actually available to build on. Each section is wrapped
so one failing call (e.g. a method unsupported in the current week) doesn't
stop the rest from running.
"""

from espn_session import connect


def section(title):
    print(f"\n=== {title} ===")


def safe_call(title, fn):
    section(title)
    try:
        fn()
    except Exception as e:
        print(f"  (failed: {type(e).__name__}: {e})")


def main():
    league = connect()
    week = max(league.current_week - 1, 1)

    print(f"League: {league.settings.name} | Year: {league.year} | Week: {league.current_week}")

    safe_call("standings()", lambda: [
        print(f"  {i+1}. {t.team_name} ({t.wins}-{t.losses}-{t.ties}) PF={t.points_for}")
        for i, t in enumerate(league.standings())
    ])

    safe_call("top_scorer() / least_scorer() / most_points_against()", lambda: (
        print(f"  top_scorer: {league.top_scorer()}"),
        print(f"  least_scorer: {league.least_scorer()}"),
        print(f"  most_points_against: {league.most_points_against()}"),
    ))

    safe_call(f"power_rankings(week={week})", lambda: [
        print(f"  power_score={score} -> {team}")
        for score, team in league.power_rankings(week)
    ])

    safe_call(f"scoreboard(week={week})", lambda: [
        print(f"  {m}") for m in league.scoreboard(week)
    ])

    def show_box_scores():
        box_scores = league.box_scores(week)
        for bs in box_scores[:1]:  # just the first matchup, as a sample
            print(f"  {bs}")
            print(f"  home_score={bs.home_score} away_score={bs.away_score}")
            print("  home starters (sample):")
            for p in bs.home_lineup[:3]:
                print(
                    f"    {p.name} ({p.slot_position}) "
                    f"points={p.points} projected={p.projected_points} "
                    f"opp={p.pro_opponent}"
                )
        print(f"  total matchups this week: {len(box_scores)}")

    safe_call(f"box_scores(week={week})", show_box_scores)

    safe_call("free_agents(size=5)", lambda: [
        print(f"  {p.name} ({p.position}, {p.proTeam}) owned={p.percent_owned}%")
        for p in league.free_agents(size=5)
    ])

    def show_activity():
        activity = league.recent_activity(size=5)
        for a in activity:
            for team, action, player, bid in a.actions:
                print(f"  {team}: {action} {player} (bid={bid})")

    safe_call("recent_activity(size=5)", show_activity)

    def show_transactions():
        txns = league.transactions(scoring_period=week)
        for t in txns[:5]:
            print(f"  {t}")
        print(f"  total transactions this week: {len(txns)}")

    safe_call(f"transactions(scoring_period={week})", show_transactions)


if __name__ == "__main__":
    main()
