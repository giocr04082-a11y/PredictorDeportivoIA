
import pytest

from app.engines.football.physical.fatigue import calculate_player_fatigue


def test_calculate_player_fatigue():
    result = calculate_player_fatigue(450, 5, 1)

    assert result["minutes_per_match"] == 90
    assert result["workload_level"] == "high"
    assert result["medical_assessment"] is False


def test_moderate_workload():
    result = calculate_player_fatigue(300, 4, 2)

    assert result["workload_level"] == "moderate"


def test_low_workload():
    result = calculate_player_fatigue(180, 2, 4)

    assert result["workload_level"] == "low"


def test_zero_matches_and_minutes():
    result = calculate_player_fatigue(0, 0, 7)

    assert result["minutes_per_match"] == 0
    assert result["workload_level"] == "low"


def test_negative_values_rejected():
    with pytest.raises(ValueError):
        calculate_player_fatigue(-10, 1, 2)


def test_float_values_rejected():
    with pytest.raises(ValueError):
        calculate_player_fatigue(90.5, 1, 2)


def test_minutes_above_limit_rejected():
    with pytest.raises(ValueError):
        calculate_player_fatigue(631, 7, 0)


def test_more_than_seven_matches_rejected():
    with pytest.raises(ValueError):
        calculate_player_fatigue(500, 8, 1)


def test_rest_days_above_limit_rejected():
    with pytest.raises(ValueError):
        calculate_player_fatigue(90, 1, 31)


def test_minutes_without_matches_rejected():
    with pytest.raises(ValueError):
        calculate_player_fatigue(90, 0, 2)
