
import pytest

from app.engines.football.statistics.player_stats import (
    calculate_player_stats,
)


def test_calculate_player_stats():
    result = calculate_player_stats(
        900, 10, 5, 30, 15, 500, 425
    )

    assert result["goals_per_90"] == 1.0
    assert result["assists_per_90"] == 0.5
    assert result["goal_contributions_per_90"] == 1.5
    assert result["shot_accuracy_percentage"] == 50
    assert result["pass_accuracy_percentage"] == 85


def test_zero_minutes():
    with pytest.raises(ValueError):
        calculate_player_stats(
            0, 0, 0, 0, 0, 0, 0
        )


def test_shots_on_target_exceed_total():
    with pytest.raises(ValueError):
        calculate_player_stats(
            900, 1, 1, 5, 6, 100, 80
        )


def test_completed_passes_exceed_attempted():
    with pytest.raises(ValueError):
        calculate_player_stats(
            900, 1, 1, 5, 3, 100, 120
        )


def test_negative_statistics():
    with pytest.raises(ValueError):
        calculate_player_stats(
            900, -1, 1, 5, 3, 100, 80
        )
