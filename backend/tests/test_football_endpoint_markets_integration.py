from fastapi.testclient import TestClient

from app.main import app
from app.api.v1.football import (
    _add_fixture_lineup_players,
    _add_player_injuries,
    _extract_player_injuries,
)
from app.schemas.football import (
    FootballAnalysisContext,
    PlayerAvailabilityContext,
    PlayerContext,
)


client = TestClient(app)


class FakeFootballDataService:
    def get_recent_team_form(self, league_id, season, team_id, last):
        return []

    def get_completed_fixture_ids(
        self, league_id, season, team_id, last
    ):
        return [
            {
                "fixture_id": number,
                "date": f"2024-05-{number:02d}",
            }
            for number in range(1, 11)
        ]

    def get_fixture_statistics(self, fixture_id):
        return {
            "response": [
                {
                    "team": {"id": 10},
                    "statistics": [
                        {"type": "Total Shots", "value": 12},
                        {"type": "Shots on Goal", "value": 5},
                        {"type": "Corner Kicks", "value": 6},
                        {"type": "Yellow Cards", "value": 2},
                        {"type": "Red Cards", "value": 1},
                    ],
                },
                {
                    "team": {"id": 20},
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

    def get_fixture_lineups(self, fixture_id):
        return _sample_lineup()

    def get_fixture_players(self, fixture_id):
        return {
            "response": [
                {
                    "team": {"id": 10},
                    "players": [
                        {
                            "player": {
                                "id": 500,
                                "name": "Player One",
                            },
                            "statistics": [
                                {
                                    "games": {"minutes": 90},
                                    "shots": {
                                        "total": 5,
                                        "on": 2,
                                    },
                                }
                            ],
                        }
                    ],
                }
            ]
        }


def test_prediction_endpoint_uses_real_market_builders(monkeypatch):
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
            "league_id": 39,
            "season": 2024,
            "home_team_id": 10,
            "away_team_id": 20,
            "analysis": {
                "home_players": [
                    {
                        "player_id": 500,
                        "player_name": "Player One",
                        "expected_minutes": 75,
                        "availability": {
                            "status": "available",
                            "source": "test_manual",
                            "updated_at": "2026-12-10T00:00:00+00:00",
                            "confirmed": True,
                        },
                    }
                ]
            },
        },
    )

    assert response.status_code == 200, response.text

    data = response.json()

    # Mercados de goles.
    assert "expected_goals" in data
    assert "match_probabilities" in data
    assert "over_under" in data
    assert "both_teams_score" in data

    # Mercados colectivos reales.
    team_markets = data["team_markets"]

    assert team_markets["status"] == "ok"
    assert team_markets["home"]["team_id"] == 10
    assert team_markets["away"]["team_id"] == 20

    for side in ("home", "away"):
        for metric in (
            "total_shots",
            "shots_on_target",
            "corners",
            "yellow_cards",
            "red_cards",
            "total_cards",
        ):
            market = team_markets[side]["markets"][metric]
            assert market["status"] == "ok"
            assert market["evidence"]["matches_available"] == 10
            assert market["probabilities"]["1_plus"] is not None

    # Totales reales de ambos equipos.
    total_shots = team_markets["match_totals"]["markets"]["total_shots"]
    assert total_shots["status"] == "ok"
    assert total_shots["evidence"]["matches_available"] == 10

    # Mercados individuales reales del jugador.
    player_markets = data["player_shots_markets"]["home"]

    assert len(player_markets) == 1

    player = player_markets[0]

    assert player["player_id"] == 500
    assert player["status"] == "ok"
    assert player["evidence"]["appearances"] == 10

    assert player["markets"]["total_shots"]["status"] == "ok"
    assert player["markets"]["shots_on_target"]["status"] == "ok"

    assert player["markets"]["total_shots"]["probabilities"]["1+"] >= 0
    assert player["markets"]["shots_on_target"]["probabilities"]["1+"] >= 0

    # Todos los mercados colectivos de ambos equipos en el partido.
    for metric in (
        "total_shots",
        "shots_on_target",
        "corners",
        "yellow_cards",
        "red_cards",
        "total_cards",
    ):
        market = team_markets["match_totals"]["markets"][metric]
        assert market["status"] == "ok"
        assert market["evidence"]["matches_available"] == 10

        for threshold in ("1_plus", "2_plus", "3_plus"):
            assert market["probabilities"][threshold] is not None
            assert 0 <= market["probabilities"][threshold] <= 1

    # Las tres líneas de cada mercado individual.
    for metric in ("total_shots", "shots_on_target"):
        market = player["markets"][metric]
        for threshold in ("1+", "2+", "3+"):
            probability = market["probabilities"][threshold]
            assert probability is not None
            assert 0 <= probability <= 1

    # Los tiros totales y los tiros a puerta conservan
    # sus probabilidades independientes.
    assert (
        player["markets"]["total_shots"]["probabilities"]["1+"]
        >= player["markets"]["shots_on_target"]["probabilities"]["1+"]
    )


def _sample_lineup():
    return {
        "response": [
            {
                "team": {"id": 10},
                "startXI": [
                    {"player": {"id": 500, "name": "Player One"}}
                ],
                "substitutes": [
                    {"player": {"id": 501, "name": "Player Two"}}
                ],
            },
            {
                "team": {"id": 20},
                "startXI": [],
                "substitutes": [],
            },
        ]
    }


def test_lineups_add_players_without_inventing_expected_minutes():
    context = _add_fixture_lineup_players(
        None, _sample_lineup(), 10, 20
    )

    players = {p.player_id: p for p in context.home_players}

    assert set(players) == {500, 501}
    assert players[500].lineup_role == "starter"
    assert players[501].lineup_role == "substitute"
    assert players[500].expected_minutes is None
    assert players[501].expected_minutes is None


def test_lineups_preserve_manual_expected_minutes():
    context = FootballAnalysisContext(
        home_players=[
            PlayerContext(
                player_id=500,
                player_name="Player One",
                expected_minutes=75,
            )
        ]
    )

    context = _add_fixture_lineup_players(
        context, _sample_lineup(), 10, 20
    )

    players = {p.player_id: p for p in context.home_players}

    assert set(players) == {500, 501}
    assert players[500].lineup_role == "starter"
    assert players[501].lineup_role == "substitute"
    assert players[500].expected_minutes == 75
    assert players[501].expected_minutes is None


def test_prediction_endpoint_loads_fixture_lineups_automatically(monkeypatch):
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
            "league_id": 39,
            "season": 2024,
            "fixture_id": 12345,
            "home_team_id": 10,
            "away_team_id": 20,
        },
    )

    assert response.status_code == 200, response.text

    data = response.json()
    players = data["player_shots_markets"]["home"]
    players_by_id = {player["player_id"]: player for player in players}

    assert set(players_by_id) == {500, 501}
    assert players_by_id[500]["status"] == "missing_expected_minutes"
    assert players_by_id[501]["status"] == "insufficient_data"


