 
import pytest

from app.engines.football.statistics.home_away import (
    calculate_home_away_stats,
)


def test_home_performance():
    result = calculate_home_away_stats(
        "home", 10, 7, 2, 1, 20, 8, 4
    )

    assert result["points"] == 23
    assert result["win_percentage"] == 70.0
    assert result["goals_scored_per_match"] == 2.0
    assert result["goal_difference"] == 12


def test_away_performance():
    result = calculate_home_away_stats(
        "away", 10, 4, 3, 3, 12, 11, 2
    )

    assert result["points"] == 15
    assert result["win_percentage"] == 40.0
    assert result["goals_conceded_per_match"] == 1.1


def test_invalid_venue():
    with pytest.raises(ValueError):
        calculate_home_away_stats(
            "neutral", 10, 4, 3, 3, 12, 11, 2
        )


def test_invalid_match_results():
    with pytest.raises(ValueError):
        calculate_home_away_stats(
            "home", 10, 5, 3, 3, 12, 11, 2
        )


def test_zero_matches():
    with pytest.raises(ValueError):
        calculate_home_away_stats(
            "home", 0, 0, 0, 0, 0, 0, 0
        )


def test_negative_statistics():
    with pytest.raises(ValueError):
        calculate_home_away_stats(
            "home", 10, 4, 3, 3, -1, 11, 2
        )


def test_clean_sheets_cannot_exceed_matches():
    with pytest.raises(ValueError):
        calculate_home_away_stats(
            "home", 10, 4, 3, 3, 12, 11, 11
        )

