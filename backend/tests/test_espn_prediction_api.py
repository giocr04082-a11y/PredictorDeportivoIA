from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def _history(team_id, offset=0):
    rows = []
    for index in range(10):
        rows.append({
            "fixture_id": 1000 + offset + index,
            "date": f"2026-12-{index + 1:02d}",
            "team_goals": 1 + (index % 2),
            "opponent_goals": index % 2,
            "total_shots": 10 + index,
            "shots_on_target": 4 + (index % 3),
            "corners": 3 + (index % 4),
            "yellow_cards": 1 + (index % 2),
            "red_cards": 0,
            "total_cards": 1 + (index % 2),
            "match_totals": {
                "total_shots": 20 + index,
                "shots_on_target": 8 + index,
                "corners": 7 + index,
                "yellow_cards": 2 + (index % 2),
                "red_cards": 0,
                "total_cards": 2 + (index % 2),
            },
        })
    return {
        "team_id": team_id,
        "matches": rows,
        "collection_complete": True,
        "collection": {"fixtures_processed": 10, "failed_fixtures": 0},
    }


def test_espn_prediction_uses_verified_team_histories(monkeypatch):
    class FakeESPN:
        def get_event_competitors(self, league, event):
            assert league == "mex.1" and event == 123
            return {"home": {"id": 10}, "away": {"id": 20}}

        def get_match_summary(self, league, event):
            return {"header": {"competitions": [{"date": "2026-12-20T20:00Z", "status": {"type": {"state": "pre"}}}]}}

        def get_team_history(self, league, team, cutoff, limit):
            return _history(team, 0 if team == 10 else 100)

    monkeypatch.setattr("app.api.v1.football.ESPNDataService", FakeESPN)
    response = client.post("/api/v1/football/predict/espn", json={
        "league_slug": "mex.1", "event_id": 123,
        "home_team_id": 10, "away_team_id": 20,
    })
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["provider"] == "ESPN"
    assert data["analysis"]["goal_model_evidence"]["sufficient_data"] is True
    assert data["team_markets"]["home"]["markets"]["total_shots"]["status"] == "ok"
    assert data["player_shots_markets"]["status"] == "unavailable"


def test_espn_prediction_rejects_insufficient_history(monkeypatch):
    class FakeESPN:
        def get_event_competitors(self, league, event):
            return {"home": {"id": 10}, "away": {"id": 20}}

        def get_match_summary(self, league, event):
            return {"header": {"competitions": [{"date": "2026-12-20T20:00Z", "status": {"type": {"state": "pre"}}}]}}

        def get_team_history(self, league, team, cutoff, limit):
            return {"team_id": team, "matches": _history(team)["matches"][:4], "collection": {}}

    monkeypatch.setattr("app.api.v1.football.ESPNDataService", FakeESPN)
    response = client.post("/api/v1/football/predict/espn", json={
        "league_slug": "mex.1", "event_id": 123,
        "home_team_id": 10, "away_team_id": 20,
    })
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "insufficient_verified_history"


def test_espn_prediction_rejects_incomplete_collection_with_ten_matches(monkeypatch):
    class FakeESPN:
        def get_event_competitors(self, league, event):
            return {"home": {"id": 10}, "away": {"id": 20}}

        def get_match_summary(self, league, event):
            return {
                "header": {
                    "competitions": [{
                        "date": "2026-12-20T20:00Z",
                        "status": {"type": {"state": "pre"}},
                    }]
                }
            }

        def get_team_history(self, league, team, cutoff, limit):
            result = _history(team, 0 if team == 10 else 100)
            result["collection_complete"] = False
            result["collection"]["failed_fixtures"] = 1
            return result

    monkeypatch.setattr("app.api.v1.football.ESPNDataService", FakeESPN)
    response = client.post("/api/v1/football/predict/espn", json={
        "league_slug": "mex.1",
        "event_id": 123,
        "home_team_id": 10,
        "away_team_id": 20,
    })

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "insufficient_verified_history"
    assert detail["evidence"]["home_matches"] == 10
    assert detail["evidence"]["home_collection_complete"] is False
