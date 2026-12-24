"""Modelos Poisson independientes para mercados colectivos."""

import math

MINIMUM_MATCHES = 10
THRESHOLDS = (1, 2, 3)
TEAM_CORNER_THRESHOLDS = (4, 5, 6)
MATCH_CORNER_THRESHOLDS = (9, 10, 11)
VALID_METRICS = {
    "total_shots",
    "shots_on_target",
    "corners",
    "yellow_cards",
    "red_cards",
    "total_cards",
}


def _validate_metric(metric):
    if not isinstance(metric, str) or metric not in VALID_METRICS:
        raise ValueError("Métrica colectiva no reconocida.")



def _valid_fixture_id(fixture_id):
    """Acepta IDs positivos numéricos o identificadores textuales reales."""
    if isinstance(fixture_id, bool):
        return False
    if isinstance(fixture_id, int):
        return fixture_id > 0
    if isinstance(fixture_id, str):
        value = fixture_id.strip()
        return bool(value) and not value.isdigit()
    return False
    if isinstance(fixture_id, int):
        return fixture_id > 0
    if isinstance(fixture_id, str):
        return bool(fixture_id.strip())
    return False


def _poisson_tail(expected, threshold):
    if expected == 0:
        return 0.0
    cumulative = sum(
        math.exp(-expected) * expected**k / math.factorial(k)
        for k in range(threshold)
    )
    return min(1.0, max(0.0, 1.0 - cumulative))


def _build_result(values, thresholds=THRESHOLDS):
    count = len(values)
    evidence = {
        "matches_available": count,
        "minimum_matches": MINIMUM_MATCHES,
        "sufficient_data": count >= MINIMUM_MATCHES,
    }

    if count < MINIMUM_MATCHES:
        return {
            "status": "insufficient_data",
            "expected_count": None,
            "probabilities": None,
            "evidence": evidence,
        }

    expected = sum(values) / count
    return {
        "status": "ok",
        "expected_count": round(expected, 4),
        "probabilities": {
            f"{threshold}_plus": round(
                _poisson_tail(expected, threshold), 6
            )
            for threshold in thresholds
        },
        "evidence": evidence,
    }


def calculate_team_metric_probabilities(history, metric):
    """Calcula un mercado por equipo sin duplicar ni mezclar partidos."""
    _validate_metric(metric)
    if not isinstance(history, dict):
        raise ValueError("Historial no válido.")

    matches = history.get("matches", [])
    if not isinstance(matches, list):
        raise ValueError("La lista de partidos no es válida.")

    unique_matches = {}
    conflicting_fixtures = set()

    for match in matches:
        if not isinstance(match, dict):
            continue

        fixture_id = match.get("fixture_id")
        value = match.get(metric)

        if (
            isinstance(fixture_id, bool)
            or not _valid_fixture_id(fixture_id)
            or isinstance(value, bool)
            or not isinstance(value, int)
            or value < 0
            or fixture_id in conflicting_fixtures
        ):
            continue

        if fixture_id in unique_matches and unique_matches[fixture_id] != value:
            unique_matches.pop(fixture_id)
            conflicting_fixtures.add(fixture_id)
        else:
            unique_matches[fixture_id] = value

    thresholds = TEAM_CORNER_THRESHOLDS if metric == "corners" else THRESHOLDS
    return _build_result(list(unique_matches.values()), thresholds)


def calculate_match_total_probabilities(histories, metric):
    """Calcula totales por partido; excluye duplicados contradictorios."""
    _validate_metric(metric)
    if not isinstance(histories, list):
        raise ValueError("Los historiales deben ser una lista.")

    unique_matches = {}
    conflicting_fixtures = set()

    for history in histories:
        if not isinstance(history, dict):
            continue
        matches = history.get("matches", [])
        if not isinstance(matches, list):
            continue

        for match in matches:
            if not isinstance(match, dict):
                continue

            fixture_id = match.get("fixture_id")
            totals = match.get("match_totals")
            value = totals.get(metric) if isinstance(totals, dict) else None

            if (
                isinstance(fixture_id, bool)
                or not _valid_fixture_id(fixture_id)
                or isinstance(value, bool)
                or not isinstance(value, int)
                or value < 0
                or fixture_id in conflicting_fixtures
            ):
                continue

            if fixture_id in unique_matches and unique_matches[fixture_id] != value:
                unique_matches.pop(fixture_id)
                conflicting_fixtures.add(fixture_id)
            else:
                unique_matches[fixture_id] = value

    thresholds = MATCH_CORNER_THRESHOLDS if metric == "corners" else THRESHOLDS
    return _build_result(list(unique_matches.values()), thresholds)
