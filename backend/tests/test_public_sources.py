from app.services.public_sources import (
    normalize_match,
    source_registry,
    public_sources_status,
    OpenMatchdayProvider,
    OpenFootballProvider,
    StatsBombProvider,
    FootballDataProvider,
)


def test_normalize_match_keeps_real_source_and_fields():
    row = {
        "Date": "22/12/2026",
        "HomeTeam": "Cruz Azul",
        "AwayTeam": "Tigres",
        "FTHG": "2",
        "FTAG": "1",
        "HS": "13",
        "HST": "6",
        "HC": "5",
    }

    match = normalize_match(row, "test-provider")

    assert match is not None
    assert match["provider"] == "test-provider"
    assert match["home_team"] == "Cruz Azul"
    assert match["away_team"] == "Tigres"
    assert match["home_goals"] == 2
    assert match["statistics"]["home_shots"] == 13
    assert match["statistics"]["home_shots_on_target"] == 6
    assert match["statistics"]["home_corners"] == 5


def test_normalize_match_rejects_missing_teams():
    assert normalize_match({"Date": "22/12/2026"}, "test") is None


def test_registry_has_seven_sources():
    names = {item["name"] for item in source_registry()}

    assert len(names) == 7
    assert "ESPN" not in names
    assert "API-Football" in names
    assert "FBref" in names
    assert "Understat" in names


def test_status_does_not_claim_prediction_integration():
    status = public_sources_status()

    assert status["prediction_integration"] is False


def test_openmatchday_rejects_unknown_competition():
    result = OpenMatchdayProvider().fetch("unknown")

    assert result.status == "invalid_competition"


def test_openfootball_rejects_unsafe_path():
    result = OpenFootballProvider().fetch("../other.txt")

    assert result.status == "invalid_file"


def test_normalize_open_matchday_schema():
    row = {
        "date": "2026-12-20",
        "home": "Cruz Azul",
        "away": "Tigres",
        "ft_home": "2",
        "ft_away": "1",
        "home_shots": "14",
        "away_shots": "8",
        "home_target": "6",
        "away_target": "3",
        "home_corners": "7",
        "away_corners": "2",
        "home_yellow": "2",
        "away_yellow": "4",
    }

    match = normalize_match(row, "open-matchday")

    assert match is not None
    assert match["home_team"] == "Cruz Azul"
    assert match["away_team"] == "Tigres"
    assert match["home_goals"] == 2
    assert match["away_goals"] == 1
    assert match["statistics"]["home_shots_on_target"] == 6
    assert match["statistics"]["away_shots_on_target"] == 3
    assert match["statistics"]["home_corners"] == 7
    assert match["statistics"]["away_yellow_cards"] == 4


def test_normalize_does_not_turn_missing_stats_into_zero():
    row = {
        "date": "2026-12-20",
        "home": "Cruz Azul",
        "away": "Tigres",
        "ft_home": "1",
        "ft_away": "0",
        "home_corners": "",
        "away_corners": None,
    }

    match = normalize_match(row, "open-matchday")

    assert match is not None
    assert "home_corners" not in match["statistics"]
    assert "away_corners" not in match["statistics"]


def test_normalize_rejects_invalid_numeric_stats():
    row = {
        "date": "2026-12-20",
        "home": "Cruz Azul",
        "away": "Tigres",
        "home_target": "dato-no-disponible",
    }

    match = normalize_match(row, "open-matchday")

    assert match is not None
    assert "home_shots_on_target" not in match["statistics"]


def test_openmatchday_rejects_invalid_season():
    result = OpenMatchdayProvider().fetch(
        competition="liga_mx",
        season="../2026",
    )
    assert result.status == "invalid_season"


def test_openmatchday_rejects_invalid_kind():
    result = OpenMatchdayProvider().fetch(
        competition="liga_mx",
        season="2627",
        kind="players",
    )
    assert result.status == "invalid_kind"


