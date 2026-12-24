from app.services import public_sources as ps


def run_persistence(monkeypatch, provider, records, url_hint=None):
    captured = []

    def fake_save_fixture_bundle(**kwargs):
        captured.append(kwargs)
        return {
            "fixture_id": kwargs["fixture"]["fixture_id"],
            "players_saved": 0,
        }

    monkeypatch.setattr(
        "app.services.espn_history_store.save_fixture_bundle",
        fake_save_fixture_bundle,
    )

    result = ps._persist_source_matches(
        provider,
        records,
        url_hint=url_hint,
    )
    return result, captured


def test_statsbomb_match_is_persisted(monkeypatch):
    records = [{
        "match_id": 987654,
        "match_date": "2025-05-10",
        "home_team": {"home_team_name": "Equipo Local"},
        "away_team": {"away_team_name": "Equipo Visitante"},
        "home_score": 2,
        "away_score": 1,
        "competition": {"competition_name": "La Liga"},
        "season": {"season_name": "2024/2025"},
    }]

    result, captured = run_persistence(
        monkeypatch, "statsbomb", records
    )

    assert result["fixtures_saved"] == 1
    assert result["fixtures_skipped"] == 0
    assert result["errors"] == []
    assert len(captured) == 1

    fixture = captured[0]["fixture"]
    assert fixture["home_team_name"] == "Equipo Local"
    assert fixture["away_team_name"] == "Equipo Visitante"
    assert fixture["home_score"] == 2
    assert fixture["away_score"] == 1
    assert fixture["season"] == 2024


def test_openfootball_match_is_persisted(monkeypatch):
    records = [{
        "date": "2025-05-10",
        "team1": "Equipo Local",
        "team2": "Equipo Visitante",
        "score": {"ft": [2, 1]},
        "_source_file": "2024-25/test.json",
    }]

    result, captured = run_persistence(
        monkeypatch, "openfootball", records
    )

    assert result["fixtures_saved"] == 1
    assert result["errors"] == []
    assert len(captured) == 1

    fixture = captured[0]["fixture"]
    assert fixture["home_score"] == 2
    assert fixture["away_score"] == 1
    assert fixture["event_date"] == "2025-05-10"


def test_football_data_match_is_persisted(monkeypatch):
    records = [{
        "Date": "10/05/2025",
        "HomeTeam": "Equipo Local",
        "AwayTeam": "Equipo Visitante",
        "FTHG": "2",
        "FTAG": "1",
        "HS": "12",
        "AS": "8",
    }]

    result, captured = run_persistence(
        monkeypatch,
        "football-data.co.uk",
        records,
        "https://www.football-data.co.uk/mmz4281/2425/MEX.csv",
    )

    assert result["fixtures_saved"] == 1
    assert result["errors"] == []
    assert len(captured) == 1

    fixture = captured[0]["fixture"]
    assert fixture["home_score"] == 2
    assert fixture["away_score"] == 1


def test_repeated_identical_record_generates_same_fixture_id(monkeypatch):
    records = [{
        "date": "2025-05-10",
        "team1": "Equipo Local",
        "team2": "Equipo Visitante",
        "score": {"ft": [2, 1]},
        "_source_file": "2024-25/test.json",
    }]

    first_result, first_saved = run_persistence(
        monkeypatch, "openfootball", records
    )
    second_result, second_saved = run_persistence(
        monkeypatch, "openfootball", records
    )

    assert first_result["fixtures_saved"] == 1
    assert second_result["fixtures_saved"] == 1
    assert first_saved[0]["fixture"]["fixture_id"] == (
        second_saved[0]["fixture"]["fixture_id"]
    )




def test_fixture_id_does_not_change_when_score_is_corrected(monkeypatch):
    base = {
        "date": "2025-05-10",
        "team1": "Equipo Local",
        "team2": "Equipo Visitante",
        "_source_file": "2024-25/test.json",
    }

    first, saved_first = run_persistence(
        monkeypatch, "openfootball",
        [{**base, "score": {"ft": [1, 0]}}],
    )
    second, saved_second = run_persistence(
        monkeypatch, "openfootball",
        [{**base, "score": {"ft": [2, 0]}}],
    )

    assert first["fixtures_saved"] == 1
    assert second["fixtures_saved"] == 1
    assert (
        saved_first[0]["fixture"]["fixture_id"]
        == saved_second[0]["fixture"]["fixture_id"]
    )


