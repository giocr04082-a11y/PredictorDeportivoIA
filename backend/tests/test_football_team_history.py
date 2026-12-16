from app.engines.football.markets.team_history import (
    collect_team_match_history,
)


def make_payload(home_id=10, away_id=20):
    return {
        "response": [
            {
                "team": {"id": home_id},
                "statistics": [
                    {"type": "Total Shots", "value": 12},
                    {"type": "Shots on Goal", "value": 5},
                    {"type": "Corner Kicks", "value": 6},
                    {"type": "Yellow Cards", "value": 2},
                    {"type": "Red Cards", "value": 1},
                ],
            },
            {
                "team": {"id": away_id},
                "statistics": [
                    {"type": "Total Shots", "value": 8},
                    {"type": "Shots on Goal", "value": 3},
                    {"type": "Corner Kicks", "value": 4},
                    {"type": "Yellow Cards", "value": 1},
                    {"type": "Red Cards", "value": 0},
                ],
            },
        ]
    }


class FakeDataService:
    def get_completed_fixture_ids(
        self, league_id, season, team_id, last
    ):
        assert league_id == 262
        assert season == 2024
        assert team_id == 10
        assert last == 10

        return [
            {
                "fixture_id": number,
                "date": f"2024-05-{number:02d}",
                "home_team_id": 10,
                "away_team_id": 20,
            }
            for number in range(1, 11)
        ]

    def get_fixture_statistics(self, fixture_id):
        return make_payload()


def test_collects_team_history_and_real_match_totals():
    result = collect_team_match_history(
        FakeDataService(), 262, 2024, 10
    )

    assert len(result["matches"]) == 10

    first = result["matches"][0]
    assert first["total_shots"] == 12
    assert first["shots_on_target"] == 5
    assert first["corners"] == 6
    assert first["yellow_cards"] == 2
    assert first["red_cards"] == 1
    assert first["total_cards"] == 3

    assert first["match_totals"]["total_shots"] == 20
    assert first["match_totals"]["shots_on_target"] == 8
    assert first["match_totals"]["corners"] == 10
    assert first["match_totals"]["total_cards"] == 4


def test_missing_statistics_are_not_converted_to_zero():
    class MissingStatsService(FakeDataService):
        def get_fixture_statistics(self, fixture_id):
            payload = make_payload()
            payload["response"][0]["statistics"] = [
                item for item in payload["response"][0]["statistics"]
                if item["type"] != "Corner Kicks"
            ]
            return payload

    result = collect_team_match_history(
        MissingStatsService(), 262, 2024, 10
    )

    assert result["matches"][0]["corners"] is None
    assert result["matches"][0]["match_totals"]["corners"] is None
    assert result["matches"][0]["total_shots"] == 12


def test_duplicate_team_rows_are_skipped_as_ambiguous():
    class DuplicateTeamService(FakeDataService):
        def get_fixture_statistics(self, fixture_id):
            payload = make_payload()
            payload["response"].append(payload["response"][0])
            return payload

    result = collect_team_match_history(
        DuplicateTeamService(), 262, 2024, 10
    )

    assert result["matches"] == []


def test_history_validates_boolean_identifiers():
    import pytest

    with pytest.raises(ValueError):
        collect_team_match_history(FakeDataService(), True, 2024, 10)

    with pytest.raises(ValueError):
        collect_team_match_history(FakeDataService(), 262, 2024, True)


def test_match_totals_are_missing_when_opponent_statistics_are_missing():
    class MissingOpponentStatsService(FakeDataService):
        def get_fixture_statistics(self, fixture_id):
            payload = make_payload()
            payload["response"][1]["statistics"] = [
                item
                for item in payload["response"][1]["statistics"]
                if item["type"] != "Total Shots"
            ]
            return payload

    result = collect_team_match_history(
        MissingOpponentStatsService(), 262, 2024, 10
    )

    first = result["matches"][0]

    assert first["total_shots"] == 12
    assert first["match_totals"]["total_shots"] is None
    assert first["match_totals"]["corners"] == 10


