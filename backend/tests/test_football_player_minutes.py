import pytest

from app.engines.football.markets.player_minutes import (
    estimate_expected_minutes,
)


def make_history(minutes, substitute_values=None):
    if substitute_values is None:
        substitute_values = [None] * len(minutes)

    return {
        "matches": [
            {
                "minutes_played": value,
                "is_substitute": substitute,
            }
            for value, substitute in zip(minutes, substitute_values)
        ]
    }


def test_estimates_starter_minutes_using_only_starter_matches():
    history = make_history(
        [90, 85, 90, 20, 15],
        [False, False, False, True, True],
    )

    result = estimate_expected_minutes(history, lineup_role="starter")

    assert result == {
        "minutes": 90,
        "source": "historical_starter",
        "matches_used": 3,
    }


def test_estimates_substitute_minutes_using_only_substitute_matches():
    history = make_history(
        [90, 85, 25, 30, 20],
        [False, False, True, True, True],
    )

    result = estimate_expected_minutes(history, lineup_role="substitute")

    assert result == {
        "minutes": 25,
        "source": "historical_substitute",
        "matches_used": 3,
    }


def test_unknown_role_uses_median_of_at_least_five_matches():
    history = make_history([90, 80, 70, 60, 50])

    result = estimate_expected_minutes(history)

    assert result == {
        "minutes": 70,
        "source": "historical_all_roles",
        "matches_used": 5,
    }


def test_unknown_role_does_not_estimate_with_four_matches():
    history = make_history([90, 80, 70, 60])

    result = estimate_expected_minutes(history)

    assert result == {
        "minutes": None,
        "source": "insufficient_history",
        "matches_used": 4,
    }


def test_starter_does_not_use_substitute_minutes_as_fallback():
    history = make_history([90, 80, 25, 30], [False, False, True, True])

    result = estimate_expected_minutes(history, lineup_role="starter")

    assert result["minutes"] is None
    assert result["matches_used"] == 2


def test_supplied_minutes_take_priority_over_history():
    result = estimate_expected_minutes(
        make_history([20, 30, 40, 50, 60]),
        lineup_role="substitute",
        supplied_expected_minutes=75,
    )

    assert result == {
        "minutes": 75,
        "source": "provided",
        "matches_used": 0,
    }


@pytest.mark.parametrize("value", [True, 0, -1, 131, "90"])
def test_invalid_supplied_minutes_are_rejected(value):
    with pytest.raises(ValueError):
        estimate_expected_minutes(
            {},
            supplied_expected_minutes=value,
        )


def test_invalid_historical_minutes_are_ignored():
    history = make_history(
        [90, True, 0, -5, 80, 70, 60, 50],
        [None] * 8,
    )
    result = estimate_expected_minutes(history)

    assert result["minutes"] == 70
    assert result["matches_used"] == 5
    assert result["source"] == "historical_all_roles"
