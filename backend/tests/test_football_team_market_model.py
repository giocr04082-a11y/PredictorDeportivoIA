from app.engines.football.markets.team_market_model import (
    calculate_team_metric_probabilities,
    calculate_match_total_probabilities,
)


def make_history(values, metric="total_shots"):
    return {
        "matches": [
            {"fixture_id": index + 1, metric: value}
            for index, value in enumerate(values)
        ]
    }


def test_team_market_requires_ten_valid_observations():
    result = calculate_team_metric_probabilities(
        make_history([10] * 9), "total_shots"
    )

    assert result["status"] == "insufficient_data"
    assert result["expected_count"] is None
    assert result["probabilities"] is None
    assert result["evidence"]["matches_available"] == 9


def test_team_market_calculates_independent_probabilities():
    result = calculate_team_metric_probabilities(
        make_history([10] * 10), "total_shots"
    )

    assert result["status"] == "ok"
    assert result["expected_count"] == 10
    assert 0.99 < result["probabilities"]["1_plus"] < 1.0
    assert 0.99 < result["probabilities"]["2_plus"] < 1.0
    assert 0.99 < result["probabilities"]["3_plus"] < 1.0


def test_invalid_and_missing_values_are_not_counted_as_zero():
    history = make_history([10] * 9 + [None, True, -1, "4"])

    result = calculate_team_metric_probabilities(
        history, "total_shots"
    )

    assert result["status"] == "insufficient_data"
    assert result["evidence"]["matches_available"] == 9


def test_zero_observations_produce_zero_positive_probabilities():
    result = calculate_team_metric_probabilities(
        make_history([0] * 10, metric="corners"), "corners"
    )

    assert result["status"] == "ok"
    assert result["expected_count"] == 0
    assert result["probabilities"] == {
        "4_plus": 0.0,
        "5_plus": 0.0,
        "6_plus": 0.0,
    }


def test_team_corners_use_four_five_and_six_plus_thresholds():
    result = calculate_team_metric_probabilities(
        make_history([5] * 10, metric="corners"), "corners"
    )
    assert result["status"] == "ok"
    assert set(result["probabilities"]) == {"4_plus", "5_plus", "6_plus"}
    insufficient = calculate_team_metric_probabilities(
        make_history([5] * 9, metric="corners"), "corners"
    )
    assert insufficient["status"] == "insufficient_data"
    assert insufficient["probabilities"] is None

def test_match_totals_deduplicate_fixtures_from_both_histories():
    home = {
        "matches": [
            {"fixture_id": index, "match_totals": {"corners": 10}}
            for index in range(1, 11)
        ]
    }
    away = {
        "matches": [
            {"fixture_id": index, "match_totals": {"corners": 10}}
            for index in range(6, 16)
        ]
    }

    result = calculate_match_total_probabilities(
        [home, away], "corners"
    )

    assert result["status"] == "ok"
    assert result["evidence"]["matches_available"] == 15
    assert result["expected_count"] == 10
    assert set(result["probabilities"]) == {"9_plus", "10_plus", "11_plus"}


def test_match_totals_ignore_missing_metrics():
    history = {
        "matches": [
            {
                "fixture_id": index,
                "match_totals": {
                    "yellow_cards": 4 if index <= 9 else None
                },
            }
            for index in range(1, 11)
        ]
    }

    result = calculate_match_total_probabilities(
        [history], "yellow_cards"
    )

    assert result["status"] == "insufficient_data"
    assert result["evidence"]["matches_available"] == 9



def test_unknown_metric_is_rejected():
    import pytest

    with pytest.raises(ValueError):
        calculate_team_metric_probabilities(
            make_history([1] * 10), "possession"
        )

    with pytest.raises(ValueError):
        calculate_match_total_probabilities([], "unknown")


def test_match_totals_reject_malformed_histories_argument():
    import pytest

    with pytest.raises(ValueError):
        calculate_match_total_probabilities(None, "corners")


def test_conflicting_duplicate_fixture_is_excluded():
    first = {
        "matches": [
            {"fixture_id": i, "match_totals": {"corners": 10}}
            for i in range(1, 11)
        ]
    }
    second = {
        "matches": [
            {"fixture_id": 1, "match_totals": {"corners": 99}}
        ]
    }

    result = calculate_match_total_probabilities(
        [first, second], "corners"
    )

    assert result["evidence"]["matches_available"] == 9
    assert result["status"] == "insufficient_data"
    assert result["probabilities"] is None


def test_identical_duplicate_fixture_is_counted_once():
    first = {
        "matches": [
            {"fixture_id": i, "match_totals": {"corners": 10}}
            for i in range(1, 11)
        ]
    }
    second = {
        "matches": [
            {"fixture_id": 1, "match_totals": {"corners": 10}}
        ]
    }

    result = calculate_match_total_probabilities(
        [first, second], "corners"
    )

    assert result["evidence"]["matches_available"] == 10
    assert result["status"] == "ok"


def test_team_market_counts_identical_duplicate_fixture_once():
    history = make_history([10] * 10)
    history["matches"].append({"fixture_id": 1, "total_shots": 10})

    result = calculate_team_metric_probabilities(history, "total_shots")

    assert result["evidence"]["matches_available"] == 10
    assert result["status"] == "ok"
    assert result["expected_count"] == 10


def test_team_market_excludes_conflicting_duplicate_fixture():
    history = make_history([10] * 10)
    history["matches"].append({"fixture_id": 1, "total_shots": 99})

    result = calculate_team_metric_probabilities(history, "total_shots")

    assert result["evidence"]["matches_available"] == 9
    assert result["status"] == "insufficient_data"
    assert result["probabilities"] is None


def test_team_market_ignores_invalid_fixture_ids():
    history = make_history([10] * 10)
    history["matches"].extend([
        {"fixture_id": True, "total_shots": 20},
        {"fixture_id": 0, "total_shots": 20},
        {"fixture_id": -1, "total_shots": 20},
        {"fixture_id": "99", "total_shots": 20},
    ])

    result = calculate_team_metric_probabilities(history, "total_shots")

    assert result["evidence"]["matches_available"] == 10
    assert result["status"] == "ok"


def test_team_market_does_not_count_same_fixture_twice_with_missing_metric():
    history = make_history([10] * 9)
    history["matches"].extend([
        {"fixture_id": 10, "total_shots": None},
        {"fixture_id": 10, "total_shots": 10},
    ])

    result = calculate_team_metric_probabilities(history, "total_shots")

    assert result["evidence"]["matches_available"] == 10
    assert result["status"] == "ok"
