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

def test_endpoint_applies_recent_form_adjustments_to_all_markets():
    from app.engines.football.poisson import (
        calculate_match_probabilities,
        calculate_over_under,
        calculate_both_teams_score,
        get_most_likely_scores,
    )

    payload = {
        "home_attack_avg": 1.5,
        "home_defense_avg": 1.0,
        "away_attack_avg": 1.2,
        "away_defense_avg": 1.1,
        "league_home_avg": 1.4,
        "league_away_avg": 1.1,
        "analysis": {
            "home_team": {
                "recent_matches": [
                    {"team_goals": 3, "opponent_goals": 0},
                    {"team_goals": 3, "opponent_goals": 0},
                    {"team_goals": 3, "opponent_goals": 0},
                ],
            },
            "away_team": {
                "recent_matches": [
                    {"team_goals": 3, "opponent_goals": 0},
                    {"team_goals": 3, "opponent_goals": 0},
                    {"team_goals": 3, "opponent_goals": 0},
                ],
            },
        },
    }

    response = client.post("/api/v1/football/predict", json=payload)

    assert response.status_code == 200
    data = response.json()
    expected = data["expected_goals"]
    home_goals = expected["home_expected_goals"]
    away_goals = expected["away_expected_goals"]
    details = data["analysis"]["probability_adjustments"]

    assert data["analysis"]["probabilities_adjusted"] is True
    assert details["applied"] is True
    assert 0.90 <= details["home_factor"] <= 1.10
    assert 0.90 <= details["away_factor"] <= 1.10

    assert data["match_probabilities"] == calculate_match_probabilities(
        home_goals, away_goals
    )
    assert data["over_under"] == calculate_over_under(home_goals, away_goals)
    assert data["both_teams_score"] == calculate_both_teams_score(
        home_goals, away_goals
    )
    assert data["most_likely_scores"] == get_most_likely_scores(
        home_goals, away_goals
    )



def test_api_recent_form_with_three_matches_adjusts_probabilities(monkeypatch):
    from app.engines.football.poisson import (
        calculate_match_probabilities,
        calculate_over_under,
        calculate_both_teams_score,
        get_most_likely_scores,
    )

    class FakeFootballDataService:
        def get_recent_team_form(self, league_id, season, team_id, last):
            assert league_id == 262
            assert season == 2024
            assert last == 5
            if team_id in (100, 200):
                return [
                    {"team_goals": 3, "opponent_goals": 0},
                    {"team_goals": 3, "opponent_goals": 0},
                    {"team_goals": 3, "opponent_goals": 0},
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
    details = data["analysis"]["probability_adjustments"]
    expected = data["expected_goals"]
    home_goals = expected["home_expected_goals"]
    away_goals = expected["away_expected_goals"]

    assert data["analysis"]["home_team"]["recent_form"]["matches_played"] == 3
    assert data["analysis"]["away_team"]["recent_form"]["matches_played"] == 3
    assert data["analysis"]["probabilities_adjusted"] is True
    assert details["applied"] is True
    assert 0.90 <= details["home_factor"] <= 1.10
    assert 0.90 <= details["away_factor"] <= 1.10

    assert data["match_probabilities"] == calculate_match_probabilities(
        home_goals, away_goals
    )
    assert data["over_under"] == calculate_over_under(home_goals, away_goals)
    assert data["both_teams_score"] == calculate_both_teams_score(
        home_goals, away_goals
    )
    assert data["most_likely_scores"] == get_most_likely_scores(
        home_goals, away_goals
    )


def test_api_home_away_stats_adjust_all_markets(monkeypatch):
    from app.engines.football.poisson import (
        calculate_match_probabilities, calculate_over_under,
        calculate_both_teams_score, get_most_likely_scores,
    )

    def payload(venue, played, wins, draws, losses, scored, conceded, clean):
        return {"response": [{
            "fixtures": {
                "played": {venue: played}, "wins": {venue: wins},
                "draws": {venue: draws}, "loses": {venue: losses},
            },
            "goals": {
                "for": {"total": {venue: scored}},
                "against": {"total": {venue: conceded}},
            },
            "clean_sheet": {venue: clean},
        }]}

    home_data = payload("home", 10, 7, 2, 1, 20, 8, 4)
    away_data = payload("away", 9, 3, 3, 3, 12, 11, 2)

    class FakeFootballDataService:
        def get_recent_team_form(self, league_id, season, team_id, last):
            return []

        def get_team_statistics(self, league_id, season, team_id):
            return {100: home_data, 200: away_data}[team_id]

    monkeypatch.setattr(
        "app.api.v1.football.FootballDataService", FakeFootballDataService
    )
    response = client.post("/api/v1/football/predict", json={
        "home_attack_avg": 1.5, "home_defense_avg": 1.0,
        "away_attack_avg": 1.2, "away_defense_avg": 1.1,
        "league_home_avg": 1.4, "league_away_avg": 1.1,
        "league_id": 262, "season": 2024,
        "home_team_id": 100, "away_team_id": 200,
    })

    assert response.status_code == 200
    data = response.json()
    analysis = data["analysis"]
    details = analysis["probability_adjustments"]
    home = analysis["home_team"]["home_away_stats"]
    away = analysis["away_team"]["home_away_stats"]

    assert home["venue"] == "home"
    assert home["matches_played"] == 10
    assert home["goals_scored_per_match"] == 2.0
    assert away["venue"] == "away"
    assert away["matches_played"] == 9
    assert away["goals_scored_per_match"] == 12 / 9
    assert analysis["probabilities_adjusted"] is True
    assert details["applied"] is True
    assert details["minimum_venue_matches"] == 5
    assert details["home_evidence_count"] == 2
    assert details["away_evidence_count"] == 2
    assert 0.90 <= details["home_factor"] <= 1.10
    assert 0.90 <= details["away_factor"] <= 1.10

    home_goals = data["expected_goals"]["home_expected_goals"]
    away_goals = data["expected_goals"]["away_expected_goals"]
    assert data["match_probabilities"] == calculate_match_probabilities(
        home_goals, away_goals
    )
    assert data["over_under"] == calculate_over_under(home_goals, away_goals)
    assert data["both_teams_score"] == calculate_both_teams_score(
        home_goals, away_goals
    )
    assert data["most_likely_scores"] == get_most_likely_scores(
        home_goals, away_goals
    )


def test_football_prediction_rejects_non_strict_api_identifiers():
    base_payload = {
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
    }

    for field, invalid_value in (
        ("league_id", "262"),
        ("league_id", True),
        ("season", "2024"),
        ("season", True),
        ("home_team_id", "100"),
        ("home_team_id", True),
        ("away_team_id", "200"),
        ("away_team_id", True),
    ):
        payload = {**base_payload, field: invalid_value}

        response = client.post(
            "/api/v1/football/predict",
            json=payload,
        )

        assert response.status_code == 422, (
            f"Se aceptó un identificador inválido: "
            f"{field}={invalid_value!r}"
        )
