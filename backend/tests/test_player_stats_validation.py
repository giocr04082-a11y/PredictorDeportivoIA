from app.services.player_stats_validation import (
    normalize_player_record,
    validate_player_records,
    evaluate_player_for_fixture,
)


def make_record(match_id, shots=3, sot=1, minutes=90):
    return {
        "provider": "test",
        "date": f"2026-07-{match_id:02d}",
        "match_id": str(match_id),
        "home": "Equipo A",
        "away": "Equipo B",
        "team": "Equipo A",
        "player_id": "jugador-1",
        "player_name": "Jugador de prueba",
        "minutes": minutes,
        "shots": shots,
        "shots_on_target": sot,
        "goals": 0,
        "assists": 0,
    }


def test_missing_statistics_remain_none():
    record = normalize_player_record({
        "date": "2026-07-01",
        "home": "A",
        "away": "B",
        "team": "A",
        "player_name": "Jugador",
        "shots": None,
        "shots_on_target": "",
    })

    assert record["shots"] is None
    assert record["shots_on_target"] is None


def test_rejects_more_sot_than_shots():
    record = normalize_player_record(
        make_record(1, shots=2, sot=4)
    )
    assert record["validation_errors"]


def test_rejects_invalid_date():
    record = normalize_player_record({
        **make_record(1),
        "date": "fecha-invalida",
    })
    assert record["validation_errors"]


def test_rejects_player_from_unrelated_team():
    record = normalize_player_record({
        **make_record(1),
        "team": "Equipo C",
    })
    assert record["validation_errors"]


def test_rejects_duplicate_player_match():
    result = validate_player_records([
        make_record(1),
        make_record(1),
    ])

    assert result["records_valid"] == 1
    assert result["records_rejected"] == 1


def test_five_matches_and_450_minutes_are_eligible():
    result = validate_player_records([
        make_record(1),
        make_record(2),
        make_record(3),
        make_record(4),
        make_record(5),
    ])

    player = result["players"][0]

    assert player["matches_with_records"] == 5
    assert player["minutes"] == 450
    assert player["shots"] == 15
    assert player["shots_on_target"] == 5
    assert player["individual_market_status"] == (
        "historical_data_available"
    )


def test_five_matches_but_only_90_minutes_are_not_eligible():
    result = validate_player_records([
        make_record(1, minutes=18),
        make_record(2, minutes=18),
        make_record(3, minutes=18),
        make_record(4, minutes=18),
        make_record(5, minutes=18),
    ])

    assert result["players"][0]["individual_market_status"] == (
        "insufficient_minutes"
    )


def test_incomplete_shot_data_is_not_zero():
    result = validate_player_records([
        make_record(1),
        make_record(2),
        make_record(3),
        make_record(4),
        {
            **make_record(5),
            "shots": None,
            "shots_on_target": None,
        },
    ])

    player = result["players"][0]

    assert player["shots"] is None
    assert player["shots_on_target"] is None
    assert player["individual_market_status"] == (
        "insufficient_shot_data"
    )


def test_confirmed_lineup_does_not_replace_history():
    result = evaluate_player_for_fixture(
        {"individual_market_status": "insufficient_history"},
        lineup_confirmed=True,
    )

    assert result["eligible"] is False


def test_unconfirmed_lineup_blocks_market():
    result = evaluate_player_for_fixture(
        {"individual_market_status": "historical_data_available"},
        lineup_confirmed=False,
    )

    assert result["eligible"] is False
    assert result["status"] == "pending_lineup"
