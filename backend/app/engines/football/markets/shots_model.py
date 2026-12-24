import math

from app.engines.football.poisson import poisson_probability

MINIMUM_MATCHES = 10
THRESHOLDS = (1, 2, 3)
VALID_METRICS = {"total_shots", "shots_on_target"}


def _is_finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except (OverflowError, TypeError):
        return False


def _validate_expected_minutes(value):
    if value is None:
        return None
    if not _is_finite_number(value) or value <= 0 or value > 130:
        raise ValueError("Los minutos esperados deben estar entre 0 y 130.")
    return float(value)


def _collect_observations(matches, metric):
    observations = []
    identified = {}
    conflicts = set()

    for match in matches:
        if not isinstance(match, dict):
            continue

        minutes = match.get("minutes_played")
        count = match.get(metric)

        if (
            not _is_finite_number(minutes)
            or minutes <= 0
            or minutes > 130
            or isinstance(count, bool)
            or not isinstance(count, int)
            or count < 0
        ):
            continue

        fixture_id = match.get("fixture_id")
        if fixture_id is None:
            observations.append((count, float(minutes)))
            continue

        if isinstance(fixture_id, bool):
            continue

        if isinstance(fixture_id, int):
            if fixture_id <= 0:
                continue
        elif isinstance(fixture_id, str):
            fixture_id = fixture_id.strip()
            if not fixture_id:
                continue
        else:
            continue

        if fixture_id in conflicts:
            continue

        if fixture_id in identified:
            previous = identified[fixture_id]
            if previous != (count, float(minutes)):
                identified.pop(fixture_id, None)
                conflicts.add(fixture_id)
            continue

        identified[fixture_id] = (count, float(minutes))

    observations.extend(identified.values())
    return observations


def calculate_metric_probabilities(history, metric, expected_minutes):
    if metric not in VALID_METRICS:
        raise ValueError("Métrica individual no válida.")

    if not isinstance(history, dict):
        raise ValueError("El historial debe ser un diccionario.")

    matches = history.get("matches")
    if not isinstance(matches, list):
        raise ValueError("El historial debe contener una lista de partidos.")

    expected_minutes = _validate_expected_minutes(expected_minutes)
    observations = _collect_observations(matches, metric)
    evidence_count = len(observations)

    result = {
        "status": "insufficient_data",
        "metric": metric,
        "matches_available": evidence_count,
        "minimum_matches": MINIMUM_MATCHES,
        "expected_minutes": expected_minutes,
        "expected_count": None,
        "probabilities": None,
    }

    if evidence_count < MINIMUM_MATCHES:
        return result

    if expected_minutes is None:
        result["status"] = "missing_expected_minutes"
        return result

    total_count = sum(item[0] for item in observations)
    total_minutes = sum(item[1] for item in observations)

    if not math.isfinite(total_minutes) or total_minutes <= 0:
        return result

    expected_count = (total_count / total_minutes) * expected_minutes
    if not math.isfinite(expected_count):
        return result

    probabilities = {}
    for threshold in THRESHOLDS:
        probability = 1.0 - sum(
            poisson_probability(expected_count, goals)
            for goals in range(threshold)
        )
        probabilities[f"{threshold}+"] = min(1.0, max(0.0, probability))

    result.update({
        "status": "ok",
        "expected_count": expected_count,
        "probabilities": probabilities,
    })
    return result


def calculate_shots_probabilities(history, expected_minutes=None):
    return calculate_metric_probabilities(
        history, "total_shots", expected_minutes
    )
