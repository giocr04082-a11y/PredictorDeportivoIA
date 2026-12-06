
import pytest

from app.engines.football.statistics.team_stats import (
    calculate_team_stats,
)


def test_calculate_team_stats():
    result = calculate_team_stats(
        10, 6, 2, 2, 18, 9, 4
    )

    assert result["points"] == 20
    assert result["win_percentage"] == 60
    assert result["goals_scored_per_match"] == 1.8
    assert result["goals_conceded_per_match"] == 0.9
    assert result["clean_sheet_percentage"] == 40
    assert result["goal_difference"] == 9


def test_invalid_matches():
    with pytest.raises(ValueError):
        calculate_team_stats(
            0, 0, 0, 0, 0, 0, 0
        )


def test_invalid_results_total():
    with pytest.raises(ValueError):
        calculate_team_stats(
            10, 5, 2, 2, 18, 9, 4
        )


def test_negative_statistics():
    with pytest.raises(ValueError):
        calculate_team_stats(
            10, 6, 2, 2, -1, 9, 4
        )
