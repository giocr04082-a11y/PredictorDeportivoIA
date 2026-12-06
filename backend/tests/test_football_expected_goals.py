import pytest

from app.engines.football.expected_goals import (
    calculate_expected_goals,
)


def test_calculate_expected_goals():
    result = calculate_expected_goals(
        1.8, 0.9, 1.2, 1.4, 1.5, 1.1
    )

    assert result["home_expected_goals"] == pytest.approx(1.68)
    assert result["away_expected_goals"] == pytest.approx(1.2 * 0.9 / 1.1)


def test_negative_average():
    with pytest.raises(ValueError):
        calculate_expected_goals(
            -1, 0.9, 1.2, 1.4, 1.5, 1.1
        )


def test_zero_league_average():
    with pytest.raises(ValueError):
        calculate_expected_goals(
            1.8, 0.9, 1.2, 1.4, 0, 1.1
        )