def test_fixture_lineup_confirms_availability_without_inventing_minutes():
    context = _add_fixture_lineup_players(
        None, _sample_lineup(), 10, 20
    )

    players = {player.player_id: player for player in context.home_players}

    assert players[500].availability.status == "available"
    assert players[500].availability.source == "fixture_lineup"
    assert players[500].availability.confirmed is True
    assert players[500].expected_minutes is None


def test_confirmed_injury_overrides_lineup_availability():
    context = _add_fixture_lineup_players(
        None, _sample_lineup(), 10, 20
    )

    injury = {
        "player_name": "Player One",
        "status": "injured",
        "source": "API-Football injuries",
        "updated_at": "2026-12-10T00:00:00+00:00",
        "confirmed": True,
        "reason": "Lesión reportada",
        "reported_at": None,
    }

    context = _add_player_injuries(context, "home_team", [injury])
    player = next(p for p in context.home_players if p.player_id == 500)

    assert player.availability.status == "injured"
    assert player.availability.source == "API-Football injuries"


def test_manual_availability_is_preserved_over_lineup_and_injury():
    manual_availability = PlayerAvailabilityContext(
        status="doubtful",
        source="manual",
        updated_at="2026-12-10T00:00:00+00:00",
        confirmed=False,
    )

    context = FootballAnalysisContext(
        home_players=[
            PlayerContext(
                player_id=500,
                player_name="Player One",
                availability=manual_availability,
            )
        ]
    )

    context = _add_fixture_lineup_players(
        context, _sample_lineup(), 10, 20
    )

    injury = {
        "player_name": "Player One",
        "status": "injured",
        "source": "API-Football injuries",
        "updated_at": "2026-12-10T00:00:00+00:00",
        "confirmed": True,
        "reason": "Lesión reportada",
        "reported_at": None,
    }

    context = _add_player_injuries(context, "home_team", [injury])
    player = next(p for p in context.home_players if p.player_id == 500)

    assert player.availability.status == "doubtful"
    assert player.availability.source == "manual"


