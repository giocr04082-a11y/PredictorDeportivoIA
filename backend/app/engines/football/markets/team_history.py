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

    fixtures = data_service.get_completed_fixture_ids(
        league_id=league_id,
        season=season,
        team_id=team_id,
        last=last,
    )

    if not isinstance(fixtures, list):
        fixtures = []

    matches = []
    seen_fixture_ids = set()
    duplicate_fixtures_skipped = 0
    invalid_fixtures_skipped = 0
    statistics_failures = 0

    for fixture in fixtures:
        if not isinstance(fixture, dict):
            invalid_fixtures_skipped += 1
            continue

        fixture_id = fixture.get("fixture_id")
        if (
            isinstance(fixture_id, bool)
            or not isinstance(fixture_id, int)
            or fixture_id <= 0
        ):
            invalid_fixtures_skipped += 1
            continue

        if fixture_id in seen_fixture_ids:
            duplicate_fixtures_skipped += 1
            continue

        seen_fixture_ids.add(fixture_id)

        try:
            payload = data_service.get_fixture_statistics(fixture_id)
            rows = _extract_rows(payload)
        except Exception:
            statistics_failures += 1
            continue

        own_rows = [row for row in rows if row.team_id == team_id]
        if len(own_rows) != 1:
            continue

        own = own_rows[0]
        opponents = [row for row in rows if row.team_id != team_id]
        opponent = opponents[0] if len(opponents) == 1 else None

        match = {
            "fixture_id": fixture_id,
            "date": fixture.get("date"),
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
        "collection": {
            "fixtures_received": len(fixtures),
            "fixtures_processed": len(matches),
            "duplicate_fixtures_skipped": duplicate_fixtures_skipped,
            "invalid_fixtures_skipped": invalid_fixtures_skipped,
            "statistics_failures": statistics_failures,
        },
    }
