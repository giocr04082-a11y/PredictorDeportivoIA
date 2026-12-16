import pytest

from app.engines.football.markets.shots_model import (
    calculate_shots_probabilities,
)
from app.engines.football.markets.shots_on_target_model import (
    calculate_shots_on_target_probabilities,
)
from app.engines.football.markets.shots_market_engine import (
    calculate_player_shots_markets,
)


def make_history(count=10):
    return {
        "matches": [
            {
                "minutes_played": 90,
                "total_shots": 3,
                "shots_on_target": 1,
            }
            for _ in range(count)
        ]
    }


def test_shots_model_calculates_three_lines():
    result = calculate_shots_probabilities(make_history(), 90)

    assert result["status"] == "ok"
    assert result["matches_available"] == 10
    assert result["expected_count"] == pytest.approx(3)
    assert set(result["probabilities"]) == {"1+", "2+", "3+"}


def test_shots_on_target_has_independent_model():
    result = calculate_shots_on_target_probabilities(
        make_history(), 90
    )

    assert result["status"] == "ok"
    assert result["expected_count"] == pytest.approx(1)


def test_insufficient_history_does_not_generate_probability():
    result = calculate_shots_probabilities(make_history(9), 90)

    assert result["status"] == "insufficient_data"
    assert result["probabilities"] is None


def test_missing_expected_minutes_does_not_generate_probability():
    result = calculate_shots_probabilities(make_history())

    assert result["status"] == "missing_expected_minutes"
    assert result["probabilities"] is None


def test_missing_shots_on_target_does_not_affect_total_shots():
    history = make_history()
    for match in history["matches"][:2]:
        match["shots_on_target"] = None

    result = calculate_player_shots_markets(history, 90)

    assert result["total_shots"]["status"] == "ok"
    assert result["shots_on_target"]["status"] == "insufficient_data"


def test_probabilities_are_valid_and_decrease_by_threshold():
    result = calculate_shots_probabilities(make_history(), 90)
    probabilities = result["probabilities"]

    assert all(0 <= value <= 1 for value in probabilities.values())
    assert probabilities["1+"] >= probabilities["2+"]
    assert probabilities["2+"] >= probabilities["3+"]


@pytest.mark.parametrize("minutes", [0, -1, 131, True, float("nan")])
def test_invalid_expected_minutes_are_rejected(minutes):
    with pytest.raises(ValueError):
        calculate_shots_probabilities(make_history(), minutes)


def test_engine_returns_two_independent_markets():
    result = calculate_player_shots_markets(make_history(), 90)

    assert result["total_shots"]["metric"] == "total_shots"
    assert result["shots_on_target"]["metric"] == "shots_on_target"
    assert result["total_shots"]["expected_count"] == pytest.approx(3)
    assert result["shots_on_target"]["expected_count"] == pytest.approx(1)



def test_unknown_metric_is_rejected():
    with pytest.raises(ValueError):
        from app.engines.football.markets.shots_model import (
            calculate_metric_probabilities,
        )
        calculate_metric_probabilities(make_history(), "corners", 90)


@pytest.mark.parametrize("history", [None, [], "invalid", {"matches": None}])
def test_malformed_history_is_rejected(history):
    with pytest.raises(ValueError):
        calculate_shots_probabilities(history, 90)


def test_duplicate_fixture_is_not_counted_twice():
    history = {
        "matches": [
            {
                "fixture_id": i,
                "minutes_played": 90,
                "total_shots": 3,
                "shots_on_target": 1,
            }
            for i in range(1, 10)
        ] + [{
            "fixture_id": 1,
            "minutes_played": 90,
            "total_shots": 3,
            "shots_on_target": 1,
        }]
    }

    result = calculate_shots_probabilities(history, 90)

    assert result["matches_available"] == 9
    assert result["status"] == "insufficient_data"
    assert result["probabilities"] is None


def test_conflicting_duplicate_fixture_is_excluded():
    history = make_history()
    history["matches"][0]["fixture_id"] = 1
    history["matches"][1]["fixture_id"] = 1
    history["matches"][1]["total_shots"] = 99

    result = calculate_shots_probabilities(history, 90)

    assert result["matches_available"] == 8
    assert result["status"] == "insufficient_data"


def test_missing_metric_does_not_affect_other_market():
    history = make_history()
    for match in history["matches"][:2]:
        match["shots_on_target"] = None

    result = calculate_player_shots_markets(history, 90)

    assert result["total_shots"]["status"] == "ok"
    assert result["shots_on_target"]["matches_available"] == 8



def test_history_minutes_above_130_are_excluded():
    history = make_history()
    history["matches"][0]["minutes_played"] = 131

    result = calculate_shots_probabilities(history, 90)

    assert result["matches_available"] == 9
    assert result["status"] == "insufficient_data"
    assert result["probabilities"] is None