def test_football_data_mexico_schema():
    row = {
        "Country": "Mexico",
        "League": "Liga MX",
        "Season": "2026/2027",
        "Date": "21/07/2026",
        "Home": "Cruz Azul",
        "Away": "Tigres UANL",
        "HG": "2",
        "AG": "1",
        "Res": "H",
    }

    match = normalize_match(row, "football-data")

    assert match is not None
    assert match["date"] == "2026-07-21"
    assert match["home_team"] == "Cruz Azul"
    assert match["away_team"] == "Tigres UANL"
    assert match["home_goals"] == 2
    assert match["away_goals"] == 1
    assert match["source_competition"] == "Liga MX"
    assert match["source_season"] == "2026/2027"
    assert match["source_country"] == "Mexico"
    assert match["source_result"] == "H"
    assert match["statistics"] == {}


def test_football_data_keeps_missing_statistics_absent():
    row = {
        "League": "Liga MX",
        "Season": "2026/2027",
        "Date": "21/07/2026",
        "Home": "Cruz Azul",
        "Away": "Tigres",
        "HG": "0",
        "AG": "0",
        "HS": "",
        "HST": "",
        "HC": "",
    }

    match = normalize_match(row, "football-data")

    assert match is not None
    assert match["home_goals"] == 0
    assert match["away_goals"] == 0
    assert match["statistics"] == {}


def test_football_data_mexico_fetch_adds_provenance(monkeypatch):
    import app.services.public_sources as sources

    csv_text = (
        "Country,League,Season,Date,Home,Away,HG,AG,Res\n"
        "Mexico,Liga MX,2026/2027,21/07/2026,Cruz Azul,Tigres,2,1,H\n"
    )
    monkeypatch.setattr(sources, "_get_text", lambda url: csv_text)

    result = FootballDataProvider().fetch_mexico_csv()

    assert result.status == "available"
    assert result.records == 1
    assert result.data[0]["source_url"] == FootballDataProvider.MEXICO_URL
    assert result.data[0]["source_match_key"] == (
        "2026-07-21|cruz azul|tigres"
    )


def test_football_data_rejects_non_https_url():
    result = FootballDataProvider().fetch_csv("http://example.com/data.csv")
    assert result.status == "invalid_url"


def test_statsbomb_rejects_invalid_ids():
    provider = StatsBombProvider()
    assert provider.fetch_matches("../1", 1).status == "invalid_id"
    assert provider.fetch_matches(1, 0).status == "invalid_id"
    assert provider.fetch_events(True).status == "invalid_id"
    assert provider.fetch_lineups("abc").status == "invalid_id"


def test_statsbomb_fetch_matches_adds_provenance(monkeypatch):
    import app.services.public_sources as sources

    payload = [{
        "match_id": 123,
        "home_team": {"home_team_name": "Team A"},
        "away_team": {"away_team_name": "Team B"},
    }]
    monkeypatch.setattr(sources, "_get_json", lambda url: payload)

    result = StatsBombProvider().fetch_matches(competition_id=2, season_id=44)

    assert result.status == "available"
    assert result.records == 1
    assert result.data[0]["provider"] == "statsbomb"
    assert result.data[0]["source_competition_id"] == 2
    assert result.data[0]["source_season_id"] == 44
    assert result.data[0]["source_url"].endswith("/matches/2/44.json")


def test_statsbomb_fetch_events_marks_shots(monkeypatch):
    import app.services.public_sources as sources

    payload = [
        {"id": "event-1", "type": {"name": "Shot"}},
        {"id": "event-2", "type": {"name": "Pass"}},
    ]
    monkeypatch.setattr(sources, "_get_json", lambda url: payload)

    result = StatsBombProvider().fetch_events(123)

    assert result.status == "available"
    assert result.records == 2
    assert result.data[0]["is_shot_event"] is True
    assert result.data[1]["is_shot_event"] is False
    assert result.data[0]["source_match_id"] == 123
    assert result.data[0]["source_url"].endswith("/events/123.json")
    assert "1 eventos de tiro" in result.message


def test_statsbomb_fetch_lineups_adds_provenance(monkeypatch):
    import app.services.public_sources as sources

    payload = [{"team_id": 10, "team_name": "Team A", "lineup": []}]
    monkeypatch.setattr(sources, "_get_json", lambda url: payload)

    result = StatsBombProvider().fetch_lineups(123)

    assert result.status == "available"
    assert result.records == 1
    assert result.data[0]["provider"] == "statsbomb"
    assert result.data[0]["source_match_id"] == 123
    assert result.data[0]["source_url"].endswith("/lineups/123.json")


