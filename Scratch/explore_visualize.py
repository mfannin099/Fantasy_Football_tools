"""Exploratory: visualize league data pulled from the API.

Saves PNGs into this folder instead of calling plt.show(), since there's
no guarantee of a display in the environment this runs in.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from espn_session import connect

OUTPUT_DIR = Path(__file__).parent


def plot_points_for_vs_against(league):
    df = pd.DataFrame(
        [
            {
                "team": team.team_name,
                "points_for": team.points_for,
                "points_against": team.points_against,
            }
            for team in league.teams
        ]
    ).sort_values("points_for", ascending=False)

    ax = df.plot(
        x="team",
        y=["points_for", "points_against"],
        kind="bar",
        figsize=(10, 6),
        title=f"{league.settings.name}: Points For vs Against",
    )
    ax.set_ylabel("Points")
    ax.set_xlabel("")
    plt.tight_layout()
    out_path = OUTPUT_DIR / "points_for_vs_against.png"
    plt.savefig(out_path)
    print(f"Saved {out_path}")


def plot_weekly_scores(league):
    plt.figure(figsize=(10, 6))
    for team in league.teams:
        weeks = range(1, len(team.scores) + 1)
        plt.plot(weeks, team.scores, marker="o", label=team.team_name)

    plt.title(f"{league.settings.name}: Weekly Scores")
    plt.xlabel("Week")
    plt.ylabel("Points")
    plt.legend(fontsize="small", loc="upper left", bbox_to_anchor=(1, 1))
    plt.tight_layout()
    out_path = OUTPUT_DIR / "weekly_scores.png"
    plt.savefig(out_path)
    print(f"Saved {out_path}")


def main():
    league = connect()
    plot_points_for_vs_against(league)
    plot_weekly_scores(league)


if __name__ == "__main__":
    main()
