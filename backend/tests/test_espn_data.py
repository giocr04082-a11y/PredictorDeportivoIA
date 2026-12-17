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


def test_get_matches_defaults_to_multiple_supported_competitions():
    client = FakeClient({"mex.1": {"events": [event()]}, "eng.1": {"events": [event("456")]}})
    service = ESPNDataService(client=client)
    # Reduce the catalog in this isolated test; production uses the full catalog.
    original = service.get_leagues
    service.get_leagues = lambda: original()[:2]
    import app.services.espn_data as module
    old = module.ESPN_LEAGUES.copy()
    try:
        module.ESPN_LEAGUES.clear()
        module.ESPN_LEAGUES.update({
            "mex.1": {"name": "Liga MX", "country": "México"},
            "eng.1": {"name": "Premier League", "country": "Inglaterra"},
        })
        result = service.get_matches("2026-12-20")
    finally:
        module.ESPN_LEAGUES.clear()
        module.ESPN_LEAGUES.update(old)
    assert result["results"] == 2
    assert {item["league"]["slug"] for item in result["response"]} == {"mex.1", "eng.1"}
    assert result["response"][0]["teams"]["home"]["id"] == 10
    assert result["response"][0]["statistics"]["home"]["totalShots"] == "12"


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


def test_supported_leagues_include_major_competitions():
    assert {"mex.1", "eng.1", "esp.1", "uefa.champions"}.issubset(ESPN_LEAGUES)
