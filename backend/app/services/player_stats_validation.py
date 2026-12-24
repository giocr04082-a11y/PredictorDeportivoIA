from __future__ import annotations

import math
from collections import defaultdict
from datetime import date
from typing import Any


MIN_MATCHES = 5
MIN_MINUTES = 300

NUMERIC_FIELDS = (
    "minutes",
    "shots",
    "shots_on_target",
    "goals",
    "assists",
)


def _number(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None

    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None

    try:
        number = float(value)
    except (TypeError, ValueError):
        return None

    if not math.isfinite(number) or number < 0:
        return None

    if not number.is_integer():
        return None

    return int(number)


def _text(value: Any) -> str | None:
    if value is None:
        return None

    value = str(value).strip()
    return value or None


def _valid_date(value: Any) -> str | None:
    raw = _text(value)
    if not raw:
        return None

    try:
        return date.fromisoformat(raw[:10]).isoformat()
    except ValueError:
        return None


def normalize_player_record(row: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(row, dict):
        raise TypeError("El registro debe ser un diccionario.")

    player_name = _text(row.get("player_name") or row.get("name"))
    team = _text(row.get("team"))
    home = _text(row.get("home_team") or row.get("home"))
    away = _text(row.get("away_team") or row.get("away"))
    match_date = _valid_date(row.get("date"))

    normalized = {
        "provider": _text(row.get("provider")),
        "date": match_date,
        "match_id": _text(row.get("match_id")),
        "home_team": home,
        "away_team": away,
        "team": team,
        "player_id": _text(row.get("player_id")),
        "player_name": player_name,
        "position": _text(row.get("position")),
        "starter": row.get("starter"),
        "validation_errors": [],
    }

    for field in NUMERIC_FIELDS:
        raw = row.get(field)
        normalized[field] = _number(raw)

        if raw is not None and str(raw).strip() != "":
            if normalized[field] is None:
                normalized["validation_errors"].append(
                    f"Valor inválido en {field}."
                )

    if not player_name:
        normalized["validation_errors"].append(
            "Falta el nombre del jugador."
        )

    if not team:
        normalized["validation_errors"].append(
            "Falta el equipo del jugador."
        )

    if not match_date:
        normalized["validation_errors"].append(
            "Fecha ausente o inválida."
        )

    if not home or not away:
        normalized["validation_errors"].append(
            "Faltan los equipos del encuentro."
        )

    if home and away and home.casefold() == away.casefold():
        normalized["validation_errors"].append(
            "El local y visitante no pueden ser el mismo equipo."
        )

    if team and home and away:
        participants = {home.casefold(), away.casefold()}
        if team.casefold() not in participants:
            normalized["validation_errors"].append(
                "El equipo del jugador no participa en el encuentro."
            )

    shots = normalized["shots"]
    sot = normalized["shots_on_target"]

    if shots is not None and sot is not None and sot > shots:
        normalized["validation_errors"].append(
            "Tiros a puerta superiores al total de tiros."
        )

    return normalized


def validate_player_records(
    rows: list[dict[str, Any]],
) -> dict[str, Any]:

    if not isinstance(rows, list):
        raise TypeError("Se esperaba una lista de registros.")

    valid_records = []
    rejected_records = []
    seen = set()

    for index, raw in enumerate(rows):
        try:
            record = normalize_player_record(raw)
        except (TypeError, ValueError) as error:
            rejected_records.append({
                "index": index,
                "reason": str(error),
            })
            continue

        if record["validation_errors"]:
            rejected_records.append({
                "index": index,
                "player": record["player_name"],
                "errors": record["validation_errors"],
            })
            continue

        fixture_identity = (
            record["match_id"]
            if record["match_id"]
            else (
                record["date"],
                record["home_team"].casefold(),
                record["away_team"].casefold(),
            )
        )

        player_identity = (
            record["player_id"]
            or record["player_name"].casefold()
        )

        identity = (
            record["provider"],
            fixture_identity,
            player_identity,
            record["team"].casefold(),
        )

        if identity in seen:
            rejected_records.append({
                "index": index,
                "player": record["player_name"],
                "errors": ["Registro duplicado."],
            })
            continue

        seen.add(identity)
        valid_records.append(record)

    grouped = defaultdict(list)

    for record in valid_records:
        key = (
            record["player_id"] or record["player_name"].casefold(),
            record["team"].casefold(),
        )
        grouped[key].append(record)

    players = []

    for matches in grouped.values():
        matches.sort(key=lambda item: item["date"])

        def total(field: str) -> int | None:
            values = [item[field] for item in matches]

            if not values or any(value is None for value in values):
                return None

            return sum(values)

        minutes = total("minutes")
        shots = total("shots")
        sot = total("shots_on_target")

        if len(matches) < MIN_MATCHES:
            status = "insufficient_history"
        elif minutes is None or minutes < MIN_MINUTES:
            status = "insufficient_minutes"
        elif shots is None or sot is None:
            status = "insufficient_shot_data"
        else:
            status = "historical_data_available"

        players.append({
            "player_id": matches[-1]["player_id"],
            "player_name": matches[-1]["player_name"],
            "team": matches[-1]["team"],
            "matches_with_records": len(matches),
            "minutes": minutes,
            "shots": shots,
            "shots_on_target": sot,
            "average_shots_per_match": (
                round(shots / len(matches), 3)
                if shots is not None else None
            ),
            "average_sot_per_match": (
                round(sot / len(matches), 3)
                if sot is not None else None
            ),
            "individual_market_status": status,
        })

    return {
        "status": "available" if valid_records else "no_valid_records",
        "records_received": len(rows),
        "records_valid": len(valid_records),
        "records_rejected": len(rejected_records),
        "players": players,
        "rejected": rejected_records,
        "minimum_matches_required": MIN_MATCHES,
        "minimum_minutes_required": MIN_MINUTES,
        "warning": (
            "El historial no garantiza titularidad ni participación "
            "en el próximo encuentro."
        ),
    }


def evaluate_player_for_fixture(
    player_history: dict[str, Any],
    lineup_confirmed: bool,
) -> dict[str, Any]:

    if not lineup_confirmed:
        return {
            "status": "pending_lineup",
            "eligible": False,
            "reason": "Alineación todavía no confirmada.",
        }

    if (
        player_history.get("individual_market_status")
        != "historical_data_available"
    ):
        return {
            "status": "insufficient_history",
            "eligible": False,
            "reason": "Historial individual insuficiente o incompleto.",
        }

    return {
        "status": "historical_data_available",
        "eligible": True,
        "reason": (
            "Historial individual validado y alineación confirmada. "
            "La disponibilidad de datos debe comprobarse para el encuentro."
        ),
    }
