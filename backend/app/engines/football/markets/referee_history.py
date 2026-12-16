"""Historial verificable de tarjetas por árbitro."""
from datetime import date

from app.engines.football.markets.team_markets import extract_team_market_stats

MINIMUM_MATCHES = 10
RECENT_WINDOW = 5


def _valid_id(value):
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and value > 0
    )


def collect_referee_card_history(
    data_service,
    league_id,
    season,
    referee,
    before_date,
    last=20,
):
    """Calcula tarjetas por partido en encuentros anteriores del árbitro."""
    if not _valid_id(league_id):
        raise ValueError("El ID de la liga no es válido.")
    if not _valid_id(season) or season < 2000:
        raise ValueError("La temporada no es válida.")
    if not isinstance(referee, str) or not referee.strip():
        raise ValueError("El árbitro no es válido.")
    if not isinstance(before_date, str):
        raise ValueError("La fecha límite no es válida.")
    try:
        cutoff = date.fromisoformat(before_date[:10])
    except ValueError:
        raise ValueError("La fecha límite no es válida.") from None
    if not _valid_id(last) or last > 99:
        raise ValueError("La cantidad de partidos debe estar entre 1 y 99.")

    try:
        fixtures = data_service.get_referee_fixture_ids(
            league_id=league_id,
            season=season,
            referee=referee,
            before_date=cutoff.isoformat(),
            max_matches=last,
        )
    except Exception:
        fixtures = None

    if fixtures is None or not isinstance(fixtures, list):
        return {
            "status": "unavailable",
            "reason": "fixture_history_incomplete_or_unverifiable",
            "referee": referee.strip(),
            "average_total_cards": None,
            "recent_average": None,
            "previous_average": None,
            "recent_trend": "insufficient_data",
            "evidence": {
                "matches_available": 0,
                "minimum_matches": MINIMUM_MATCHES,
                "sufficient_data": False,
                "integrity_verified": False,
                "requested_matches": last,
                "skipped": {
                    "invalid_fixture": 0,
                    "duplicate_fixture": 0,
                    "statistics_unavailable": 0,
                    "incomplete_cards": 0,
                },
            },
            "matches": [],
            "probabilities_adjusted": False,
        }

    observations = []
    seen_ids = set()
    skipped = {
        "invalid_fixture": 0,
        "duplicate_fixture": 0,
        "statistics_unavailable": 0,
        "incomplete_cards": 0,
    }
    target_referee = " ".join(referee.split()).casefold()
    collection_complete = True

    for fixture in fixtures:
        if not isinstance(fixture, dict):
            skipped["invalid_fixture"] += 1
            continue

        fixture_id = fixture.get("fixture_id")
        if not _valid_id(fixture_id):
            skipped["invalid_fixture"] += 1
            collection_complete = False
            continue

        fixture_referee = fixture.get("referee")
        fixture_date = fixture.get("date")
        if not isinstance(fixture_referee, str) or (
            " ".join(fixture_referee.split()).casefold()
            != target_referee
        ):
            skipped["invalid_fixture"] += 1
            collection_complete = False
            continue

        try:
            match_date = date.fromisoformat(str(fixture_date)[:10])
        except (TypeError, ValueError):
            skipped["invalid_fixture"] += 1
            collection_complete = False
            continue

        if match_date >= cutoff:
            skipped["invalid_fixture"] += 1
            collection_complete = False
            continue

        if fixture_id in seen_ids:
            skipped["duplicate_fixture"] += 1
            continue
        seen_ids.add(fixture_id)

        try:
            payload = data_service.get_fixture_statistics(fixture_id)
        except Exception:
            skipped["statistics_unavailable"] += 1
            collection_complete = False
            continue

        try:
            rows = extract_team_market_stats(payload)
        except Exception:
            rows = None

        if not isinstance(rows, list) or len(rows) != 2:
            skipped["incomplete_cards"] += 1
            collection_complete = False
            continue

        team_ids = [row.team_id for row in rows]
        if len(set(team_ids)) != 2:
            skipped["incomplete_cards"] += 1
            collection_complete = False
            continue

        card_values = []
        for row in rows:
            if row.yellow_cards is None or row.red_cards is None:
                card_values = []
                break
            card_values.append(row.yellow_cards + row.red_cards)

        if len(card_values) != 2:
            skipped["incomplete_cards"] += 1
            collection_complete = False
            continue

        observations.append({
            "fixture_id": fixture_id,
            "date": fixture.get("date"),
            "referee": fixture.get("referee"),
            "total_cards": sum(card_values),
        })

    values = [item["total_cards"] for item in observations]
    count = len(values)
    evidence = {
        "matches_available": count,
        "minimum_matches": MINIMUM_MATCHES,
        "sufficient_data": count >= MINIMUM_MATCHES,
        "integrity_verified": collection_complete,
        "collection_complete": collection_complete,
        "requested_matches": last,
        "skipped": skipped,
    }

    result = {
        "status": (
            "ok"
            if count >= MINIMUM_MATCHES and collection_complete
            else (
                "unavailable"
                if not collection_complete and count >= MINIMUM_MATCHES
                else "insufficient_data"
            )
        ),
        "referee": referee.strip(),
        "average_total_cards": None,
        "recent_average": None,
        "previous_average": None,
        "recent_trend": "insufficient_data",
        "evidence": evidence,
        "matches": observations,
        "probabilities_adjusted": False,
    }

    if count < MINIMUM_MATCHES or not collection_complete:
        return result

    result["average_total_cards"] = round(sum(values) / count, 4)

    recent = values[:RECENT_WINDOW]
    previous = values[RECENT_WINDOW:RECENT_WINDOW * 2]

    if len(recent) == RECENT_WINDOW and len(previous) == RECENT_WINDOW:
        recent_average = sum(recent) / len(recent)
        previous_average = sum(previous) / len(previous)
        result["recent_average"] = round(recent_average, 4)
        result["previous_average"] = round(previous_average, 4)

        if recent_average > previous_average:
            result["recent_trend"] = "higher"
        elif recent_average < previous_average:
            result["recent_trend"] = "lower"
        else:
            result["recent_trend"] = "stable"

    return result
