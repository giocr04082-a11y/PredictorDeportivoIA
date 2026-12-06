
import pytest

from app.engines.football.player_analysis.availability import (
    register_player_availability,
)


def test_register_confirmed_injury():
    result = register_player_availability(
        "Jugador de prueba",
        "injured",
        "Fuente oficial",
        "2026-12-06T12:00:00Z",
        True,
    )
    assert result["status"] == "injured"
    assert result["confirmed"] is True
    assert result["source"] == "Fuente oficial"


def test_register_available_player():
    result = register_player_availability(
        "Jugador de prueba",
        "available",
        "Club oficial",
        "2026-12-06T12:00:00Z",
        True,
    )
    assert result["status"] == "available"


def test_unconfirmed_injury_rejected():
    with pytest.raises(ValueError):
        register_player_availability(
            "Jugador de prueba",
            "injured",
            "Fuente oficial",
            "2026-12-06T12:00:00Z",
            False,
        )


def test_unconfirmed_suspension_rejected():
    with pytest.raises(ValueError):
        register_player_availability(
            "Jugador de prueba",
            "suspended",
            "Fuente oficial",
            "2026-12-06T12:00:00Z",
            False,
        )


def test_invalid_status_rejected():
    with pytest.raises(ValueError):
        register_player_availability(
            "Jugador de prueba",
            "unknown",
            "Fuente oficial",
            "2026-12-06T12:00:00Z",
            True,
        )


def test_empty_player_name_rejected():
    with pytest.raises(ValueError):
        register_player_availability(
            "",
            "available",
            "Fuente oficial",
            "2026-12-06T12:00:00Z",
            True,
        )


def test_empty_source_rejected():
    with pytest.raises(ValueError):
        register_player_availability(
            "Jugador de prueba",
            "available",
            "",
            "2026-12-06T12:00:00Z",
            True,
        )


def test_invalid_date_rejected():
    with pytest.raises(ValueError):
        register_player_availability(
            "Jugador de prueba",
            "available",
            "Fuente oficial",
            "fecha incorrecta",
            True,
        )


def test_timezone_required():
    with pytest.raises(ValueError):
        register_player_availability(
            "Jugador de prueba",
            "available",
            "Fuente oficial",
            "2026-12-06T12:00:00",
            True,
        )


def test_confirmed_must_be_boolean():
    with pytest.raises(ValueError):
        register_player_availability(
            "Jugador de prueba",
            "available",
            "Fuente oficial",
            "2026-12-06T12:00:00Z",
            "yes",
        )

def test_status_is_normalized():
    result = register_player_availability(
        "Jugador de prueba",
        "INJURED",
        "Fuente oficial",
        "2026-12-06T12:00:00Z",
        True,
    )

    assert result["status"] == "injured"


def test_status_with_spaces_is_normalized():
    result = register_player_availability(
        "Jugador de prueba",
        "  Available  ",
        "Club oficial",
        "2026-12-06T12:00:00Z",
        True,
    )

    assert result["status"] == "available"

