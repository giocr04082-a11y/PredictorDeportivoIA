from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


class FakeFootballDataService:
    def get_countries(self, name=None):
        return {"endpoint": "countries", "name": name}

    def get_leagues(self, country=None, season=None, league_id=None):
        return {
            "endpoint": "leagues",
            "country": country,
            "season": season,
            "league_id": league_id,
        }

    def get_available_seasons(self):
        return {"endpoint": "seasons"}

    def get_teams(self, league_id, season):
        return {
            "endpoint": "teams",
            "league_id": league_id,
            "season": season,
        }

    def get_standings(self, league_id, season):
        return {
            "endpoint": "standings",
            "league_id": league_id,
            "season": season,
        }

    def get_matches(
        self, date=None, league_id=None, season=None,
        team_id=None, status=None
    ):
        return {
            "endpoint": "matches",
            "date": date,
            "league_id": league_id,
            "season": season,
            "team_id": team_id,
            "status": status,
        }


def test_catalog_routes_return_provider_data(monkeypatch):
    monkeypatch.setattr(
        "app.api.v1.football.FootballDataService",
        FakeFootballDataService,
    )

    assert client.get("/api/v1/football/countries").json() == {
        "endpoint": "countries",
        "name": None,
    }

    assert client.get(
        "/api/v1/football/leagues?country=Mexico&season=2024"
    ).json() == {
        "endpoint": "leagues",
        "country": "Mexico",
        "season": 2024,
        "league_id": None,
    }

    assert client.get("/api/v1/football/seasons").json() == {
        "endpoint": "seasons",
    }

    assert client.get(
        "/api/v1/football/teams?league_id=262&season=2024"
    ).json() == {
        "endpoint": "teams",
        "league_id": 262,
        "season": 2024,
    }

    assert client.get(
        "/api/v1/football/standings?league_id=262&season=2024"
    ).json() == {
        "endpoint": "standings",
        "league_id": 262,
        "season": 2024,
    }

    assert client.get(
        "/api/v1/football/matches?date=2024-05-20&team_id=100"
    ).json() == {
        "endpoint": "matches",
        "date": "2024-05-20",
        "league_id": None,
        "season": None,
        "team_id": 100,
        "status": None,
    }


def test_catalog_routes_reject_invalid_query_parameters():
    assert client.get(
        "/api/v1/football/teams?league_id=0&season=2024"
    ).status_code == 422

    assert client.get(
        "/api/v1/football/standings?league_id=262&season=1999"
    ).status_code == 422

    assert client.get(
        "/api/v1/football/matches"
    ).status_code == 400


def test_catalog_matches_reject_unpaired_league_and_season(monkeypatch):
    monkeypatch.setattr(
        "app.api.v1.football.FootballDataService",
        FakeFootballDataService,
    )

    response = client.get(
        "/api/v1/football/matches?league_id=262"
    )

    assert response.status_code == 400
    assert "juntas" in response.json()["detail"]
