from statistics import median


MIN_ROLE_MATCHES = 3
MIN_UNKNOWN_ROLE_MATCHES = 5
MAX_EXPECTED_MINUTES = 130


def estimate_expected_minutes(
    history,
    lineup_role=None,
    supplied_expected_minutes=None,
):
    """Estima minutos mediante la mediana de apariciones históricas válidas."""

    if supplied_expected_minutes is not None:
        if (
            isinstance(supplied_expected_minutes, bool)
            or not isinstance(supplied_expected_minutes, (int, float))
            or not 0 < supplied_expected_minutes <= MAX_EXPECTED_MINUTES
        ):
            raise ValueError("Los minutos proporcionados no son válidos.")

        return {
            "minutes": supplied_expected_minutes,
            "source": "provided",
            "matches_used": 0,
        }

    matches = history.get("matches") if isinstance(history, dict) else None
    if not isinstance(matches, list):
        matches = []

    if lineup_role == "starter":
        selected = [
            match for match in matches
            if isinstance(match, dict)
            and match.get("is_substitute") is False
        ]
        minimum = MIN_ROLE_MATCHES
        source = "historical_starter"
    elif lineup_role == "substitute":
        selected = [
            match for match in matches
            if isinstance(match, dict)
            and match.get("is_substitute") is True
        ]
        minimum = MIN_ROLE_MATCHES
        source = "historical_substitute"
    else:
        selected = [
            match for match in matches
            if isinstance(match, dict)
        ]
        minimum = MIN_UNKNOWN_ROLE_MATCHES
        source = "historical_all_roles"

    valid_minutes = []
    for match in selected:
        value = match.get("minutes_played")
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value <= 0
            or value > MAX_EXPECTED_MINUTES
        ):
            continue
        valid_minutes.append(value)

    if len(valid_minutes) < minimum:
        return {
            "minutes": None,
            "source": "insufficient_history",
            "matches_used": len(valid_minutes),
        }

    estimate = median(valid_minutes)

    if not 0 < estimate <= MAX_EXPECTED_MINUTES:
        return {
            "minutes": None,
            "source": "invalid_historical_minutes",
            "matches_used": len(valid_minutes),
        }

    return {
        "minutes": estimate,
        "source": source,
        "matches_used": len(valid_minutes),
    }
