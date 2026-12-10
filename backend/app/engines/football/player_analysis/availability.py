from datetime import datetime, timezone


VALID_STATUSES = {
    "available",
    "probable",
    "doubtful",
    "injured",
    "suspended",
    "unavailable",
}


def _parse_aware_date(value, field_name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} debe ser una fecha ISO 8601.")

    try:
        parsed = datetime.fromisoformat(
            value.strip().replace("Z", "+00:00")
        )
    except ValueError:
        raise ValueError(f"{field_name} debe tener formato ISO 8601.")

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field_name} debe incluir zona horaria.")

    return parsed.astimezone(timezone.utc).isoformat()


def register_player_availability(
    player_name: str,
    status: str,
    source: str,
    updated_at: str,
    confirmed: bool,
    reason: str | None = None,
    reported_at: str | None = None,
) -> dict:
    """
    Registra la disponibilidad de un jugador.

    Las lesiones, sanciones y ausencias requieren confirmación.
    updated_at representa la fecha de consulta o actualización.
    reported_at solo se proporciona si la fuente conoce la fecha
    real del reporte.
    """

    if not isinstance(player_name, str) or not player_name.strip():
        raise ValueError("El nombre del jugador es obligatorio.")

    if not isinstance(status, str):
        raise ValueError("El estado de disponibilidad no es válido.")

    normalized_status = status.strip().lower()

    if normalized_status not in VALID_STATUSES:
        raise ValueError("El estado de disponibilidad no es válido.")

    if not isinstance(source, str) or not source.strip():
        raise ValueError("La fuente de información es obligatoria.")

    normalized_updated_at = _parse_aware_date(
        updated_at,
        "La fecha de actualización",
    )

    if not isinstance(confirmed, bool):
        raise ValueError("confirmed debe ser verdadero o falso.")

    if normalized_status in {
        "injured",
        "suspended",
        "unavailable",
    } and not confirmed:
        raise ValueError(
            "Lesiones, sanciones y ausencias deben estar confirmadas."
        )

    if reason is not None and not isinstance(reason, str):
        raise ValueError("La razón debe ser texto o None.")

    result = {
        "player_name": player_name.strip(),
        "status": normalized_status,
        "source": source.strip(),
        "updated_at": normalized_updated_at,
        "confirmed": confirmed,
    }

    if reason is not None:
        result["reason"] = reason.strip()

    if reported_at is not None:
        result["reported_at"] = _parse_aware_date(
            reported_at,
            "La fecha del reporte",
        )

    return result