def test_injury_extractor_preserves_only_valid_player_ids():
    payload = {
        "response": [
            {
                "player": {
                    "id": 700,
                    "name": "Player Seven",
                    "type": "Missing Fixture",
                    "reason": "Knee injury",
                },
                "team": {"id": 10},
            },
            {
                "player": {
                    "id": True,
                    "name": "Player Eight",
                    "type": "Missing Fixture",
                    "reason": "Knee injury",
                },
                "team": {"id": 10},
            },
        ]
    }

    injuries = _extract_player_injuries(payload)

    assert len(injuries) == 2
    assert injuries[0]["player_id"] == 700
    assert injuries[1]["player_id"] is None


def test_injury_association_uses_exact_player_id_with_duplicate_names():
    context = FootballAnalysisContext(
        home_players=[
            PlayerContext(player_id=500, player_name="Same Name"),
            PlayerContext(player_id=600, player_name="Same Name"),
        ]
    )

    injury = {
        "player_id": 600,
        "player_name": "Same Name",
        "status": "injured",
        "source": "API-Football injuries",
        "updated_at": "2026-12-10T00:00:00+00:00",
        "confirmed": True,
        "reason": "Lesión reportada",
        "reported_at": None,
    }

    context = _add_player_injuries(context, "home_team", [injury])
    players = {player.player_id: player for player in context.home_players}

    assert players[500].availability is None
    assert players[600].availability.status == "injured"


def test_injury_with_different_id_does_not_match_same_name_player():
    context = FootballAnalysisContext(
        home_players=[
            PlayerContext(player_id=500, player_name="Same Name"),
        ]
    )

    injury = {
        "player_id": 600,
        "player_name": "Same Name",
        "status": "injured",
        "source": "API-Football injuries",
        "updated_at": "2026-12-10T00:00:00+00:00",
        "confirmed": True,
        "reason": "Lesión reportada",
        "reported_at": None,
    }

    context = _add_player_injuries(context, "home_team", [injury])
    players = {player.player_id: player for player in context.home_players}

    assert set(players) == {500, 600}
    assert players[500].availability is None
    assert players[600].availability.status == "injured"


def test_injury_without_id_skips_ambiguous_duplicate_names():
    context = FootballAnalysisContext(
        home_players=[
            PlayerContext(player_id=500, player_name="Same Name"),
            PlayerContext(player_id=600, player_name="Same Name"),
        ]
    )

    injury = {
        "player_id": None,
        "player_name": "Same Name",
        "status": "injured",
        "source": "API-Football injuries",
        "updated_at": "2026-12-10T00:00:00+00:00",
        "confirmed": True,
        "reason": "Lesión reportada",
        "reported_at": None,
    }

    context = _add_player_injuries(context, "home_team", [injury])

    assert len(context.home_players) == 2
    assert all(player.availability is None for player in context.home_players)


def test_prediction_endpoint_returns_structured_plan_restriction(
    monkeypatch,
):
    from app.services.apisports_client import APISportsError

    class RejectedFootballDataService:
        def get_recent_team_form(self, *args, **kwargs):
            raise APISportsError(
                "plan_restricted",
                "Free plans do not have access to this season",
            )

    monkeypatch.setattr(
        "app.api.v1.football.FootballDataService",
        RejectedFootballDataService,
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
            "season": 2026,
            "home_team_id": 2295,
            "away_team_id": 2278,
        },
    )

    assert response.status_code == 502
    detail = response.json()["detail"]
    assert detail["code"] == "plan_restricted"
    assert "Free plans" in detail["message"]
