from datetime import datetime, timezone

from app.engines.football.markets.player_markets import (
    extract_player_market_stats,
)

MINIMUM_MATCHES = 10
MAX_HISTORY_FIXTURES = 30


def _validate_parameters(league_id, season, team_id, last):
    for name, value in (
        ("league_id", league_id),
        ("season", season),
        ("team_id", team_id),
        ("last", last),
    ):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name} debe ser un número entero.")

    if league_id <= 0 or team_id <= 0 or last <= 0:
        raise ValueError("Los identificadores y last deben ser positivos.")
    if last > MAX_HISTORY_FIXTURES:
        raise ValueError(
            f"last no puede superar {MAX_HISTORY_FIXTURES} partidos."
        )

    if season < 2000:
        raise ValueError("La temporada no es válida.")


def _build_history(
    player_id,
    team_id,
    matches,
    collection_complete=True,
    failed_fixture_count=0,
):
    total_shots_matches = sum(
        match["total_shots"] is not None for match in matches
    )
    shots_on_target_matches = sum(
        match["shots_on_target"] is not None for match in matches
    )

    return {
        "player_id": player_id,
        "team_id": team_id,
        "matches": matches,
        "evidence": {
            "appearances": len(matches),
            "total_shots_matches": total_shots_matches,
            "shots_on_target_matches": shots_on_target_matches,
            "minimum_matches": MINIMUM_MATCHES,
            "collection_complete": collection_complete,
            "failed_fixture_count": failed_fixture_count,
            "total_shots_sufficient": (
                total_shots_matches >= MINIMUM_MATCHES
            ),
            "shots_on_target_sufficient": (
                shots_on_target_matches >= MINIMUM_MATCHES
            ),
        },
    }


def collect_players_match_history(
    data_service,
    league_id: int,
    season: int,
    team_id: int,
    player_ids: list[int],
    last: int = MAX_HISTORY_FIXTURES,
):
    """Recopila el historial de varios jugadores compartiendo consultas."""

    _validate_parameters(league_id, season, team_id, last)

    if not isinstance(player_ids, (list, tuple, set)):
        raise ValueError("player_ids debe ser una lista de identificadores.")

    unique_player_ids = []
    seen_players = set()

    for player_id in player_ids:
        if (
            isinstance(player_id, bool)
            or not isinstance(player_id, int)
            or player_id <= 0
        ):
            raise ValueError("Cada player_id debe ser un entero positivo.")

        if player_id not in seen_players:
            seen_players.add(player_id)
            unique_player_ids.append(player_id)

    matches_by_player = {
        player_id: [] for player_id in unique_player_ids
    }

    if not unique_player_ids:
        return {}

    fixtures = data_service.get_completed_fixture_ids(
        league_id=league_id,
        season=season,
        team_id=team_id,
        last=last,
    )

    if not isinstance(fixtures, list):
        raise ValueError("La lista de partidos recibida no es válida.")

    seen_fixtures = set()
    collection_complete = True
    failed_fixture_count = 0

    # API-Football no garantiza aquí el orden cronológico.
    # Ordenamos por fecha descendente para identificar primero
    # las apariciones más recientes y verificables.
    def fixture_date_key(fixture):
        if not isinstance(fixture, dict):
            return (0, 0.0)

        value = fixture.get("date")
        if not isinstance(value, str):
            return (0, 0.0)

        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return (1, parsed.timestamp())
        except (ValueError, OverflowError, OSError):
            return (0, 0.0)

    # Descarta entradas malformadas antes de ordenar.
    fixtures = [
        fixture for fixture in fixtures
        if isinstance(fixture, dict)
    ]
    fixtures = sorted(fixtures, key=fixture_date_key, reverse=True)

    for fixture in fixtures:
        if not isinstance(fixture, dict):
            continue

        fixture_id = fixture.get("fixture_id")

        if (
            isinstance(fixture_id, bool)
            or not isinstance(fixture_id, int)
            or fixture_id <= 0
            or fixture_id in seen_fixtures
        ):
            continue

        seen_fixtures.add(fixture_id)

        try:
            payload = data_service.get_fixture_players(fixture_id)

            # Una respuesta sin jugadores es válida si response es una lista.
            # Una estructura inválida no permite confirmar el historial.
            if (
                not isinstance(payload, dict)
                or not isinstance(payload.get("response"), list)
            ):
                raise ValueError("Respuesta de jugadores malformada")

            player_stats = extract_player_market_stats(payload)
        except Exception:
            # Un fallo del proveedor invalida la integridad del historial.
            collection_complete = False
            failed_fixture_count += 1
            break

        candidates_by_player = {
            player_id: [] for player_id in unique_player_ids
        }

        for stats in player_stats:
            if stats.team_id != team_id:
                continue

            if stats.player_id in candidates_by_player:
                candidates_by_player[stats.player_id].append(stats)

        for player_id, candidates in candidates_by_player.items():
            # Si hay registros duplicados del jugador, no se adivina cuál usar.
            if len(candidates) != 1:
                continue

            stats = candidates[0]

            if (
                stats.minutes_played is None
                or stats.minutes_played <= 0
            ):
                continue

            matches_by_player[player_id].append({
                "fixture_id": fixture_id,
                "date": fixture.get("date"),
                "minutes_played": stats.minutes_played,
                "is_substitute": stats.is_substitute,
                "total_shots": stats.total_shots,
                "shots_on_target": stats.shots_on_target,
            })

        if all(
            len(matches_by_player[player_id]) >= MINIMUM_MATCHES
            for player_id in unique_player_ids
        ):
            break

    histories = {}

    for player_id in unique_player_ids:
        player_matches = matches_by_player[player_id]

        # Un fallo posterior no invalida las 10 apariciones recientes
        # que este jugador ya reunió antes de llegar a ese fallo.
        player_has_minimum_sample = (
            len(player_matches) >= MINIMUM_MATCHES
        )

        player_collection_complete = (
            collection_complete or player_has_minimum_sample
        )

        player_failed_fixture_count = (
            0 if player_has_minimum_sample else failed_fixture_count
        )

        histories[player_id] = _build_history(
            player_id,
            team_id,
            player_matches,
            collection_complete=player_collection_complete,
            failed_fixture_count=player_failed_fixture_count,
        )

    return histories


def collect_player_match_history(
    data_service,
    league_id: int,
    season: int,
    team_id: int,
    player_id: int,
    last: int = MAX_HISTORY_FIXTURES,
):
    """Mantiene la interfaz individual usando el recolector agrupado."""

    histories = collect_players_match_history(
        data_service=data_service,
        league_id=league_id,
        season=season,
        team_id=team_id,
        player_ids=[player_id],
        last=last,
    )

    return histories[player_id]
