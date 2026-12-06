
import pytest

from app.engines.football.physical.fitness import calculate_player_fitness


def test_calculate_player_fitness():
    result = calculate_player_fitness(90, 10.5, 25, 40, 35, 32.5)

    assert result["distance_per_90_km"] == 10.5
    assert result["sprints_per_90"] == 25
    assert result["accelerations_per_90"] == 40
    assert result["decelerations_per_90"] == 35
    assert result["top_speed_kmh"] == 32.5


def test_zero_minutes_rejected():
    with pytest.raises(ValueError):
        calculate_player_fitness(0, 10.5, 25, 40, 35, 32.5)


def test_negative_values_rejected():
    with pytest.raises(ValueError):
        calculate_player_fitness(90, -1, 25, 40, 35, 32.5)


def test_integer_fields_reject_float():
    with pytest.raises(ValueError):
        calculate_player_fitness(90.5, 10.5, 25, 40, 35, 32.5)


def test_integer_fields_reject_boolean():
    with pytest.raises(ValueError):
        calculate_player_fitness(90, 10.5, True, 40, 35, 32.5)


def test_non_finite_values_rejected():
    with pytest.raises(ValueError):
        calculate_player_fitness(90, float("nan"), 25, 40, 35, 32.5)


def test_speed_above_limit_rejected():
    with pytest.raises(ValueError):
        calculate_player_fitness(90, 10.5, 25, 40, 35, 46)


def test_zero_physical_metrics_allowed():
    result = calculate_player_fitness(90, 0, 0, 0, 0, 0)

    assert result["distance_per_90_km"] == 0
    assert result["sprints_per_90"] == 0
