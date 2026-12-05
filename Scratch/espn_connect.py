"""Confirm the ESPN connection works and print basic league info."""

from espn_session import connect


def main():
    league = connect()

    print(f"Connected to league: {league.settings.name} ({league.year})")
    print(f"Teams: {len(league.teams)}")
    print(f"Regular season weeks: {league.settings.reg_season_count}")
    print(f"Current week: {league.current_week}")


if __name__ == "__main__":
    main()