def test_statsbomb_rejects_unexpected_json_structure(monkeypatch):
    import app.services.public_sources as sources

    monkeypatch.setattr(sources, "_get_json", lambda url: {"unexpected": True})

    result = StatsBombProvider().fetch_matches(2, 44)
    assert result.status == "error"
    assert result.data is None


def test_openfootball_parser_reads_finished_match():
    content = """
= Liga MX 2024/25
▪ Apertura, Matchday 1
  Fri Jul 5 2024
    16:45  Puebla FC               v Santos Laguna            1-0 (0-0)
"""
    result = OpenFootballProvider.parse(
        content, "2024-25_mx1.txt", "https://example.test/season.txt"
    )

    assert len(result) == 1
    match = result[0]
    assert match["date"] == "2024-07-05"
    assert match["time"] == "16:45"
    assert match["home_team"] == "Puebla FC"
    assert match["away_team"] == "Santos Laguna"
    assert match["home_goals"] == 1
    assert match["away_goals"] == 0
    assert match["source_result"] == "finished"
    assert match["source_round"] == "Apertura, Matchday 1"
    assert match["statistics"]["home_shots"] is None


def test_openfootball_parser_keeps_fixture_without_score():
    content = """
▪ Clausura, Matchday 2
  Fri Jan 17 2025
    19:00  Puebla FC               v Atlético San Luis
"""
    result = OpenFootballProvider.parse(
        content, "2024-25_mx1.txt", "https://example.test/season.txt"
    )

    assert len(result) == 1
    assert result[0]["source_result"] == "scheduled"
    assert result[0]["home_goals"] is None
    assert result[0]["away_goals"] is None


def test_openfootball_parser_detects_year_change():
    content = """
▪ Clausura
  Fri Dec 20 2024
    19:00  Team A v Team B 1-0
  Fri Jan 10
    19:00  Team C v Team D 2-1
"""
    result = OpenFootballProvider.parse(
        content, "2024-25_mx1.txt", "https://example.test/season.txt"
    )

    assert result[0]["date"] == "2024-12-20"
    assert result[1]["date"] == "2025-01-10"


def test_openfootball_parser_adds_traceability():
    content = """
▪ Matchday 1
  Fri Jul 5 2024
    Puebla FC v Santos Laguna 1-0
"""
    result = OpenFootballProvider.parse(
        content, "2024-25_mx1.txt", "https://example.test/season.txt"
    )

    match = result[0]
    assert match["provider"] == "openfootball"
    assert match["source_competition"] == "Liga MX"
    assert match["source_season"] == "2024-25"
    assert match["source_url"].endswith("season.txt")
    assert match["source_match_key"] == "2024-07-05|puebla fc|santos laguna"



def test_registry_marks_only_audited_sources_as_verified():
    registry = {item["name"]: item for item in source_registry()}

    assert registry["Football-Data.co.uk"]["state"] == "connected_verified_limited"
    assert registry["StatsBomb Open Data"]["state"] == "connected_verified_selective_coverage"
    assert registry["open-matchday"]["state"] == "connected_verified_liga_mx_2026_27"
    assert registry["openfootball"]["state"] == "connected_verified_liga_mx_2024_25"
    assert registry["FBref"]["data"] == []
    assert registry["Understat"]["data"] == []


def test_verified_sources_are_not_claimed_as_prediction_integrated():
    status = public_sources_status()

    assert status["prediction_integration"] is False
    assert "deduplicación" in status["warning"]


def test_openfootball_date_parser_handles_year_rollover():
    parse_date = OpenFootballProvider._parse_date_line

    december = parse_date("Fri Dec 20 2024", None, 2024)
    january = parse_date("Fri Jan 10", december, 2024)

    assert str(december) == "2024-12-20"
    assert str(january) == "2025-01-10"


def test_openfootball_date_parser_rejects_invalid_dates():
    parse_date = OpenFootballProvider._parse_date_line

    assert parse_date("Fri Feb 30 2025", None, 2025) is None
    assert parse_date("not a date", None, 2025) is None
