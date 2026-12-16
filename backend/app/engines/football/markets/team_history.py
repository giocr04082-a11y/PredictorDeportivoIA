import time
"""Historial verificable de mercados colectivos por equipo."""

from app.engines.football.markets.team_markets import extract_team_market_stats


MINIMUM_MATCHES = 10

METRICS = (
    "total_shots",
    "shots_on_target",
    "corners",
    "yellow_cards",
    "red_cards",
    "total_cards",
)


def _validate_integer(value, name, minimum=1):
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{name} no es válido.")


def _extract_rows(payload):
    result = extract_team_market_stats(payload)
    if result is None:
        return []
    return result if isinstance(result, list) else [result]


def collect_team_match_history(
    data_service, league_id, season, team_id, last=10
):
    """Obtiene estadísticas del equipo y totales reales de sus partidos."""
    _validate_integer(league_id, "El ID de la liga")
    _validate_integer(season, "La temporada", 2000)
    _validate_integer(team_id, "El ID del equipo")
    _validate_integer(last, "La cantidad de partidos")

    collection_complete = True
    try:
        fixtures = data_service.get_completed_fixture_ids(
            league_id=league_id,
            season=season,
            team_id=team_id,
            last=last,
        )
    except Exception:
        fixtures = []
        collection_complete = False

    if not isinstance(fixtures, list):
        fixtures = []
        collection_complete = False

    if not fixtures:
        collection_complete = False

    matches = []
    seen_fixture_ids = set()
    duplicate_fixtures_skipped = 0
    invalid_fixtures_skipped = 0
    statistics_failures = 0

    for fixture in fixtures:
        if not isinstance(fixture, dict):
            invalid_fixtures_skipped += 1
            collection_complete = False
            continue

        fixture_id = fixture.get("fixture_id")
        if (
            isinstance(fixture_id, bool)
            or not isinstance(fixture_id, int)
            or fixture_id <= 0
        ):
            invalid_fixtures_skipped += 1
            collection_complete = False
            continue

        if fixture_id in seen_fixture_ids:
            duplicate_fixtures_skipped += 1
            continue

        home_id = fixture.get("home_team_id")
        away_id = fixture.get("away_team_id")

        valid_home_id = (
            isinstance(home_id, int)
            and not isinstance(home_id, bool)
            and home_id > 0
        )
        valid_away_id = (
            isinstance(away_id, int)
            and not isinstance(away_id, bool)
            and away_id > 0
        )

        if (
            not valid_home_id
            or not valid_away_id
            or home_id == away_id
            or team_id not in (home_id, away_id)
        ):
            invalid_fixtures_skipped += 1
            collection_complete = False
            continue

        seen_fixture_ids.add(fixture_id)
        opponent_id = away_id if team_id == home_id else home_id

        rows = []
        own_rows = []
        had_exception = False

        # Reintentar únicamente errores o respuestas sin datos utilizables.
        for attempt in range(3):
            try:
                payload = data_service.get_fixture_statistics(fixture_id)
                rows = _extract_rows(payload)
                own_rows = [
                    row for row in rows
                    if row.team_id == team_id
                ]
            except Exception:
                had_exception = True
                rows = []
                own_rows = []

            if len(own_rows) == 1:
                break

            # Las filas duplicadas son ambiguas: no se deben aceptar.
            if len(own_rows) > 1:
                break

            if attempt < 2:
                time.sleep(0.05 * (attempt + 1))

        if len(own_rows) != 1:
            if had_exception:
                statistics_failures += 1
            collection_complete = False
            continue

        own = own_rows[0]

        opponent_rows = [
            row for row in rows
            if row.team_id == opponent_id
        ]

        # Para calcular totales deben existir exactamente dos filas:
        # una del equipo consultado y otra de su rival real.
        opponent = (
            opponent_rows[0]
            if len(rows) == 2 and len(opponent_rows) == 1
            else None
        )

        if opponent is None:
            collection_complete = False

        match = {
            "fixture_id": fixture_id,
            "date": fixture.get("date"),
            "referee": fixture.get("referee"),
        }

        for metric in METRICS:
            if metric == "total_cards":
                yellow = own.yellow_cards
                red = own.red_cards
                match[metric] = (
                    yellow + red
                    if yellow is not None and red is not None
                    else None
                )
            else:
                match[metric] = getattr(own, metric)

        totals = {}
        for metric in METRICS:
            if metric == "total_cards":
                card_values = []
                for row in (own, opponent):
                    if (
                        row is None
                        or row.yellow_cards is None
                        or row.red_cards is None
                    ):
                        card_values = []
                        break
                    card_values.append(row.yellow_cards + row.red_cards)

                totals[metric] = (
                    sum(card_values) if len(card_values) == 2 else None
                )
            else:
                own_value = getattr(own, metric)
                opponent_value = (
                    getattr(opponent, metric)
                    if opponent is not None
                    else None
                )
                totals[metric] = (
                    own_value + opponent_value
                    if own_value is not None and opponent_value is not None
                    else None
                )

        match["match_totals"] = totals
        matches.append(match)

    evidence = {}
    for metric in METRICS:
        count = sum(
            1 for match in matches
            if match.get(metric) is not None
        )
        evidence[metric] = {
            "matches_available": count,
            "minimum_matches": MINIMUM_MATCHES,
            "sufficient_data": count >= MINIMUM_MATCHES,
        }

    return {
        "team_id": team_id,
        "matches": matches,
        "evidence": evidence,
        "collection_complete": collection_complete,
        "collection": {
            "fixtures_received": len(fixtures),
            "fixtures_processed": len(matches),
            "duplicate_fixtures_skipped": duplicate_fixtures_skipped,
            "invalid_fixtures_skipped": invalid_fixtures_skipped,
            "statistics_failures": statistics_failures,
        },
    }
