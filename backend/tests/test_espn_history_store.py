import pytest

from app.services.espn_history_store import (
    get_database_counts,
    get_fixture_bundle,
    init_database,
    save_fixture_bundle,
)


@pytest.fixture
def sample_fixture():
    return {
        "fixture_id": "401938872",
        "event_date": "2026-12-01T20:00:00Z",
        "season": 2026,
        "competition": "Liga MX",
        "home_team_id": "219",
        "home_team_name": "Guadalajara",
        "away_team_id": "218",
        "away_team_name": "Cruz Azul",
        "home_score": 2,
        "away_score": 1,
        "referee": None,
        "status": "post",
    }


@pytest.fixture
def sample_teams():
    return [
        {
            "team_id": "219",
            "team_name": "Guadalajara",
            "total_shots": 12,
            "shots_on_target": 5,
            "corners": 6,
            "yellow_cards": 2,
            "red_cards": 0,
        },
        {
            "team_id": "218",
            "team_name": "Cruz Azul",
            "total_shots": 8,
            "shots_on_target": 3,
            "corners": 4,
            "yellow_cards": 1,
            "red_cards": 0,
        },
    ]


@pytest.fixture
def sample_players():
    return [
        {
            "player_id": "1001",
            "player_name": "Jugador participante",
            "team_id": "219",
            "appearances": 1,
            "total_shots": 3,
            "shots_on_target": 2,
        },
        {
            "player_id": "1002",
            "player_name": "Jugador no participante",
            "team_id": "219",
            "appearances": 0,
            "total_shots": None,
            "shots_on_target": None,
        },
    ]


def test_database_initialization_is_idempotent(tmp_path):
    db = tmp_path / "test.sqlite3"

    init_database(db)
    init_database(db)

    assert get_database_counts(db) == {
        "fixtures": 0,
        "team_fixture_stats": 0,
        "player_fixture_stats": 0,
        "data_sources": 0,
    }


def test_save_and_retrieve_complete_fixture(
    tmp_path, sample_fixture, sample_teams, sample_players
):
    db = tmp_path / "test.sqlite3"

    result = save_fixture_bundle(
        sample_fixture,
        sample_teams,
        sample_players,
        db_path=db,
    )

    assert result["fixture_id"] == "401938872"
    assert result["teams_saved"] == 2
    assert result["players_saved"] == 2

    bundle = get_fixture_bundle("401938872", db)

    assert bundle["fixture"]["home_score"] == 2
    assert bundle["fixture"]["away_score"] == 1
    assert len(bundle["teams"]) == 2
    assert len(bundle["players"]) == 2
    assert bundle["sources"][0]["source_name"] == "ESPN"


def test_missing_values_remain_null(
    tmp_path, sample_fixture, sample_teams
):
    db = tmp_path / "test.sqlite3"

    sample_teams[0]["corners"] = None

    save_fixture_bundle(
        sample_fixture,
        sample_teams,
        [],
        db_path=db,
    )

    bundle = get_fixture_bundle("401938872", db)
    home = next(row for row in bundle["teams"] if row["team_id"] == "219")

    assert home["corners"] is None
    assert home["total_shots"] == 12


def test_non_participating_player_is_not_treated_as_zero_shots(
    tmp_path, sample_fixture, sample_teams, sample_players
):
    db = tmp_path / "test.sqlite3"

    save_fixture_bundle(
        sample_fixture,
        sample_teams,
        sample_players,
        db_path=db,
    )

    bundle = get_fixture_bundle("401938872", db)
    player = next(
        row for row in bundle["players"]
        if row["player_id"] == "1002"
    )

    assert player["appearances"] == 0
    assert player["total_shots"] is None
    assert player["shots_on_target"] is None


def test_saving_same_fixture_does_not_duplicate_records(
    tmp_path, sample_fixture, sample_teams, sample_players
):
    db = tmp_path / "test.sqlite3"

    for _ in range(2):
        save_fixture_bundle(
            sample_fixture,
            sample_teams,
            sample_players,
            db_path=db,
        )

    assert get_database_counts(db) == {
        "fixtures": 1,
        "team_fixture_stats": 2,
        "player_fixture_stats": 2,
        "data_sources": 1,
    }


def test_duplicate_players_are_rejected_without_saving(
    tmp_path, sample_fixture, sample_teams, sample_players
):
    db = tmp_path / "test.sqlite3"

    duplicated = sample_players + [sample_players[0].copy()]

    with pytest.raises(ValueError, match="Jugador duplicado"):
        save_fixture_bundle(
            sample_fixture,
            sample_teams,
            duplicated,
            db_path=db,
        )

    assert get_database_counts(db)["fixtures"] == 0


def test_same_home_and_away_team_is_rejected(
    tmp_path, sample_fixture
):
    db = tmp_path / "test.sqlite3"
    sample_fixture["away_team_id"] = sample_fixture["home_team_id"]

    with pytest.raises(ValueError, match="distintos"):
        save_fixture_bundle(
            sample_fixture,
            [],
            [],
            db_path=db,
        )

    assert get_database_counts(db)["fixtures"] == 0


def test_unknown_fixture_returns_none(tmp_path):
    db = tmp_path / "test.sqlite3"

    assert get_fixture_bundle("missing", db) is None


def test_empty_player_batch_preserves_existing_player_history(
    tmp_path, sample_fixture, sample_teams, sample_players
):
    db = tmp_path / "preserve_players.sqlite3"

    save_fixture_bundle(
        fixture=sample_fixture,
        team_stats=sample_teams,
        player_stats=sample_players,
        source="open-matchday",
        db_path=db,
    )

    before = get_fixture_bundle(sample_fixture["fixture_id"], db_path=db)
    assert len(before["players"]) == len(sample_players)

    # Una nueva descarga trae el partido y los equipos, pero ningún jugador.
    save_fixture_bundle(
        fixture=sample_fixture,
        team_stats=sample_teams,
        player_stats=[],
        source="open-matchday",
        db_path=db,
    )

    after = get_fixture_bundle(sample_fixture["fixture_id"], db_path=db)

    assert after["players"] == before["players"]
    assert len(after["players"]) == len(sample_players)


def test_valid_new_player_batch_replaces_previous_history(
    tmp_path, sample_fixture, sample_teams, sample_players
):
    db = tmp_path / "replace_players.sqlite3"

    save_fixture_bundle(
        fixture=sample_fixture,
        team_stats=sample_teams,
        player_stats=sample_players,
        source="open-matchday",
        db_path=db,
    )

    replacement = [{
        "player_id": "2001",
        "player_name": "Jugador actualizado",
        "team_id": "219",
        "appearances": 1,
        "minutes_played": 90,
        "total_shots": 2,
        "shots_on_target": 1,
    }]

    save_fixture_bundle(
        fixture=sample_fixture,
        team_stats=sample_teams,
        player_stats=replacement,
        source="open-matchday",
        db_path=db,
    )

    after = get_fixture_bundle(sample_fixture["fixture_id"], db_path=db)

    assert len(after["players"]) == 1
    assert after["players"][0]["player_id"] == "2001"
