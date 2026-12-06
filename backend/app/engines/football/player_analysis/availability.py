
from datetime import datetime, timezone


VALID_STATUSES = {
    "available",
    "probable",
    "doubtful",
    "injured",
    "suspended",
}


def register_player_availability(
    player_name: str,
    status: str,
    source: str,
    updated_at: str,
    confirmed: bool,
) -> dict:
    """
    Registra la disponibilidad de un jugador.

    No inventa lesiones ni sanciones.
    Las lesiones y sanciones requieren confirmación.
    Las fechas se normalizan a UTC.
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

    if not isinstance(updated_at, str) or not updated_at.strip():
        raise ValueError("La fecha de actualización es obligatoria.")

    try:
        parsed_date = datetime.fromisoformat(
            updated_at.strip().replace("Z", "+00:00")
        )
    except ValueError:
        raise ValueError("La fecha debe tener formato ISO 8601.")

    if parsed_date.tzinfo is None:
        raise ValueError("La fecha debe incluir zona horaria.")

    if not isinstance(confirmed, bool):
        raise ValueError("confirmed debe ser verdadero o falso.")

    if normalized_status in {"injured", "suspended"} and not confirmed:
        raise ValueError(
            "Lesiones y sanciones deben estar confirmadas."
        )

    return {
        "player_name": player_name.strip(),
        "status": normalized_status,
        "source": source.strip(),
        "updated_at": parsed_date.astimezone(timezone.utc).isoformat(),
        "confirmed": confirmed,
    }
