from fastapi.testclient import TestClient

from app.main import app
from app.api.v1.football import (
    _extract_player_injuries,
    _add_player_injuries,
)
from app.schemas.football import (
    FootballAnalysisContext,
    PlayerAvailabilityContext,
    PlayerContext,
)

client = TestClient(app)


def test_extracts_injury():
    result = _extract_player_injuries({
        "response": [{
            "player": {
                "name": "Jugador Lesionado",
                "reason": "Knee Injury",
            }
        }]
    })

    assert len(result) == 1
    assert result[0]["status"] == "injured"


def test_extracts_suspension():
    result = _extract_player_injuries({
        "response": [{
            "player": {
                "name": "Jugador Suspendido",
                "reason": "Suspended",
            }
        }]
    })

    assert len(result) == 1
    assert result[0]["status"] == "suspended"


def test_ignores_ambiguous_reason():
    assert _extract_player_injuries({
        "response": [{
            "player": {
                "name": "Jugador",
                "reason": "Unknown",
            }
        }]
    }) == []


def test_missing_data_does_not_invent_injuries():
    assert _extract_player_injuries({}) == []
    assert _extract_player_injuries({"response": None}) == []


def test_adds_home_injury():
    context = FootballAnalysisContext()
    injuries = [{
        "player_name": "Jugador Lesionado",
        "status": "injured",
        "source": "API-Football injuries",
        "updated_at": "2026-12-06T12:00:00+00:00",
        "confirmed": True,
    }]

    updated = _add_player_injuries(
        context, "home_team", injuries
    )

    assert len(updated.home_players) == 1
    assert updated.home_players[0].availability.status == "injured"


def test_adds_away_suspension():
    context = FootballAnalysisContext()
    injuries = [{
        "player_name": "Jugador Visitante",
        "status": "suspended",
        "source": "API-Football injuries",
        "updated_at": "2026-12-06T12:00:00+00:00",
        "confirmed": True,
    }]

    updated = _add_player_injuries(
        context, "away_team", injuries
    )

    assert updated.away_players[0].availability.status == "suspended"
    assert updated.home_players == []


def test_preserves_manual_availability():
    manual = PlayerAvailabilityContext(
        status="available",
        source="Manual",
        updated_at="2026-12-06T12:00:00+00:00",
        confirmed=True,
    )
    context = FootballAnalysisContext(
        home_players=[
            PlayerContext(
                player_name="Jugador",
                availability=manual,
            )
        ]
    )

    injuries = [{
        "player_name": "Jugador",
        "status": "injured",
        "source": "API-Football injuries",
        "updated_at": "2026-12-06T12:00:00+00:00",
        "confirmed": True,
    }]

    updated = _add_player_injuries(
        context, "home_team", injuries
    )

    assert updated.home_players[0].availability.status == "available"
    assert updated.home_players[0].availability.source == "Manual"


def test_does_not_duplicate_existing_player():
    context = FootballAnalysisContext(
        home_players=[PlayerContext(player_name="Jugador")]
    )
    injuries = [{
        "player_name": "jugador",
        "status": "injured",
        "source": "API-Football injuries",
        "updated_at": "2026-12-06T12:00:00+00:00",
        "confirmed": True,
    }]

    updated = _add_player_injuries(
        context, "home_team", injuries
    )

    assert len(updated.home_players) == 1
    assert updated.home_players[0].availability.status == "injured"


def test_endpoint_integrates_api_injuries(monkeypatch):
    class FakeFootballDataService:
        def get_recent_team_form(self, **kwargs):
            return []

        def get_player_injuries(self, **kwargs):
            if kwargs["team_id"] == 100:
                return {
                    "response": [{
                        "player": {
                            "name": "Lesionado Local",
                            "reason": "Knee Injury",
                        }
                    }]
                }

            return {"response": []}

    monkeypatch.setattr(
        "app.api.v1.football.FootballDataService",
        FakeFootballDataService,
    )

    response = client.post(
        "/api/v1/football/predict",
        json={
            "home_attack_avg": 1.5,
            "home_defense_avg": 1.0,
            "away_attack_avg": 1.2,
            "away_defense_avg": 1.1,
            "league_home_avg": 1.4,
            "league_away_avg": 1.1,
            "league_id": 262,
            "season": 2024,
            "home_team_id": 100,
            "away_team_id": 200,
        },
    )

    assert response.status_code == 200
    data = response.json()

    assert data["analysis"]["home_players"][0]["player_name"] == "Lesionado Local"
    assert data["analysis"]["home_players"][0]["availability"]["status"] == "injured"