def test_total_cards_are_missing_when_a_card_statistic_is_missing():
    class MissingRedCardsService(FakeDataService):
        def get_fixture_statistics(self, fixture_id):
            payload = make_payload()
            payload["response"][1]["statistics"] = [
                item
                for item in payload["response"][1]["statistics"]
                if item["type"] != "Red Cards"
            ]
            return payload

    result = collect_team_match_history(
        MissingRedCardsService(), 262, 2024, 10
    )

    first = result["matches"][0]

    assert first["total_cards"] == 3
    assert first["match_totals"]["total_cards"] is None


def test_none_fixture_list_returns_empty_history():
    class NoneFixturesService(FakeDataService):
        def get_completed_fixture_ids(self, **kwargs):
            return None

    result = collect_team_match_history(
        NoneFixturesService(), 262, 2024, 10
    )

    assert result["matches"] == []
    assert result["evidence"]["total_shots"]["matches_available"] == 0


def test_malformed_fixture_entries_are_skipped():
    class MalformedFixturesService(FakeDataService):
        def get_completed_fixture_ids(self, **kwargs):
            return [
                None,
                "invalid",
                {
                    "fixture_id": 1,
                    "date": "2024-05-01",
                    "home_team_id": 10,
                    "away_team_id": 20,
                },
            ]

    result = collect_team_match_history(
        MalformedFixturesService(), 262, 2024, 10
    )

    assert len(result["matches"]) == 1
    assert result["matches"][0]["fixture_id"] == 1


def test_statistics_failure_does_not_stop_remaining_fixtures():
    class FailingStatsService(FakeDataService):
        def get_completed_fixture_ids(self, **kwargs):
            return [
                {
                    "fixture_id": number,
                    "date": f"2024-05-{number:02d}",
                    "home_team_id": 10,
                    "away_team_id": 20,
                }
                for number in range(1, 11)
            ]

        def get_fixture_statistics(self, fixture_id):
            if fixture_id == 1:
                raise RuntimeError("Error simulado del proveedor")
            return make_payload()

    result = collect_team_match_history(
        FailingStatsService(), 262, 2024, 10
    )

    assert len(result["matches"]) == 9
    assert result["evidence"]["total_shots"]["matches_available"] == 9
    assert result["evidence"]["total_shots"]["sufficient_data"] is False



def test_third_team_does_not_contaminate_match_totals():
    class ThirdTeamService(FakeDataService):
        def get_fixture_statistics(self, fixture_id):
            payload = make_payload()
            payload["response"].append({
                "team": {"id": 99},
                "statistics": [
                    {"type": "Total Shots", "value": 50},
                    {"type": "Shots on Goal", "value": 30},
                    {"type": "Corner Kicks", "value": 15},
                    {"type": "Yellow Cards", "value": 4},
                    {"type": "Red Cards", "value": 1},
                ],
            })
            return payload

    result = collect_team_match_history(
        ThirdTeamService(), 262, 2024, 10
    )

    first = result["matches"][0]
    assert first["total_shots"] == 12
    assert first["match_totals"]["total_shots"] is None
    assert first["match_totals"]["corners"] is None
    assert result["collection_complete"] is False


def test_history_rejects_fixture_without_real_participant_ids():
    class MissingParticipantsService(FakeDataService):
        def get_completed_fixture_ids(self, **kwargs):
            return [
                {
                    "fixture_id": number,
                    "date": f"2024-05-{number:02d}",
                }
                for number in range(1, 11)
            ]

    result = collect_team_match_history(
        MissingParticipantsService(), 262, 2024, 10
    )

    assert result["matches"] == []
    assert result["collection_complete"] is False
    assert result["collection"]["invalid_fixtures_skipped"] == 10
