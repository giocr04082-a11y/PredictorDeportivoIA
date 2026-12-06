
import pytest

from app.engines.football.player_analysis.prime import (
    calculate_player_prime,
)


def test_player_near_historical_peak():
    result = calculate_player_prime(90, 100, 20)
    assert result["prime_percentage"] == 90
    assert result["prime_status"] == "near_peak"


def test_player_strong_performance():
    result = calculate_player_prime(80, 100, 10)
    assert result["prime_status"] == "strong"


def test_player_below_peak():
    result = calculate_player_prime(60, 100, 5)
    assert result["prime_status"] == "below_peak"


def test_player_far_from_peak():
    result = calculate_player_prime(40, 100, 20)
    assert result["prime_status"] == "far_from_peak"


def test_insufficient_sample():
    result = calculate_player_prime(90, 100, 4)
    assert result["confidence"] == "insufficient"
    assert result["prime_status"] == "insufficient_data"


def test_high_confidence():
    result = calculate_player_prime(90, 100, 20)
    assert result["confidence"] == "high"


def test_recent_performance_cannot_exceed_100_percent():
    result = calculate_player_prime(120, 100, 20)
    assert result["prime_percentage"] == 100


def test_negative_performance_rejected():
    with pytest.raises(ValueError):
        calculate_player_prime(-10, 100, 20)


def test_zero_historical_peak_rejected():
    with pytest.raises(ValueError):
        calculate_player_prime(50, 0, 20)


def test_age_is_not_used():
    result = calculate_player_prime(90, 100, 20)
    assert result["age_used"] is False
