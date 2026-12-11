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


def _build_history(player_id, team_id, matches):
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

        payload = data_service.get_fixture_players(fixture_id)
        player_stats = extract_player_market_stats(payload)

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

    return {
        player_id: _build_history(
            player_id,
            team_id,
            matches_by_player[player_id],
        )
        for player_id in unique_player_ids
    }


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
