import pytest
from pydantic import ValidationError

from app.engines.football.markets.player_markets import (
    extract_player_market_stats,
)


def make_payload(shots=None, minutes=90, substitute=None):
    games = {"minutes": minutes}
    if substitute is not None:
        games["substitute"] = substitute
    return {
        "response": [{
            "team": {"id": 10},
            "players": [{
                "player": {"id": 100, "name": "Player One"},
                "statistics": [{
                    "games": games,
                    "shots": {"total": 5, "on": 2} if shots is None else shots,
                }],
            }],
        }]
    }


def test_extracts_player_statistics():
    result = extract_player_market_stats(make_payload())

    assert len(result) == 1
    assert result[0].player_id == 100
    assert result[0].player_name == "Player One"
    assert result[0].team_id == 10
    assert result[0].minutes_played == 90
    assert result[0].total_shots == 5
    assert result[0].shots_on_target == 2


def test_missing_shots_remain_none():
    result = extract_player_market_stats(
        make_payload(shots={})
    )

    assert result[0].total_shots is None
    assert result[0].shots_on_target is None


@pytest.mark.parametrize("value", [-1, True, 2.5, "4"])
def test_invalid_shot_values_become_none(value):
    result = extract_player_market_stats(
        make_payload(shots={"total": value, "on": 1})
    )

    assert result[0].total_shots is None


def test_invalid_minutes_remain_none():
    result = extract_player_market_stats(
        make_payload(minutes=-5)
    )

    assert result[0].minutes_played is None


def test_minute_string_is_supported():
    result = extract_player_market_stats(
        make_payload(minutes="75'")
    )

    assert result[0].minutes_played == 75


def test_invalid_player_is_ignored():
    payload = {
        "response": [{
            "team": {"id": 10},
            "players": [{
                "player": {"id": 0, "name": "Invalid"},
                "statistics": [],
            }],
        }]
    }

    assert extract_player_market_stats(payload) == []


def test_shots_on_target_cannot_exceed_total():
    payload = make_payload(shots={"total": 2, "on": 4})

    result = extract_player_market_stats(payload)

    assert len(result) == 1
    assert result[0].total_shots == 2
    assert result[0].shots_on_target is None


def test_player_model_rejects_shots_on_target_above_total():
    from app.schemas.football_markets import PlayerMatchMarketStats

    with pytest.raises(ValidationError):
        PlayerMatchMarketStats(
            player_id=100,
            player_name="Player One",
            team_id=10,
            minutes_played=90,
            total_shots=2,
            shots_on_target=4,
        )


def test_invalid_payload_returns_empty_list():
    assert extract_player_market_stats(None) == []
    assert extract_player_market_stats({}) == []
    assert extract_player_market_stats({"response": None}) == []


def test_minutes_are_extracted_from_second_statistics_group():
    payload = make_payload()
    player = payload["response"][0]["players"][0]

    player["statistics"] = [
        {"shots": {"total": 5, "on": 2}},
        {"games": {"minutes": 75}},
    ]

    result = extract_player_market_stats(payload)

    assert len(result) == 1
    assert result[0].minutes_played == 75
    assert result[0].total_shots == 5
    assert result[0].shots_on_target == 2


@pytest.mark.parametrize("value", [True, False])
def test_extracts_historical_substitute_role(value):
    result = extract_player_market_stats(
        make_payload(substitute=value)
    )
    assert result[0].is_substitute is value


def test_missing_substitute_role_remains_unknown():
    result = extract_player_market_stats(make_payload())
    assert result[0].is_substitute is None


def test_invalid_substitute_role_remains_unknown():
    result = extract_player_market_stats(
        make_payload(substitute="false")
    )
    assert result[0].is_substitute is None

def test_duplicate_total_shots_across_statistics_groups_become_none():
    payload = make_payload()
    player = payload["response"][0]["players"][0]
    player["statistics"].append({
        "shots": {"total": 7},
    })

    result = extract_player_market_stats(payload)

    assert len(result) == 1
    assert result[0].total_shots is None
    assert result[0].shots_on_target == 2


def test_duplicate_shots_on_target_across_statistics_groups_become_none():
    payload = make_payload()
    player = payload["response"][0]["players"][0]
    player["statistics"].append({
        "shots": {"on": 3},
    })

    result = extract_player_market_stats(payload)

    assert len(result) == 1
    assert result[0].total_shots == 5
    assert result[0].shots_on_target is None
