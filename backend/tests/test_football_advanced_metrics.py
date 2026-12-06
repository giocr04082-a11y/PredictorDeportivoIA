
import pytest

from app.engines.football.statistics.advanced_metrics import (
    calculate_advanced_metrics,
)


def test_calculate_advanced_metrics():
    result = calculate_advanced_metrics(
        10, 30, 8.5, 4.2, 500, 425, 300, 60
    )

    assert result["goals_minus_xg"] == pytest.approx(1.5)
    assert result["shot_conversion_percentage"] == pytest.approx(33.333333)
    assert result["pass_accuracy_percentage"] == 85.0
    assert result["ppda"] == 5.0


def test_zero_shots_and_passes():
    result = calculate_advanced_metrics(
        0, 0, 0.0, 0.0, 0, 0, 0, 0
    )

    assert result["shot_conversion_percentage"] == 0
    assert result["pass_accuracy_percentage"] == 0
    assert result["ppda"] is None


def test_goals_cannot_exceed_shots():
    with pytest.raises(ValueError):
        calculate_advanced_metrics(
            5, 3, 2.0, 1.0, 100, 80, 50, 10
        )


def test_completed_passes_cannot_exceed_attempted():
    with pytest.raises(ValueError):
        calculate_advanced_metrics(
            1, 5, 1.0, 0.5, 100, 120, 50, 10
        )


def test_negative_statistics_are_rejected():
    with pytest.raises(ValueError):
        calculate_advanced_metrics(
            -1, 5, 1.0, 0.5, 100, 80, 50, 10
        )


def test_non_finite_expected_goals_are_rejected():
    with pytest.raises(ValueError):
        calculate_advanced_metrics(
            1, 5, float("nan"), 0.5, 100, 80, 50, 10
        )


def test_ppda_requires_defensive_actions():
    with pytest.raises(ValueError):
        calculate_advanced_metrics(
            1, 5, 1.0, 0.5, 100, 80, 50, 0
        )


def test_ppda_is_none_when_both_inputs_are_zero():
    result = calculate_advanced_metrics(
        0, 0, 0.0, 0.0, 0, 0, 0, 0
    )

    assert result["ppda"] is None
