from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_football_prediction_endpoint():
    response = client.post(
        "/api/v1/football/predict",
        json={
            "home_attack_avg": 1.5,
            "home_defense_avg": 1.0,
            "away_attack_avg": 1.2,
            "away_defense_avg": 1.1,
            "league_home_avg": 1.4,
            "league_away_avg": 1.1,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["sport"] == "football"
    assert "expected_goals" in data
    assert "match_probabilities" in data
    assert "over_under" in data
    assert "both_teams_score" in data
    assert "most_likely_scores" in data


def test_football_prediction_rejects_missing_fields():
    response = client.post(
        "/api/v1/football/predict",
        json={},
    )

    assert response.status_code == 422


def test_football_prediction_receives_analysis_context():
    response = client.post(
        "/api/v1/football/predict",
        json={
            "home_attack_avg": 1.5,
            "home_defense_avg": 1.0,
            "away_attack_avg": 1.2,
            "away_defense_avg": 1.1,
            "league_home_avg": 1.4,
            "league_away_avg": 1.1,
            "analysis": {
                "home_team": {
                    "matches_played": 10,
                    "wins": 6,
                    "draws": 2,
                    "losses": 2,
                },
                "home_players": [
                    {
                        "player_name": "Jugador de prueba",
                        "minutes_played": 800,
                        "goals": 5,
                        "assists": 2,
                    }
                ],
            },
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["analysis"]["context_received"] is True
    assert data["analysis"]["probabilities_adjusted"] is False
    assert data["analysis"]["data"]["home_team"]["wins"] == 6
    assert data["analysis"]["data"]["home_players"][0]["goals"] == 5


def test_analysis_context_does_not_change_probabilities():
    base_payload = {
        "home_attack_avg": 1.5,
        "home_defense_avg": 1.0,
        "away_attack_avg": 1.2,
        "away_defense_avg": 1.1,
        "league_home_avg": 1.4,
        "league_away_avg": 1.1,
    }

    base_response = client.post(
        "/api/v1/football/predict",
        json=base_payload,
    )

    context_payload = {
        **base_payload,
        "analysis": {
            "home_players": [
                {
                    "player_name": "Jugador de prueba",
                    "minutes_played": 800,
                    "goals": 5,
                    "assists": 2,
                }
            ]
        },
    }

    context_response = client.post(
        "/api/v1/football/predict",
        json=context_payload,
    )

    assert base_response.status_code == 200
    assert context_response.status_code == 200

    base_data = base_response.json()
    context_data = context_response.json()

    assert (
        base_data["match_probabilities"]
        == context_data["match_probabilities"]
    )

    assert (
        context_data["analysis"]["probabilities_adjusted"]
        is False
    )


def test_football_prediction_retrieves_recent_form_for_both_teams(
    monkeypatch,
):
    class FakeFootballDataService:
        def get_recent_team_form(
            self, league_id, season, team_id, last
        ):
            assert league_id == 262
            assert season == 2024
            assert last == 5

            if team_id == 100:
                return [
                    {"team_goals": 2, "opponent_goals": 0},
                    {"team_goals": 1, "opponent_goals": 1},
                ]

            if team_id == 200:
                return [
                    {"team_goals": 0, "opponent_goals": 1},
                    {"team_goals": 2, "opponent_goals": 1},
                ]

            raise AssertionError("ID de equipo inesperado")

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

    assert data["analysis"]["home_team"]["recent_form"]["data_available"]
    assert data["analysis"]["away_team"]["recent_form"]["data_available"]

    assert data["analysis"]["data"]["home_team"]["recent_matches"] == [
        {"team_goals": 2, "opponent_goals": 0},
        {"team_goals": 1, "opponent_goals": 1},
    ]

    assert data["analysis"]["data"]["away_team"]["recent_matches"] == [
        {"team_goals": 0, "opponent_goals": 1},
        {"team_goals": 2, "opponent_goals": 1},
    ]

    assert data["analysis"]["probabilities_adjusted"] is False


def test_football_prediction_preserves_manual_recent_form(
    monkeypatch,
):
    class FakeFootballDataService:
        def get_recent_team_form(
            self, league_id, season, team_id, last
        ):
            return [
                {"team_goals": 0, "opponent_goals": 5},
            ]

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
            "analysis": {
                "home_team": {
                    "recent_matches": [
                        {
                            "team_goals": 3,
                            "opponent_goals": 0,
                        }
                    ]
                }
            },
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["analysis"]["data"]["home_team"]["recent_matches"] == [
        {"team_goals": 3, "opponent_goals": 0}
    ]


def test_football_prediction_rejects_incomplete_api_identifiers():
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
        },
    )

    assert response.status_code == 422
