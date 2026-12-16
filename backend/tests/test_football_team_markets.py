import pytest
from pydantic import ValidationError

from app.engines.football.markets.team_markets import (
    extract_team_market_stats,
)


def test_extracts_all_team_market_statistics():
    payload = {
        "response": [
            {
                "team": {"id": 10},
                "statistics": [
                    {"type": "Total Shots", "value": 15},
                    {"type": "Shots on Goal", "value": 6},
                    {"type": "Corner Kicks", "value": 8},
                    {"type": "Yellow Cards", "value": 2},
                    {"type": "Red Cards", "value": 1},
                ],
            }
        ]
    }

    result = extract_team_market_stats(payload)

    assert len(result) == 1
    assert result[0].team_id == 10
    assert result[0].total_shots == 15
    assert result[0].shots_on_target == 6
    assert result[0].corners == 8
    assert result[0].yellow_cards == 2
    assert result[0].red_cards == 1


def test_missing_statistics_remain_none():
    result = extract_team_market_stats({
        "response": [{"team": {"id": 10}, "statistics": []}]
    })

    assert len(result) == 1
    assert result[0].total_shots is None
    assert result[0].shots_on_target is None
    assert result[0].corners is None
    assert result[0].yellow_cards is None
    assert result[0].red_cards is None


@pytest.mark.parametrize("value", [-1, True, 2.5, "4"])
def test_invalid_statistic_values_become_none(value):
    result = extract_team_market_stats({
        "response": [{
            "team": {"id": 10},
            "statistics": [
                {"type": "Total Shots", "value": value}
            ],
        }]
    })

    assert result[0].total_shots is None


def test_duplicate_statistics_become_none():
    result = extract_team_market_stats({
        "response": [{
            "team": {"id": 10},
            "statistics": [
                {"type": "Total Shots", "value": 10},
                {"type": "Total Shots", "value": 12},
            ],
        }]
    })

    assert result[0].total_shots is None


def test_invalid_team_is_ignored():
    result = extract_team_market_stats({
        "response": [
            {"team": {"id": 0}, "statistics": []},
            {"team": {"id": True}, "statistics": []},
            {"team": {}, "statistics": []},
        ]
    })

    assert result == []


@pytest.mark.parametrize("payload", [
    None,
    {},
    {"response": None},
    {"response": "invalid"},
])
def test_invalid_payload_returns_empty_list(payload):
    assert extract_team_market_stats(payload) == []


def test_shots_on_target_cannot_exceed_total_shots():
    payload = {
        "response": [{
            "team": {"id": 10},
            "statistics": [
                {"type": "Total Shots", "value": 3},
                {"type": "Shots on Goal", "value": 5},
            ],
        }]
    }

    result = extract_team_market_stats(payload)

    assert len(result) == 1
    assert result[0].total_shots == 3
    assert result[0].shots_on_target is None


def test_team_model_rejects_shots_on_target_above_total():
    from app.schemas.football_markets import TeamMatchMarketStats

    with pytest.raises(ValidationError):
        TeamMatchMarketStats(
            team_id=10,
            total_shots=3,
            shots_on_target=5,
        )
