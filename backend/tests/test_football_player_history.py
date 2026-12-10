import pytest

from app.engines.football.markets.player_history import (
    collect_player_match_history,
)


class FakeDataService:
    def __init__(self, fixtures, payloads):
        self.fixtures = fixtures
        self.payloads = payloads
        self.requested = []

    def get_completed_fixture_ids(self, **kwargs):
        return self.fixtures

    def get_fixture_players(self, fixture_id):
        self.requested.append(fixture_id)
        return self.payloads.get(fixture_id, {})


def make_payload(
    player_id=100,
    team_id=10,
    minutes=90,
    shots=5,
    shots_on_target=2,
):
    return {
        "response": [{
            "team": {"id": team_id},
            "players": [{
                "player": {
                    "id": player_id,
                    "name": "Player One",
                },
                "statistics": [{
                    "games": {"minutes": minutes},
                    "shots": {
                        "total": shots,
                        "on": shots_on_target,
                    },
                }],
            }],
        }]
    }


def test_collects_player_history():
    service = FakeDataService(
        [
            {"fixture_id": 101, "date": "2024-05-10"},
            {"fixture_id": 102, "date": "2024-05-05"},
        ],
        {
            101: make_payload(shots=5, shots_on_target=2),
            102: make_payload(shots=3, shots_on_target=1),
        },
    )

    result = collect_player_match_history(
        service, 39, 2024, 10, 100, last=2
    )

    assert len(result["matches"]) == 2
    assert result["matches"][0]["total_shots"] == 5
    assert result["matches"][1]["shots_on_target"] == 1
    assert result["evidence"]["appearances"] == 2
    assert result["evidence"]["total_shots_matches"] == 2
    assert result["evidence"]["shots_on_target_matches"] == 2
    assert result["evidence"]["total_shots_sufficient"] is False
    assert service.requested == [101, 102]


def test_missing_player_is_not_counted_as_zero():
    service = FakeDataService(
        [{"fixture_id": 101, "date": "2024-05-10"}],
        {101: make_payload(player_id=200)},
    )

    result = collect_player_match_history(
        service, 39, 2024, 10, 100
    )

    assert result["matches"] == []
    assert result["evidence"]["appearances"] == 0


def test_zero_minutes_is_not_counted_as_appearance():
    service = FakeDataService(
        [{"fixture_id": 101, "date": "2024-05-10"}],
        {101: make_payload(minutes=0)},
    )

    result = collect_player_match_history(
        service, 39, 2024, 10, 100
    )

    assert result["matches"] == []


def test_missing_shots_remain_unknown():
    service = FakeDataService(
        [{"fixture_id": 101, "date": "2024-05-10"}],
        {101: make_payload(shots=None, shots_on_target=None)},
    )

    result = collect_player_match_history(
        service, 39, 2024, 10, 100
    )

    assert len(result["matches"]) == 1
    assert result["matches"][0]["total_shots"] is None
    assert result["matches"][0]["shots_on_target"] is None
    assert result["evidence"]["total_shots_matches"] == 0
    assert result["evidence"]["shots_on_target_matches"] == 0


@pytest.mark.parametrize(
    "kwargs",
    [
        {"league_id": 0},
        {"season": 1999},
        {"team_id": 0},
        {"player_id": 0},
        {"last": 0},
    ],
)
def test_rejects_invalid_parameters(kwargs):
    values = {
        "league_id": 39,
        "season": 2024,
        "team_id": 10,
        "player_id": 100,
        "last": 10,
    }
    values.update(kwargs)

    service = FakeDataService([], {})

    with pytest.raises(ValueError):
        collect_player_match_history(service, **values)


def test_duplicate_player_records_are_skipped_as_ambiguous():
    payload = make_payload()
    duplicate = payload["response"][0]["players"][0].copy()
    payload["response"][0]["players"].append(duplicate)

    service = FakeDataService(
        [{"fixture_id": 101, "date": "2024-05-10"}],
        {101: payload},
    )

    result = collect_player_match_history(
        service, 39, 2024, 10, 100
    )

    assert result["matches"] == []
    assert result["evidence"]["appearances"] == 0


def test_malformed_fixture_entries_are_skipped():
    service = FakeDataService(
        [
            None,
            "invalid",
            {"fixture_id": 101, "date": "2024-05-10"},
        ],
        {101: make_payload()},
    )

    result = collect_player_match_history(
        service, 39, 2024, 10, 100
    )

    assert len(result["matches"]) == 1
    assert result["matches"][0]["fixture_id"] == 101
    assert result["evidence"]["appearances"] == 1



def test_duplicate_fixture_ids_are_collected_once():
    service = FakeDataService(
        [
            {"fixture_id": 101, "date": "2024-05-10"},
            {"fixture_id": 101, "date": "2024-05-10"},
        ],
        {101: make_payload()},
    )

    result = collect_player_match_history(service, 39, 2024, 10, 100)

    assert len(result["matches"]) == 1
    assert service.requested == [101]
