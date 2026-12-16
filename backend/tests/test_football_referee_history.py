import pytest

from app.engines.football.markets.referee_history import (
    collect_referee_card_history,
)


def make_payload(home_yellow=2, home_red=0, away_yellow=3, away_red=0):
    return {
        "response": [
            {
                "team": {"id": 10},
                "statistics": [
                    {"type": "Yellow Cards", "value": home_yellow},
                    {"type": "Red Cards", "value": home_red},
                ],
            },
            {
                "team": {"id": 20},
                "statistics": [
                    {"type": "Yellow Cards", "value": away_yellow},
                    {"type": "Red Cards", "value": away_red},
                ],
            },
        ]
    }


class FakeService:
    def __init__(self, count=10, payload=None):
        self.count = count
        self.payload = payload or make_payload()
        self.requested_ids = []

    def get_referee_fixture_ids(
        self, league_id, season, referee, before_date, max_matches
    ):
        assert league_id == 39
        assert season == 2024
        assert referee == "Árbitro A"
        assert before_date == "2024-05-20"
        return [
            {
                "fixture_id": index + 1,
                "date": f"2024-05-{19-index:02d}",
                "referee": referee,
            }
            for index in range(self.count)
        ]

    def get_fixture_statistics(self, fixture_id):
        self.requested_ids.append(fixture_id)
        return self.payload


def test_referee_history_calculates_complete_match_card_average():
    service = FakeService(count=10)

    result = collect_referee_card_history(
        service, 39, 2024, "Árbitro A", "2024-05-20"
    )

    assert result["status"] == "ok"
    assert result["evidence"]["matches_available"] == 10
    assert result["average_total_cards"] == 5.0
    assert result["recent_average"] == 5.0
    assert result["previous_average"] == 5.0
    assert result["recent_trend"] == "stable"
    assert result["probabilities_adjusted"] is False


def test_insufficient_referee_sample_does_not_calculate_average():
    result = collect_referee_card_history(
        FakeService(count=9), 39, 2024, "Árbitro A", "2024-05-20"
    )

    assert result["status"] == "insufficient_data"
    assert result["average_total_cards"] is None
    assert result["evidence"]["sufficient_data"] is False


def test_incomplete_card_statistics_are_excluded():
    payload = make_payload()
    payload["response"][1]["statistics"] = [
        item
        for item in payload["response"][1]["statistics"]
        if item["type"] != "Red Cards"
    ]

    result = collect_referee_card_history(
        FakeService(count=10, payload=payload),
        39,
        2024,
        "Árbitro A",
        "2024-05-20",
    )

    assert result["status"] == "insufficient_data"
    assert result["evidence"]["matches_available"] == 0
    assert result["evidence"]["skipped"]["incomplete_cards"] == 10


@pytest.mark.parametrize(
    "league_id,season,referee,before_date,last",
    [
        (0, 2024, "Árbitro A", "2024-05-20", 20),
        (39, 1999, "Árbitro A", "2024-05-20", 20),
        (39, 2024, "", "2024-05-20", 20),
        (39, 2024, "Árbitro A", "fecha-invalida", 20),
        (39, 2024, "Árbitro A", "2024-05-20", 0),
        (39, 2024, "Árbitro A", "2024-05-20", 100),
    ],
)
def test_invalid_referee_history_arguments_are_rejected(
    league_id, season, referee, before_date, last
):
    with pytest.raises(ValueError):
        collect_referee_card_history(
            FakeService(),
            league_id,
            season,
            referee,
            before_date,
            last,
        )


def test_unverifiable_fixture_history_is_unavailable_not_empty_sample():
    class UnverifiableService(FakeService):
        def get_referee_fixture_ids(
            self, league_id, season, referee, before_date, max_matches
        ):
            return None

    result = collect_referee_card_history(
        UnverifiableService(), 39, 2024, "Árbitro A", "2024-05-20"
    )

    assert result["status"] == "unavailable"
    assert result["reason"] == "fixture_history_incomplete_or_unverifiable"
    assert result["evidence"]["integrity_verified"] is False
    assert result["probabilities_adjusted"] is False
