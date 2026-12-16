import pytest

from app.engines.football.markets.player_history import (
    collect_player_match_history,
    collect_players_match_history,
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
    substitute=None,
):
    games = {"minutes": minutes}
    if substitute is not None:
        games["substitute"] = substitute
    return {
        "response": [{
            "team": {"id": team_id},
            "players": [{
                "player": {
                    "id": player_id,
                    "name": "Player One",
                },
                "statistics": [{
                    "games": games,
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


@pytest.mark.parametrize("value", [True, False])
def test_history_preserves_historical_substitute_role(value):
    service = FakeDataService(
        [{"fixture_id": 101, "date": "2024-05-10"}],
        {101: make_payload(substitute=value)},
    )
    result = collect_player_match_history(
        service, 39, 2024, 10, 100
    )
    assert result["matches"][0]["is_substitute"] is value


def test_history_keeps_unknown_substitute_role():
    service = FakeDataService(
        [{"fixture_id": 101, "date": "2024-05-10"}],
        {101: make_payload()},
    )
    result = collect_player_match_history(
        service, 39, 2024, 10, 100
    )
    assert result["matches"][0]["is_substitute"] is None



def test_history_stops_after_ten_valid_appearances():
    fixtures = [
        {"fixture_id": index, "date": f"2024-05-{index:02d}"}
        for index in range(1, 16)
    ]
    payloads = {
        index: make_payload()
        for index in range(1, 16)
    }
    service = FakeDataService(fixtures, payloads)

    result = collect_player_match_history(
        service, 39, 2024, 10, 100, last=30
    )

    assert result["evidence"]["appearances"] == 10
    assert service.requested == list(range(15, 5, -1))


def test_grouped_history_waits_for_every_player_to_reach_ten_appearances():
    fixtures = [
        {"fixture_id": index, "date": f"2024-05-{index:02d}"}
        for index in range(1, 13)
    ]
    payloads = {}

    for index in range(1, 13):
        payload = make_payload(player_id=100)

        if index >= 3:
            second_player = make_payload(player_id=101)
            payload["response"][0]["players"].append(
                second_player["response"][0]["players"][0]
            )

        payloads[index] = payload

    service = FakeDataService(fixtures, payloads)

    result = collect_players_match_history(
        service, 39, 2024, 10, [100, 101], last=30
    )

    assert result[100]["evidence"]["appearances"] == 10
    assert result[101]["evidence"]["appearances"] == 10
    assert service.requested == list(range(12, 2, -1))


def test_rejects_history_limit_above_thirty():
    service = FakeDataService([], {})

    with pytest.raises(ValueError, match="no puede superar 30"):
        collect_player_match_history(
            service, 39, 2024, 10, 100, last=31
        )



def test_provider_error_marks_history_incomplete_and_stops_collection():
    class FailingDataService(FakeDataService):
        def get_fixture_players(self, fixture_id):
            self.requested.append(fixture_id)
            if fixture_id == 102:
                raise RuntimeError("provider unavailable")
            return self.payloads.get(fixture_id, {})

    service = FailingDataService(
        [
            {"fixture_id": 101, "date": "2024-05-10"},
            {"fixture_id": 102, "date": "2024-05-05"},
            {"fixture_id": 103, "date": "2024-05-01"},
        ],
        {101: make_payload(), 103: make_payload()},
    )

    result = collect_player_match_history(
        service, 39, 2024, 10, 100, last=3
    )

    assert len(result["matches"]) == 1
    assert result["evidence"]["collection_complete"] is False
    assert result["evidence"]["failed_fixture_count"] == 1
    assert service.requested == [101, 102]


def test_successful_history_is_marked_complete():
    service = FakeDataService(
        [{"fixture_id": 101, "date": "2024-05-10"}],
        {101: make_payload()},
    )

    result = collect_player_match_history(
        service, 39, 2024, 10, 100
    )

    assert result["evidence"]["collection_complete"] is True
    assert result["evidence"]["failed_fixture_count"] == 0



@pytest.mark.parametrize(
    "invalid_payload",
    [
        None,
        {},
        {"response": None},
        {"response": {}},
    ],
)
def test_malformed_provider_response_marks_history_incomplete(
    invalid_payload,
):
    service = FakeDataService(
        [{"fixture_id": 101, "date": "2024-05-10"}],
        {101: invalid_payload},
    )

    result = collect_player_match_history(
        service, 39, 2024, 10, 100, last=1
    )

    assert result["matches"] == []
    assert result["evidence"]["collection_complete"] is False
    assert result["evidence"]["failed_fixture_count"] == 1
    assert service.requested == [101]


def test_empty_valid_provider_response_keeps_history_complete():
    service = FakeDataService(
        [{"fixture_id": 101, "date": "2024-05-10"}],
        {101: {"response": []}},
    )

    result = collect_player_match_history(
        service, 39, 2024, 10, 100, last=1
    )

    assert result["matches"] == []
    assert result["evidence"]["collection_complete"] is True
    assert result["evidence"]["failed_fixture_count"] == 0



def test_grouped_history_marks_all_players_incomplete_on_provider_error():
    class FailingDataService(FakeDataService):
        def get_fixture_players(self, fixture_id):
            self.requested.append(fixture_id)
            if fixture_id == 102:
                return {"response": None}
            return self.payloads.get(fixture_id, {})

    first_payload = make_payload(player_id=100)
    second_player = make_payload(player_id=101)
    first_payload["response"][0]["players"].append(
        second_player["response"][0]["players"][0]
    )

    service = FailingDataService(
        [
            {"fixture_id": 101, "date": "2024-05-10"},
            {"fixture_id": 102, "date": "2024-05-05"},
            {"fixture_id": 103, "date": "2024-05-01"},
        ],
        {101: first_payload},
    )

    result = collect_players_match_history(
        service, 39, 2024, 10, [100, 101], last=3
    )

    assert set(result) == {100, 101}

    for player_id in (100, 101):
        history = result[player_id]
        assert len(history["matches"]) == 1
        assert history["evidence"]["collection_complete"] is False
        assert history["evidence"]["failed_fixture_count"] == 1

    assert service.requested == [101, 102]




def test_grouped_history_keeps_integrity_independent_after_provider_error():
    class FailingDataService(FakeDataService):
        def get_fixture_players(self, fixture_id):
            self.requested.append(fixture_id)
            if fixture_id == 11:
                return {"response": None}
            return self.payloads.get(fixture_id, {})

    fixtures = [
        {
            "fixture_id": index,
            "date": f"2024-05-{12-index:02d}",
        }
        for index in range(1, 12)
    ]

    payloads = {}

    for index in range(1, 11):
        first_player = make_payload(player_id=100)
        if index <= 8:
            second_player = make_payload(player_id=101)
            first_player["response"][0]["players"].append(
                second_player["response"][0]["players"][0]
            )
        payloads[index] = first_player

    service = FailingDataService(fixtures, payloads)

    result = collect_players_match_history(
        service, 39, 2024, 10, [100, 101], last=30
    )

    first = result[100]["evidence"]
    second = result[101]["evidence"]

    assert first["appearances"] == 10
    assert first["collection_complete"] is True
    assert first["failed_fixture_count"] == 0

    assert second["appearances"] == 8
    assert second["collection_complete"] is False
    assert second["failed_fixture_count"] == 1

    assert service.requested == list(range(1, 12))


def test_grouped_history_orders_fixtures_by_most_recent_date():
    fixtures = [
        {"fixture_id": 1, "date": "2024-05-01"},
        {"fixture_id": 2, "date": "2024-05-03"},
        {"fixture_id": 3, "date": "2024-05-02"},
    ]

    service = FakeDataService(
        fixtures,
        {
            1: make_payload(shots=1),
            2: make_payload(shots=2),
            3: make_payload(shots=3),
        },
    )

    result = collect_player_match_history(
        service, 39, 2024, 10, 100, last=3
    )

    assert service.requested == [2, 3, 1]
    assert [
        match["fixture_id"] for match in result["matches"]
    ] == [2, 3, 1]

def test_extractor_rejects_shots_on_target_above_total_shots():
    from app.engines.football.markets.player_markets import (
        extract_player_market_stats,
    )

    payload = make_payload(
        player_id=100,
        team_id=10,
        minutes=90,
        shots=2,
        shots_on_target=3,
    )

    result = extract_player_market_stats(payload)

    assert len(result) == 1
    assert result[0].total_shots == 2
    assert result[0].shots_on_target is None