def test_corrected_score_updates_legacy_fixture_and_preserves_players(tmp_path):
    from app.services import espn_history_store as store
    import hashlib

    db_path = tmp_path / "legacy_history.sqlite3"
    home_id = "openfootball:team:equipo-local"
    away_id = "openfootball:team:equipo-visitante"

    old_identity = "|".join((
        "2025-05-10", "equipo-local", "equipo-visitante", "1", "0",
    ))
    old_digest = hashlib.sha256(
        old_identity.encode("utf-8")
    ).hexdigest()[:24]
    legacy_id = f"openfootball:fixture:{old_digest}"

    fixture = {
        "fixture_id": legacy_id,
        "event_date": "2025-05-10",
        "season": 2024,
        "competition": "Liga MX",
        "home_team_id": home_id,
        "home_team_name": "Equipo Local",
        "away_team_id": away_id,
        "away_team_name": "Equipo Visitante",
        "home_score": 1,
        "away_score": 0,
        "referee": None,
        "status": "FT",
    }

    team_stats = [
        {
            "team_id": home_id, "team_name": "Equipo Local",
            "total_shots": None, "shots_on_target": None,
            "corners": None, "yellow_cards": None, "red_cards": None,
        },
        {
            "team_id": away_id, "team_name": "Equipo Visitante",
            "total_shots": None, "shots_on_target": None,
            "corners": None, "yellow_cards": None, "red_cards": None,
        },
    ]

    store.save_fixture_bundle(
        fixture=fixture,
        team_stats=team_stats,
        player_stats=[{
            "player_id": "legacy-player-001",
            "player_name": "Jugador Histórico",
            "team_id": home_id,
            "appearances": 1,
            "minutes_played": 90,
            "total_shots": 2,
            "shots_on_target": 1,
        }],
        source="openfootball",
        db_path=str(db_path),
    )

    # Sin competición explícita: debe recuperar el histórico
    # mediante la coincidencia única de fecha y equipos.
    corrected_record = {
        "date": "2025-05-10",
        "team1": "Equipo Local",
        "team2": "Equipo Visitante",
        "score": {"ft": [2, 0]},
        "_source_file": "2024-25/test.json",
    }

    result = ps._persist_source_matches(
        "openfootball", [corrected_record], db_path=str(db_path),
    )

    assert result["fixtures_saved"] == 1
    assert result["errors"] == []

    connection = store._connect(str(db_path))
    try:
        fixtures = connection.execute("""
            SELECT fixture_id, home_score, away_score FROM fixtures
        """).fetchall()
        players = connection.execute("""
            SELECT player_id, total_shots, shots_on_target
            FROM player_fixture_stats
        """).fetchall()
        sources = connection.execute("""
            SELECT fixture_id, source_name FROM data_sources
        """).fetchall()

        assert len(fixtures) == 1
        assert fixtures[0]["fixture_id"] == legacy_id
        assert fixtures[0]["home_score"] == 2
        assert fixtures[0]["away_score"] == 0

        assert len(players) == 1
        assert players[0]["player_id"] == "legacy-player-001"
        assert players[0]["total_shots"] == 2
        assert players[0]["shots_on_target"] == 1

        assert len(sources) == 1
        assert sources[0]["fixture_id"] == legacy_id
        assert sources[0]["source_name"] == "openfootball"
    finally:
        connection.close()


def test_match_without_final_score_is_not_persisted(monkeypatch):
    records = [{
        "date": "2025-05-10",
        "team1": "Equipo Local",
        "team2": "Equipo Visitante",
        "score": {},
        "_source_file": "2024-25/test.json",
    }]

    result, captured = run_persistence(
        monkeypatch, "openfootball", records
    )

    assert result["fixtures_saved"] == 0
    assert captured == []
