from app.services.espn_data import ESPNDataService, ESPN_LEAGUES


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeClient:
    def __init__(self, payloads):
        self.payloads = payloads
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        for key, payload in self.payloads.items():
            if key in url:
                return FakeResponse(payload)
        raise AssertionError(f"URL inesperada: {url}")


def event(event_id="123", league="mex.1"):
    return {
        "id": event_id,
        "date": "2026-12-20T20:00Z",
        "name": "Home vs Away",
        "season": {"year": 2026},
        "competitions": [{
            "venue": {"fullName": "Estadio de prueba"},
            "status": {"type": {"state": "pre", "completed": False}},
            "competitors": [
                {"homeAway": "home", "score": "0", "team": {"id": "10", "displayName": "Home", "logo": "https://example.com/h.png"}, "statistics": [{"name": "totalShots", "displayValue": "12"}]},
                {"homeAway": "away", "score": "0", "team": {"id": "20", "displayName": "Away"}, "statistics": [{"name": "totalShots", "displayValue": "8"}]},
            ],
        }],
    }


def test_get_matches_defaults_to_general_espn_calendar():
    summary = {
        "header": {
            "season": {
                "name": "2026-27 English Carabao Cup, Quarterfinals",
                "year": 2026,
            },
            "uid": "s:600~l:3920~e:123",
        }
    }
    client = FakeClient({
        "all/scoreboard": {"events": [event()]},
        "all/summary": summary,
    })
    service = ESPNDataService(client=client)
    result = service.get_matches("2026-12-20")

    assert result["results"] == 1
    assert result["parameters"]["league"] == "all"
    assert result["response"][0]["teams"]["home"]["id"] == 10
    assert result["response"][0]["statistics"]["home"]["totalShots"] == "12"
    assert result["response"][0]["league"]["name"] == "2026-27 English Carabao Cup, Quarterfinals"
    assert result["response"][0]["league"]["id"] == 3920
    assert len(client.calls) == 2
    assert any("/all/scoreboard" in call[0] for call in client.calls)
    assert any("/all/summary" in call[0] for call in client.calls)

def test_get_matches_rejects_unknown_league():
    service = ESPNDataService(client=FakeClient({}))
    try:
        service.get_matches("2026-12-20", league_slug="unknown.1")
        assert False, "Debió rechazar la competición"
    except ValueError as error:
        assert "no reconocida" in str(error)


def test_get_match_summary_caches_and_verifies_competitors():
    payload = {
        "header": {"competitions": [{"competitors": [
            {"homeAway": "home", "team": {"id": "10", "displayName": "Home"}},
            {"homeAway": "away", "team": {"id": "20", "displayName": "Away"}},
        ]}]}
    }
    client = FakeClient({"summary": payload})
    service = ESPNDataService(client=client)
    result = service.get_event_competitors("mex.1", 123)
    assert result["home"]["id"] == 10
    assert result["away"]["id"] == 20
    service.get_match_summary("mex.1", 123)
    assert len(client.calls) == 1
    assert "/all/summary" in client.calls[0][0]


def test_supported_leagues_include_major_competitions():
    assert {"mex.1", "eng.1", "esp.1", "uefa.champions"}.issubset(ESPN_LEAGUES)

def test_espn_real_competition_status_and_score_objects():
    raw = event()
    competition = raw["competitions"][0]
    competition["status"] = {
        "type": {
            "state": "post",
            "completed": True,
            "detail": "FT",
            "shortDetail": "FT",
        }
    }
    competition["competitors"][0]["score"] = {
        "value": 0.0,
        "displayValue": "0",
    }
    competition["competitors"][1]["score"] = {
        "value": 2.0,
        "displayValue": "2",
    }

    normal = ESPNDataService._normalise_event(raw, "all")

    assert normal["fixture"]["status"]["short"] == "FT"
    assert normal["goals"]["home"] == 0
    assert normal["goals"]["away"] == 2


def test_espn_score_int_preserves_missing_and_rejects_invalid_values():
    assert ESPNDataService._score_int({"value": 2.0, "displayValue": "2"}) == 2
    assert ESPNDataService._score_int({"value": None, "displayValue": "1"}) == 1
    assert ESPNDataService._score_int({"value": None, "displayValue": "-"}) is None
    assert ESPNDataService._score_int(None) is None
    assert ESPNDataService._score_int(True) is None


def test_get_team_history_accepts_real_espn_completed_event():
    raw = event("401879206", "eng.1")
    raw["date"] = "2026-12-12T15:00Z"
    competition = raw["competitions"][0]
    competition["status"] = {
        "type": {
            "state": "post",
            "completed": True,
            "detail": "FT",
            "shortDetail": "FT",
        }
    }

    home, away = competition["competitors"]
    home["team"]["id"] = "370"
    away["team"]["id"] = "337"
    home["score"] = {"value": 0.0, "displayValue": "0"}
    away["score"] = {"value": 2.0, "displayValue": "2"}

    client = FakeClient({
        "all/teams/337/schedule": {"events": [raw]},
        "summary": {"boxscore": {"teams": []}},
    })
    service = ESPNDataService(client=client)

    result = service.get_team_history(
        "all", 337, "2026-12-19", limit=10
    )

    assert len(result["matches"]) == 1
    assert result["matches"][0]["fixture_id"] == 401879206
    assert result["matches"][0]["team_goals"] == 2
    assert result["matches"][0]["opponent_goals"] == 0
    assert result["collection"]["fixtures_received"] == 1
    assert result["collection"]["fixtures_processed"] == 1
    assert result["collection"]["failed_fixtures"] == 0
    assert result["collection_complete"] is False
    assert result["evidence"]["total_shots"]["sufficient_data"] is False


def test_get_team_history_calculates_match_total_cards_for_both_teams():
    raw = event("401879207", "eng.1")
    raw["date"] = "2026-12-12T15:00Z"
    competition = raw["competitions"][0]
    competition["status"] = {
        "type": {
            "state": "post",
            "completed": True,
            "detail": "FT",
            "shortDetail": "FT",
        }
    }

    home, away = competition["competitors"]
    home["team"]["id"] = "370"
    away["team"]["id"] = "337"
    home["score"] = {"value": 0, "displayValue": "0"}
    away["score"] = {"value": 2, "displayValue": "2"}

    boxscore = {
        "boxscore": {
            "teams": [
                {
                    "team": {"id": "337"},
                    "statistics": [
                        {"name": "yellowCards", "value": "2"},
                        {"name": "redCards", "value": "1"},
                    ],
                },
                {
                    "team": {"id": "370"},
                    "statistics": [
                        {"name": "yellowCards", "value": "1"},
                        {"name": "redCards", "value": "0"},
                    ],
                },
            ]
        }
    }
    client = FakeClient({
        "all/teams/337/schedule": {"events": [raw]},
        "summary": boxscore,
    })
    service = ESPNDataService(client=client)

    result = service.get_team_history("all", 337, "2026-12-19", limit=1)

    assert len(result["matches"]) == 1
    match = result["matches"][0]
    assert match["yellow_cards"] == 2
    assert match["red_cards"] == 1
    assert match["total_cards"] == 3
    assert match["match_totals"]["yellow_cards"] == 3
    assert match["match_totals"]["red_cards"] == 1
    assert match["match_totals"]["total_cards"] == 4
