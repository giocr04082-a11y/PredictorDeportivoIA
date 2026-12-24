from app.core.auth import require_auth
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Query, Depends
from pydantic import BaseModel, Field, StrictInt, model_validator

from app.schemas.football import (
    FootballAnalysisContext,
    HomeAwayStatsContext,
    PlayerAvailabilityContext,
    PlayerContext,
    RecentMatchContext,
    TeamContext,
    TacticalContext,
)
from app.services.football_analysis import analyze_football_context
from app.engines.football.tactical.formations import analyze_formation
from app.engines.football.context_adjustments import (
    adjust_expected_goals_with_context,
)
from app.services.football_data import FootballDataService
from app.services.espn_data import ESPNDataService, ESPNDataError
from app.services.apisports_client import APISportsError
from app.engines.football.markets.player_history import (
    collect_player_match_history,
    collect_players_match_history,
)
from app.engines.football.markets.team_history import collect_team_match_history
from app.engines.football.markets.referee_history import collect_referee_card_history
from app.engines.football.markets.team_market_model import (
    calculate_team_metric_probabilities,
    calculate_match_total_probabilities,
)
from app.engines.football.markets.shots_market_engine import (
    calculate_player_shots_markets,
)
from app.engines.football.markets.player_minutes import (
    estimate_expected_minutes,
)
from app.engines.football.expected_goals import (
    calculate_expected_goals,
)
from app.engines.football.poisson import (
    calculate_match_probabilities,
    calculate_over_under,
    calculate_both_teams_score,
    get_most_likely_scores,
)


router = APIRouter(
    prefix="/football",
    tags=["Football"],
    dependencies=[Depends(require_auth)],
)


class ESPNFootballPredictionRequest(BaseModel):
    league_slug: str = Field(default="all", min_length=2, max_length=40)
    event_id: StrictInt = Field(gt=0)
    home_team_id: StrictInt = Field(gt=0)
    away_team_id: StrictInt = Field(gt=0)

    @model_validator(mode="after")
    def validate_teams(self):
        if self.home_team_id == self.away_team_id:
            raise ValueError("Los equipos local y visitante deben ser diferentes.")
        return self


class FootballPredictionRequest(BaseModel):
    home_attack_avg: float = Field(ge=0, le=10)
    home_defense_avg: float = Field(ge=0, le=10)
    away_attack_avg: float = Field(ge=0, le=10)
    away_defense_avg: float = Field(ge=0, le=10)
    league_home_avg: float = Field(gt=0, le=10)
    league_away_avg: float = Field(gt=0, le=10)

    # Datos opcionales para recuperar forma reciente automáticamente.
    league_id: StrictInt | None = Field(default=None, gt=0)
    season: StrictInt | None = Field(default=None, ge=2000)
    home_team_id: StrictInt | None = Field(default=None, gt=0)
    away_team_id: StrictInt | None = Field(default=None, gt=0)
    fixture_id: StrictInt | None = Field(default=None, gt=0)

    analysis: FootballAnalysisContext | None = None

    @model_validator(mode="after")
    def validate_api_identifiers(self):
        identifiers = (
            self.league_id,
            self.season,
            self.home_team_id,
            self.away_team_id,
        )

        if self.fixture_id is not None:
            if self.home_team_id is None or self.away_team_id is None:
                raise ValueError(
                    "Para consultar lesiones por fixture_id se requieren "
                    "home_team_id y away_team_id."
                )

            if self.home_team_id == self.away_team_id:
                raise ValueError(
                    "Los equipos local y visitante deben ser diferentes."
                )

            if self.league_id is not None or self.season is not None:
                if self.league_id is None or self.season is None:
                    raise ValueError(
                        "league_id y season deben proporcionarse juntos."
                    )
        elif any(value is not None for value in identifiers):
            if not all(value is not None for value in identifiers):
                raise ValueError(
                    "Para consultar la forma reciente se requieren "
                    "league_id, season, home_team_id y away_team_id."
                )

            if self.home_team_id == self.away_team_id:
                raise ValueError(
                    "Los equipos local y visitante deben ser diferentes."
                )

        return self


def _add_recent_form(context, team_side, matches):
    """
    Incorpora partidos recientes sin sobrescribir
    información manual previamente proporcionada.
    """
    team = getattr(context, team_side)

    if team is None:
        team = TeamContext()

    if team.recent_matches is not None:
        return context

    recent_matches = [
        RecentMatchContext(**match)
        for match in matches
    ]

    updated_team = team.model_copy(
        update={"recent_matches": recent_matches}
    )

    return context.model_copy(
        update={team_side: updated_team}
    )




def _extract_venue_stats(payload, venue):
    """Extrae estadísticas locales o visitantes de API-Football."""
    if venue not in {"home", "away"} or not isinstance(payload, dict):
        return None

    response = payload.get("response")
    if isinstance(response, list):
        response = response[0] if response else None

    if not isinstance(response, dict):
        return None

    fixtures = response.get("fixtures") or {}
    goals = response.get("goals") or {}

    played = fixtures.get("played") or {}
    wins = fixtures.get("wins") or {}
    draws = fixtures.get("draws") or {}
    losses = fixtures.get("loses") or {}

    goals_for = goals.get("for") or {}
    goals_against = goals.get("against") or {}

    scored = (goals_for.get("total") or {}).get(venue)
    conceded = (goals_against.get("total") or {}).get(venue)
    clean_sheets = (response.get("clean_sheet") or {}).get(venue)

    values = {
        "matches_played": played.get(venue),
        "wins": wins.get(venue),
        "draws": draws.get(venue),
        "losses": losses.get(venue),
        "goals_scored": scored,
        "goals_conceded": conceded,
        "clean_sheets": clean_sheets,
    }

    for value in values.values():
        if (
            not isinstance(value, int)
            or isinstance(value, bool)
            or value < 0
        ):
            return None

    if values["matches_played"] <= 0:
        return None

    if (
        values["wins"] + values["draws"] + values["losses"]
        != values["matches_played"]
    ):
        return None

    if values["clean_sheets"] > values["matches_played"]:
        return None

    return {"venue": venue, **values}


def _add_home_away_stats(context, team_side, stats):
    if stats is None:
        return context

    team = getattr(context, team_side)
    if team is None:
        team = TeamContext()

    # Los datos manuales tienen prioridad.
    if team.home_away_stats is not None:
        return context

    updated_team = team.model_copy(
        update={"home_away_stats": HomeAwayStatsContext(**stats)}
    )

    return context.model_copy(
        update={team_side: updated_team}
    )




def _extract_player_injuries(payload, default_team_id=None):
    """Extrae ausencias según el tipo informado por API-Football."""
    if not isinstance(payload, dict):
        return []

    response = payload.get("response")
    if not isinstance(response, list):
        return []

    results = []
    suspension_terms = ("suspend", "banned", "ban")
    injury_terms = (
        "injur", "illness", "virus", "fracture",
        "muscle", "ligament", "strain", "sprain",
        "broken", "surgery", "concussion",
    )

    for item in response:
        if not isinstance(item, dict):
            continue

        player = item.get("player") or {}
        team = item.get("team") or {}

        if not isinstance(player, dict) or not isinstance(team, dict):
            continue

        name = player.get("name")
        player_id = player.get("id")
        player_type = player.get("type")
        reason = player.get("reason")

        if (
            isinstance(player_id, bool)
            or not isinstance(player_id, int)
            or player_id <= 0
        ):
            player_id = None

        if not isinstance(name, str) or not name.strip():
            continue
        if not isinstance(player_type, str):
            continue

        team_id = team.get("id", default_team_id)
        if (
            isinstance(team_id, bool)
            or not isinstance(team_id, int)
            or team_id <= 0
        ):
            continue

        normalized_type = " ".join(player_type.strip().casefold().split())
        normalized_reason = reason.strip().casefold() if isinstance(reason, str) else ""

        if normalized_type == "questionable":
            status = "doubtful"
            confirmed = False
        elif normalized_type == "missing fixture":
            if any(term in normalized_reason for term in suspension_terms):
                status = "suspended"
            elif any(term in normalized_reason for term in injury_terms):
                status = "injured"
            else:
                status = "unavailable"
            confirmed = True
        else:
            continue

        reported_at = item.get("reported_at")
        if not isinstance(reported_at, str) or not reported_at.strip():
            reported_at = None

        results.append({
            "team_id": team_id,
            "player_id": player_id,
            "player_name": name.strip(),
            "status": status,
            "reason": reason.strip() if isinstance(reason, str) and reason.strip() else None,
            "source": "API-Football injuries",
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "reported_at": reported_at,
            "confirmed": confirmed,
        })

    return results


def _add_player_injuries(context, team_side, injuries):
    field = (
        "home_players" if team_side == "home_team"
        else "away_players" if team_side == "away_team"
        else None
    )

    if field is None:
        raise ValueError("Equipo no válido para registrar bajas.")

    players = list(getattr(context, field))

    for injury in injuries:
        name = injury["player_name"]
        name_key = name.strip().casefold()

        injury_player_id = injury.get("player_id")
        if (
            isinstance(injury_player_id, bool)
            or not isinstance(injury_player_id, int)
            or injury_player_id <= 0
        ):
            injury_player_id = None

        existing_index = None

        if injury_player_id is not None:
            id_matches = [
                index
                for index, player in enumerate(players)
                if player.player_id == injury_player_id
            ]

            if len(id_matches) > 1:
                continue

            if len(id_matches) == 1:
                existing_index = id_matches[0]
            else:
                name_matches = []
        else:
            name_matches = [
                index
                for index, player in enumerate(players)
                if player.player_name.strip().casefold() == name_key
            ]

            if len(name_matches) > 1:
                continue

            if len(name_matches) == 1:
                existing_index = name_matches[0]

        availability = PlayerAvailabilityContext(
            status=injury["status"],
            source=injury["source"],
            updated_at=injury["updated_at"],
            confirmed=injury["confirmed"],
            reason=injury.get("reason"),
            reported_at=injury.get("reported_at"),
        )

        if existing_index is not None:
            existing = players[existing_index]

            if (
                existing.availability is not None
                and existing.availability.source != "fixture_lineup"
            ):
                continue

            updates = {"availability": availability}

            if (
                existing.player_id is None
                and injury_player_id is not None
            ):
                updates["player_id"] = injury_player_id

            players[existing_index] = existing.model_copy(update=updates)
        else:
            players.append(
                PlayerContext(
                    player_name=name,
                    player_id=injury_player_id,
                    availability=availability,
                )
            )

    return context.model_copy(update={field: players})


def _collect_open_matchday_player_fallback(
    data_service, request, player, team_id, last=30
):
    """Obtiene un historial individual independiente de Open-Matchday."""
    if (
        request.league_id != 262
        or request.season != 2026
        or data_service is None
        or not callable(getattr(data_service, "get_teams", None))
    ):
        return None

    try:
        from app.engines.football.markets.open_matchday_player_history import (
            collect_open_matchday_player_history,
            resolve_open_matchday_player_identity,
        )

        payload = data_service.get_teams(262, 2026)
        entries = payload.get("response", []) if isinstance(payload, dict) else payload
        if not isinstance(entries, list):
            return None

        team_name = None
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            team = entry.get("team", entry)
            if not isinstance(team, dict):
                continue
            if team.get("id") == team_id:
                candidate = team.get("name")
                if isinstance(candidate, str) and candidate.strip():
                    team_name = candidate.strip()
                    break

        if not team_name:
            return None

        identity = resolve_open_matchday_player_identity(
            player_name=player.player_name,
            team_name=team_name,
            season=2026,
            competition="MEX_1_liga-mx",
        )
        if not isinstance(identity, dict) or identity.get("status") != "available":
            return None

        collected = collect_open_matchday_player_history(
            player_id=identity.get("player_id"),
            team_id=identity.get("team_id"),
            season=2026,
            competition="MEX_1_liga-mx",
            last=last,
        )
        if not isinstance(collected, dict) or collected.get("status") != "available":
            return None

        matches = collected.get("history")
        if not isinstance(matches, list) or len(matches) < 10:
            return None

        return {
            "matches": matches,
            "source": "open-matchday",
            "evidence": {
                "source": "open-matchday",
                "collection_complete": True,
                "verified": True,
                "matches_collected": len(matches),
                "required_matches": 10,
                "native_player_id": identity.get("player_id"),
                "native_team_id": identity.get("team_id"),
            },
        }
    except Exception:
        # Un fallo de la fuente secundaria no debe romper API-Football.
        return None


def _build_player_shots_markets(data_service, context, request):
    """Calcula mercados individuales usando historial verificable."""
    result = {"home": [], "away": []}
    if context is None:
        return result

    history_cache = {}
    sides = (
        ("home", "home_players", request.home_team_id),
        ("away", "away_players", request.away_team_id),
    )

    can_collect = (
        data_service is not None
        and request.league_id is not None
        and request.season is not None
    )

    # Agrupar jugadores elegibles por equipo para compartir consultas.
    if can_collect:
        for side, field, team_id in sides:
            eligible_ids = []
            seen_ids = set()

            for player in getattr(context, field, []):
                player_id = player.player_id
                availability = player.availability
                availability_status = (
                    availability.status
                    if availability is not None
                    else None
                )

                if player_id is None:
                    continue

                if (
                    availability_status != "available"
                    or not getattr(availability, "confirmed", False)
                ):
                    continue

                if player_id not in seen_ids:
                    seen_ids.add(player_id)
                    eligible_ids.append(player_id)

            # Con un solo jugador se conserva la ruta individual.
            if len(eligible_ids) > 1:
                grouped_histories = collect_players_match_history(
                    data_service=data_service,
                    league_id=request.league_id,
                    season=request.season,
                    team_id=team_id,
                    player_ids=eligible_ids,
                    last=30,
                )

                for player_id, history in grouped_histories.items():
                    history_cache[(team_id, player_id)] = history

    for side, field, team_id in sides:
        for player in getattr(context, field, []):
            base = {
                "player_id": player.player_id,
                "player_name": player.player_name,
                "team_id": team_id,
            }

            if player.player_id is None:
                result[side].append({
                    **base,
                    "status": "missing_player_id",
                    "reason": "Se necesita el ID del jugador.",
                    "markets": None,
                })
                continue

            availability = player.availability
            availability_status = (
                availability.status if availability is not None else None
            )

            if availability_status in {
                "injured", "suspended", "unavailable"
            }:
                result[side].append({
                    **base,
                    "status": "player_unavailable",
                    "reason": "El jugador figura como baja o no disponible.",
                    "markets": None,
                })
                continue

            if availability_status is None:
                result[side].append({
                    **base,
                    "status": "availability_unknown",
                    "reason": "No hay información verificable de disponibilidad.",
                    "markets": None,
                })
                continue

            if (
                availability_status in {"probable", "doubtful"}
                or (
                    availability_status == "available"
                    and not getattr(availability, "confirmed", False)
                )
            ):
                result[side].append({
                    **base,
                    "status": "availability_uncertain",
                    "reason": "La disponibilidad no está confirmada.",
                    "markets": None,
                })
                continue

            if availability_status != "available":
                result[side].append({
                    **base,
                    "status": "availability_unknown",
                    "reason": "El estado de disponibilidad no es verificable.",
                    "markets": None,
                })
                continue

            if not can_collect:
                result[side].append({
                    **base,
                    "status": "history_unavailable",
                    "reason": "Se necesitan liga y temporada.",
                    "markets": None,
                })
                continue

            cache_key = (team_id, player.player_id)

            if cache_key not in history_cache:
                history_cache[cache_key] = collect_player_match_history(
                    data_service=data_service,
                    league_id=request.league_id,
                    season=request.season,
                    team_id=team_id,
                    player_id=player.player_id,
                    last=30,
                )

            history = history_cache[cache_key]

            evidence = history.get("evidence") or {}
            if evidence.get("collection_complete") is False:
                result[side].append({
                    **base,
                    "status": "history_incomplete",
                    "reason": (
                        "No se calcularon probabilidades porque falló "
                        "la consulta de uno o más partidos del historial."
                    ),
                    "evidence": evidence,
                    "markets": None,
                })
                continue

            minutes_estimate = estimate_expected_minutes(
                history=history,
                lineup_role=player.lineup_role,
                supplied_expected_minutes=player.expected_minutes,
            )
            markets = calculate_player_shots_markets(
                history,
                expected_minutes=minutes_estimate["minutes"],
            )

            # Open-Matchday es una fuente secundaria independiente:
            # nunca se mezclan sus partidos con los de API-Football.
            market_statuses = {
                item.get("status") for item in markets.values()
                if isinstance(item, dict)
            }
            if market_statuses and market_statuses == {"insufficient_data"}:
                open_history = _collect_open_matchday_player_fallback(
                    data_service=data_service,
                    request=request,
                    player=player,
                    team_id=team_id,
                    last=30,
                )
                if open_history is not None:
                    history = open_history
                    # Open-Matchday no identifica si cada aparición histórica
                    # fue como titular o suplente. Usamos todas las apariciones
                    # válidas sin atribuirles un rol que la fuente no confirma.
                    minutes_estimate = estimate_expected_minutes(
                        history=history,
                        lineup_role=None,
                        supplied_expected_minutes=player.expected_minutes,
                    )
                    markets = calculate_player_shots_markets(
                        history,
                        expected_minutes=minutes_estimate["minutes"],
                    )

            statuses = {item["status"] for item in markets.values()}

            if "ok" in statuses:
                status = "ok"
            elif len(statuses) == 1:
                status = next(iter(statuses))
            else:
                status = "partial_data"

            result[side].append({
                **base,
                "status": status,
                "evidence": history.get("evidence"),
                "expected_minutes": minutes_estimate["minutes"],
                "expected_minutes_source": minutes_estimate["source"],
                "expected_minutes_matches_used": minutes_estimate["matches_used"],
                "markets": markets,
            })

    return result


def _build_referee_card_analysis(data_service, request):
    """Recupera el historial verificable del árbitro del fixture solicitado."""
    unavailable = {
        "status": "unavailable",
        "reason": None,
        "referee": None,
        "average_total_cards": None,
        "recent_average": None,
        "previous_average": None,
        "recent_trend": "insufficient_data",
        "evidence": {
            "matches_available": 0,
            "minimum_matches": 10,
            "sufficient_data": False,
        },
        "matches": [],
        "probabilities_adjusted": False,
    }

    if request.fixture_id is None:
        unavailable["reason"] = "fixture_id_required"
        return unavailable

    get_details = getattr(data_service, "get_fixture_details", None)
    if not callable(get_details):
        unavailable["reason"] = "fixture_details_unavailable"
        return unavailable

    try:
        payload = get_details(request.fixture_id)
    except Exception:
        unavailable["reason"] = "fixture_details_request_failed"
        return unavailable

    if not isinstance(payload, dict):
        unavailable["reason"] = "invalid_fixture_response"
        return unavailable

    response = payload.get("response")
    if not isinstance(response, list) or len(response) != 1:
        unavailable["reason"] = "fixture_not_found_or_ambiguous"
        return unavailable

    item = response[0]
    if not isinstance(item, dict):
        unavailable["reason"] = "invalid_fixture_response"
        return unavailable

    fixture = item.get("fixture")
    league = item.get("league")
    if not isinstance(fixture, dict) or not isinstance(league, dict):
        unavailable["reason"] = "fixture_metadata_incomplete"
        return unavailable

    fixture_id = fixture.get("id")
    if (
        isinstance(fixture_id, bool)
        or not isinstance(fixture_id, int)
        or fixture_id != request.fixture_id
    ):
        unavailable["reason"] = "fixture_id_mismatch"
        return unavailable

    teams = item.get("teams")
    if not isinstance(teams, dict):
        unavailable["reason"] = "fixture_teams_unavailable"
        return unavailable

    home = teams.get("home")
    away = teams.get("away")
    if not isinstance(home, dict) or not isinstance(away, dict):
        unavailable["reason"] = "fixture_teams_unavailable"
        return unavailable

    fixture_home_id = home.get("id")
    fixture_away_id = away.get("id")

    if (
        isinstance(fixture_home_id, bool)
        or not isinstance(fixture_home_id, int)
        or fixture_home_id <= 0
        or isinstance(fixture_away_id, bool)
        or not isinstance(fixture_away_id, int)
        or fixture_away_id <= 0
    ):
        unavailable["reason"] = "fixture_team_ids_invalid"
        return unavailable

    if (
        fixture_home_id != request.home_team_id
        or fixture_away_id != request.away_team_id
    ):
        unavailable["reason"] = "fixture_teams_mismatch"
        return unavailable

    referee = fixture.get("referee")
    fixture_date = fixture.get("date")
    league_id = league.get("id")
    season = league.get("season")

    if not isinstance(referee, str) or not referee.strip():
        unavailable["reason"] = "referee_unavailable"
        return unavailable

    if not isinstance(fixture_date, str):
        unavailable["reason"] = "fixture_date_unavailable"
        return unavailable

    try:
        parsed_date = datetime.fromisoformat(
            fixture_date.replace("Z", "+00:00")
        )
        before_date = parsed_date.date().isoformat()
    except ValueError:
        unavailable["reason"] = "invalid_fixture_date"
        return unavailable

    if (
        isinstance(league_id, bool)
        or not isinstance(league_id, int)
        or league_id <= 0
        or isinstance(season, bool)
        or not isinstance(season, int)
        or season < 2000
    ):
        unavailable["reason"] = "fixture_league_metadata_unavailable"
        return unavailable

    if request.league_id is not None and request.league_id != league_id:
        unavailable["reason"] = "fixture_league_mismatch"
        return unavailable

    if request.season is not None and request.season != season:
        unavailable["reason"] = "fixture_season_mismatch"
        return unavailable

    get_history = getattr(data_service, "get_referee_fixture_ids", None)
    get_statistics = getattr(data_service, "get_fixture_statistics", None)
    if not callable(get_history) or not callable(get_statistics):
        unavailable["reason"] = "referee_history_service_unavailable"
        return unavailable

    result = collect_referee_card_history(
        data_service=data_service,
        league_id=league_id,
        season=season,
        referee=referee,
        before_date=before_date,
        last=20,
    )
    result["fixture_id"] = request.fixture_id
    result["fixture_date"] = fixture_date
    result["league_id"] = league_id
    result["season"] = season
    result["probabilities_adjusted"] = False
    return result



def _collect_open_matchday_team_histories(data_service, request, last=10):
    """
    Recupera estadísticas colectivas verificadas de open-matchday.
    Solo integra Liga MX 2026 y relaciona equipos mediante sus nombres
    oficiales de API-Football. No convierte IDs entre proveedores.
    """
    import re
    import sqlite3
    import unicodedata

    if (
        request.league_id != 262
        or request.season != 2026
        or not callable(getattr(data_service, "get_teams", None))
    ):
        return None

    try:
        from app.services.espn_history_store import DEFAULT_DB_PATH

        db_path = DEFAULT_DB_PATH
        if not db_path.exists():
            return None

        payload = data_service.get_teams(262, 2026)
        entries = payload.get("response", []) if isinstance(payload, dict) else payload

        if not isinstance(entries, list):
            return None

        requested_ids = {
            request.home_team_id,
            request.away_team_id,
        }
        names_by_id = {}

        for entry in entries:
            if not isinstance(entry, dict):
                continue

            team = entry.get("team", entry)
            if not isinstance(team, dict):
                continue

            team_id = team.get("id")
            name = team.get("name")

            if (
                isinstance(team_id, int)
                and not isinstance(team_id, bool)
                and team_id in requested_ids
                and isinstance(name, str)
                and name.strip()
            ):
                names_by_id[team_id] = name.strip()

        if not all(team_id in names_by_id for team_id in requested_ids):
            return None

        def normalize(value):
            value = unicodedata.normalize("NFKD", str(value))
            value = "".join(c for c in value if not unicodedata.combining(c))
            return re.sub(r"[^a-z0-9]", "", value.casefold())

        home_name = names_by_id[request.home_team_id]
        away_name = names_by_id[request.away_team_id]
        home_key = normalize(home_name)
        away_key = normalize(away_name)

        if not home_key or not away_key or home_key == away_key:
            return None

        sql = """
            SELECT
                f.fixture_id,
                f.event_date,
                f.home_team_name,
                f.away_team_name,

                h.total_shots AS h_total_shots,
                h.shots_on_target AS h_shots_on_target,
                h.corners AS h_corners,
                h.yellow_cards AS h_yellow_cards,
                h.red_cards AS h_red_cards,

                a.total_shots AS a_total_shots,
                a.shots_on_target AS a_shots_on_target,
                a.corners AS a_corners,
                a.yellow_cards AS a_yellow_cards,
                a.red_cards AS a_red_cards

            FROM fixtures f

            JOIN team_fixture_stats h
              ON h.fixture_id = f.fixture_id
             AND h.team_id = f.home_team_id

            JOIN team_fixture_stats a
              ON a.fixture_id = f.fixture_id
             AND a.team_id = f.away_team_id

            WHERE f.competition = ?
              AND f.season = ?
              AND f.status = 'FT'

              AND EXISTS (
                  SELECT 1
                  FROM data_sources ds
                  WHERE ds.fixture_id = f.fixture_id
                    AND ds.source_name = 'open-matchday'
                    AND ds.integrity_status = 'validated'
              )

            ORDER BY f.event_date DESC, f.fixture_id DESC
        """

        with sqlite3.connect(str(db_path)) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                sql, ("MEX_1_liga-mx", 2026)
            ).fetchall()

        metrics = (
            "total_shots",
            "shots_on_target",
            "corners",
            "yellow_cards",
            "red_cards",
            "total_cards",
        )

        histories = {
            "home": {
                "team_id": request.home_team_id,
                "team_name": home_name,
                "matches": [],
            },
            "away": {
                "team_id": request.away_team_id,
                "team_name": away_name,
                "matches": [],
            },
        }

        def valid_value(value):
            return (
                isinstance(value, int)
                and not isinstance(value, bool)
                and value >= 0
            )

        for row in rows:
            fixture_id = row["fixture_id"]
            if not isinstance(fixture_id, str) or not fixture_id.strip():
                continue

            normalized_home = normalize(row["home_team_name"])
            normalized_away = normalize(row["away_team_name"])

            if normalized_home == home_key:
                side = "home"
                own_prefix = "h"
                opponent_prefix = "a"
            elif normalized_away == home_key:
                side = "home"
                own_prefix = "a"
                opponent_prefix = "h"
            else:
                side = None

            if normalized_home == away_key:
                away_side = "away"
                away_own_prefix = "h"
                away_opponent_prefix = "a"
            elif normalized_away == away_key:
                away_side = "away"
                away_own_prefix = "a"
                away_opponent_prefix = "h"
            else:
                away_side = None

            for target_side, own, opponent in (
                (side, own_prefix if side else None, opponent_prefix if side else None),
                (
                    away_side,
                    away_own_prefix if away_side else None,
                    away_opponent_prefix if away_side else None,
                ),
            ):
                if target_side is None:
                    continue

                history_matches = histories[target_side]["matches"]
                if len(history_matches) >= last:
                    continue

                own_values = {
                    metric: row[f"{own}_{metric}"]
                    for metric in (
                        "total_shots",
                        "shots_on_target",
                        "corners",
                        "yellow_cards",
                        "red_cards",
                    )
                }

                opponent_values = {
                    metric: row[f"{opponent}_{metric}"]
                    for metric in (
                        "total_shots",
                        "shots_on_target",
                        "corners",
                        "yellow_cards",
                        "red_cards",
                    )
                }

                if (
                    valid_value(own_values["yellow_cards"])
                    and valid_value(own_values["red_cards"])
                ):
                    own_values["total_cards"] = (
                        own_values["yellow_cards"] + own_values["red_cards"]
                    )
                else:
                    own_values["total_cards"] = None

                if (
                    valid_value(opponent_values["yellow_cards"])
                    and valid_value(opponent_values["red_cards"])
                ):
                    opponent_values["total_cards"] = (
                        opponent_values["yellow_cards"]
                        + opponent_values["red_cards"]
                    )
                else:
                    opponent_values["total_cards"] = None

                match_totals = {}
                for metric in metrics:
                    first = own_values[metric]
                    second = opponent_values[metric]

                    if valid_value(first) and valid_value(second):
                        match_totals[metric] = first + second
                    else:
                        match_totals[metric] = None

                history_match = {
                    "fixture_id": fixture_id,
                    "date": row["event_date"],
                    **own_values,
                    "match_totals": match_totals,
                }

                history_matches.append(history_match)

        if not histories["home"]["matches"] and not histories["away"]["matches"]:
            return None

        return histories

    except Exception:
        # Si la fuente local no puede leerse, el constructor conserva
        # su ruta normal de API-Football.
        return None


def _build_team_markets(data_service, request):
    """Construye mercados colectivos sin mezclar historiales de proveedores."""
    if (
        data_service is None
        or not callable(getattr(data_service, "get_completed_fixture_ids", None))
        or not callable(getattr(data_service, "get_fixture_statistics", None))
        or request.league_id is None
        or request.season is None
        or request.home_team_id is None
        or request.away_team_id is None
    ):
        return {
            "status": "history_unavailable",
            "reason": "Se necesitan liga, temporada e identificadores de ambos equipos.",
            "home": None,
            "away": None,
            "match_totals": None,
        }

    metrics = (
        "total_shots",
        "shots_on_target",
        "corners",
        "yellow_cards",
        "red_cards",
        "total_cards",
    )

    def valid_value(value):
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and value >= 0
        )

    def has_minimum_evidence(histories, minimum=10):
        """Exige diez observaciones válidas por equipo y mercado."""
        if not isinstance(histories, dict):
            return False

        for side in ("home", "away"):
            history = histories.get(side)
            if not isinstance(history, dict):
                return False

            matches = history.get("matches")
            if not isinstance(matches, list):
                return False

            for metric in metrics:
                count = sum(
                    1 for match in matches
                    if isinstance(match, dict)
                    and valid_value(match.get(metric))
                )
                if count < minimum:
                    return False

        # Los totales se validan por partido, no sumando dos veces
        # el mismo encuentro desde los historiales de ambos equipos.
        home_matches = histories["home"]["matches"]
        for metric in metrics:
            count = sum(
                1 for match in home_matches
                if isinstance(match, dict)
                and isinstance(match.get("match_totals"), dict)
                and valid_value(match["match_totals"].get(metric))
            )
            if count < minimum:
                return False

        return True

    histories = {}

    local_histories = _collect_open_matchday_team_histories(
        data_service=data_service,
        request=request,
        last=10,
    )

    use_local = has_minimum_evidence(local_histories, minimum=10)

    if use_local:
        histories = {
            "home": local_histories["home"],
            "away": local_histories["away"],
        }
    else:
        # Respaldo completo: ambos equipos proceden de API-Football.
        # Nunca se mezclan partidos locales y externos en un mismo cálculo.
        for side, team_id in (
            ("home", request.home_team_id),
            ("away", request.away_team_id),
        ):
            histories[side] = collect_team_match_history(
                data_service=data_service,
                league_id=request.league_id,
                season=request.season,
                team_id=team_id,
                last=10,
            )

    team_results = {}

    for side, team_id in (
        ("home", request.home_team_id),
        ("away", request.away_team_id),
    ):
        history = histories[side]
        team_results[side] = {
            "team_id": team_id,
            "markets": {
                metric: calculate_team_metric_probabilities(history, metric)
                for metric in metrics
            },
        }

    total_markets = {
        metric: calculate_match_total_probabilities(
            list(histories.values()),
            metric,
        )
        for metric in metrics
    }

    all_markets = [
        market
        for side in ("home", "away")
        for market in team_results[side]["markets"].values()
    ] + list(total_markets.values())

    overall_status = (
        "ok"
        if all(market["status"] == "ok" for market in all_markets)
        else "partial_data"
    )

    return {
        "status": overall_status,
        "home": team_results["home"],
        "away": team_results["away"],
        "match_totals": {"markets": total_markets},
    }


def _add_fixture_lineup_players(
    context, payload, home_team_id, away_team_id
):
    """Añade titulares y suplentes sin sobrescribir datos manuales."""
    if context is None:
        context = FootballAnalysisContext()
    if not isinstance(payload, dict):
        return context
    response = payload.get("response")
    if not isinstance(response, list):
        return context

    for team_id, field in (
        (home_team_id, "home_players"),
        (away_team_id, "away_players"),
    ):
        rows = [
            row for row in response
            if isinstance(row, dict)
            and isinstance(row.get("team"), dict)
            and row["team"].get("id") == team_id
        ]
        if len(rows) != 1:
            continue

        # Registrar únicamente la formación oficial válida del proveedor.
        # Una formación manual existente tiene prioridad.
        tactics_field = (
            "home_tactics" if field == "home_players" else "away_tactics"
        )
        current_tactics = getattr(context, tactics_field)
        official_formation = rows[0].get("formation")

        if (
            isinstance(official_formation, str)
            and official_formation.strip()
            and (
                current_tactics is None
                or current_tactics.formation is None
            )
        ):
            try:
                formation_lines = [
                    int(value)
                    for value in official_formation.strip().split("-")
                ]
                formation_data = analyze_formation(
                    official_formation,
                    formation_lines,
                )
            except (TypeError, ValueError):
                formation_data = None

            if formation_data is not None:
                context_tactics = current_tactics
                setattr(
                    context,
                    tactics_field,
                    TacticalContext(
                        formation=formation_data["formation"],
                        players_per_line=formation_data["players_per_line"],
                        heatmap_positions=(
                            context_tactics.heatmap_positions
                            if context_tactics is not None
                            else None
                        ),
                    ),
                )

        players = getattr(context, field)
        for group, lineup_role in (
            ("startXI", "starter"),
            ("substitutes", "substitute"),
        ):
            entries = rows[0].get(group, [])
            if not isinstance(entries, list):
                continue
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                player = entry.get("player", entry)
                if not isinstance(player, dict):
                    continue
                player_id = player.get("id")
                name = player.get("name")
                if (
                    isinstance(player_id, bool)
                    or not isinstance(player_id, int)
                    or player_id <= 0
                    or not isinstance(name, str)
                    or not name.strip()
                ):
                    continue

                existing = next(
                    (item for item in players
                     if item.player_id == player_id),
                    None,
                )
                if existing is None:
                    existing = next(
                        (item for item in players
                         if item.player_name.strip().casefold()
                         == name.strip().casefold()),
                        None,
                    )
                lineup_availability = PlayerAvailabilityContext(
                    status="available",
                    source="fixture_lineup",
                    updated_at=datetime.now(timezone.utc),
                    confirmed=True,
                )

                if existing is not None:
                    if existing.player_id is None:
                        existing.player_id = player_id
                    existing.lineup_role = lineup_role
                    if existing.availability is None:
                        existing.availability = lineup_availability
                else:
                    players.append(
                        PlayerContext(
                            player_id=player_id,
                            player_name=name.strip(),
                            lineup_role=lineup_role,
                            availability=lineup_availability,
                        )
                    )
    return context

@router.post("/predict")
def predict_football(request: FootballPredictionRequest):
    try:
        expected_goals = calculate_expected_goals(
            request.home_attack_avg,
            request.home_defense_avg,
            request.away_attack_avg,
            request.away_defense_avg,
            request.league_home_avg,
            request.league_away_avg,
        )

        home_goals = expected_goals["home_expected_goals"]
        away_goals = expected_goals["away_expected_goals"]

        analysis_context = request.analysis
        data_service = None

        if request.league_id is not None or request.fixture_id is not None:
            data_service = FootballDataService()

        # Forma reciente y estadísticas local/visitante.
        if request.league_id is not None:
            home_recent_matches = data_service.get_recent_team_form(
                league_id=request.league_id,
                season=request.season,
                team_id=request.home_team_id,
                last=5,
            )

            away_recent_matches = data_service.get_recent_team_form(
                league_id=request.league_id,
                season=request.season,
                team_id=request.away_team_id,
                last=5,
            )

            if analysis_context is None:
                analysis_context = FootballAnalysisContext()

            analysis_context = _add_recent_form(
                analysis_context,
                "home_team",
                home_recent_matches,
            )
            analysis_context = _add_recent_form(
                analysis_context,
                "away_team",
                away_recent_matches,
            )

            get_team_statistics = getattr(
                data_service, "get_team_statistics", None
            )

            if callable(get_team_statistics):
                home_team = analysis_context.home_team
                if home_team is None or home_team.home_away_stats is None:
                    home_payload = get_team_statistics(
                        league_id=request.league_id,
                        season=request.season,
                        team_id=request.home_team_id,
                    )
                    analysis_context = _add_home_away_stats(
                        analysis_context,
                        "home_team",
                        _extract_venue_stats(home_payload, "home"),
                    )

                away_team = analysis_context.away_team
                if away_team is None or away_team.home_away_stats is None:
                    away_payload = get_team_statistics(
                        league_id=request.league_id,
                        season=request.season,
                        team_id=request.away_team_id,
                    )
                    analysis_context = _add_home_away_stats(
                        analysis_context,
                        "away_team",
                        _extract_venue_stats(away_payload, "away"),
                    )

        # Alineación oficial: antes de aplicar lesiones.
        if data_service is not None and request.fixture_id is not None:
            get_fixture_lineups = getattr(
                data_service, "get_fixture_lineups", None
            )
            if callable(get_fixture_lineups):
                lineup_payload = get_fixture_lineups(request.fixture_id)
                analysis_context = _add_fixture_lineup_players(
                    analysis_context,
                    lineup_payload,
                    request.home_team_id,
                    request.away_team_id,
                )

        # Lesiones y sanciones: consulta por partido o por equipo.
        if data_service is not None:
            get_player_injuries = getattr(
                data_service, "get_player_injuries", None
            )

            if callable(get_player_injuries):
                if analysis_context is None:
                    analysis_context = FootballAnalysisContext()

                if request.fixture_id is not None:
                    fixture_payload = get_player_injuries(
                        fixture_id=request.fixture_id
                    )
                    injuries = _extract_player_injuries(fixture_payload)

                    for injury in injuries:
                        if injury["team_id"] == request.home_team_id:
                            analysis_context = _add_player_injuries(
                                analysis_context, "home_team", [injury]
                            )
                        elif injury["team_id"] == request.away_team_id:
                            analysis_context = _add_player_injuries(
                                analysis_context, "away_team", [injury]
                            )

                elif request.league_id is not None:
                    home_payload = get_player_injuries(
                        league_id=request.league_id,
                        season=request.season,
                        team_id=request.home_team_id,
                    )
                    away_payload = get_player_injuries(
                        league_id=request.league_id,
                        season=request.season,
                        team_id=request.away_team_id,
                    )

                    analysis_context = _add_player_injuries(
                        analysis_context,
                        "home_team",
                        _extract_player_injuries(
                            home_payload,
                            default_team_id=request.home_team_id,
                        ),
                    )
                    analysis_context = _add_player_injuries(
                        analysis_context,
                        "away_team",
                        _extract_player_injuries(
                            away_payload,
                            default_team_id=request.away_team_id,
                        ),
                    )

        analysis_result = analyze_football_context(
            analysis_context
        )

        adjustment_result = adjust_expected_goals_with_context(
            expected_goals=expected_goals,
            analysis_result=analysis_result,
            home_attack_avg=request.home_attack_avg,
            home_defense_avg=request.home_defense_avg,
            away_attack_avg=request.away_attack_avg,
            away_defense_avg=request.away_defense_avg,
        )
        expected_goals = adjustment_result["expected_goals"]
        analysis_result["probability_adjustments"] = adjustment_result["details"]
        analysis_result["probabilities_adjusted"] = adjustment_result["details"]["applied"]

        # Recalcular todas las probabilidades con los goles ajustados.
        home_goals = expected_goals["home_expected_goals"]
        away_goals = expected_goals["away_expected_goals"]

        return {
            "sport": "football",
            "expected_goals": expected_goals,
            "match_probabilities": calculate_match_probabilities(
                home_goals,
                away_goals,
            ),
            "over_under": calculate_over_under(
                home_goals,
                away_goals,
            ),
            "both_teams_score": calculate_both_teams_score(
                home_goals,
                away_goals,
            ),
            "most_likely_scores": get_most_likely_scores(
                home_goals,
                away_goals,
            ),
            "analysis": analysis_result,
            "player_shots_markets": _build_player_shots_markets(
                data_service,
                analysis_context,
                request,
            ),
            "team_markets": {
                **_build_team_markets(data_service, request),
                "referee_card_analysis": _build_referee_card_analysis(
                    data_service, request
                ),
            },
        }

    except APISportsError as error:
        raise HTTPException(
            status_code=502,
            detail={
                "code": error.code,
                "message": (
                    "No se pudieron recuperar datos de API-Football: "
                    f"{error}"
                ),
            },
        )

    except RuntimeError as error:
        raise HTTPException(
            status_code=502,
            detail=f"No se pudieron recuperar datos de API-Football: {error}",
        )

    except (ValueError, ZeroDivisionError) as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )


@router.post("/predict/espn")
def predict_football_espn(request: ESPNFootballPredictionRequest):
    """Predicción automática basada exclusivamente en historial ESPN verificable."""
    try:
        service = ESPNDataService()
        competitors = service.get_event_competitors(
            request.league_slug, request.event_id
        )
        if (
            competitors["home"]["id"] != request.home_team_id
            or competitors["away"]["id"] != request.away_team_id
        ):
            raise HTTPException(
                status_code=400,
                detail="Los equipos enviados no coinciden con el partido registrado por ESPN.",
            )

        summary = service.get_match_summary(request.league_slug, request.event_id)
        header = summary.get("header") or {}
        competitions = header.get("competitions") or []
        status = (((competitions[0] if competitions else {}).get("status") or {}).get("type") or {}).get("state")
        if status in {"in", "post"}:
            raise HTTPException(
                status_code=409,
                detail="El partido ya comenzó o terminó; no se genera una predicción previa.",
            )
        event_date = ((competitions[0] if competitions else {}).get("date") or datetime.now(timezone.utc).date().isoformat())
        cutoff = str(event_date)[:10]

        home_history = service.get_team_history(
            request.league_slug, request.home_team_id, cutoff, limit=10
        )
        away_history = service.get_team_history(
            request.league_slug, request.away_team_id, cutoff, limit=10
        )
        home_matches = home_history.get("matches", [])
        away_matches = away_history.get("matches", [])
        home_complete = home_history.get("collection_complete") is True
        away_complete = away_history.get("collection_complete") is True

        if (
            len(home_matches) < 10
            or len(away_matches) < 10
            or not home_complete
            or not away_complete
        ):
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "insufficient_verified_history",
                    "message": "ESPN no proporciona diez partidos históricos completamente verificables para ambos equipos. No se calcularon probabilidades.",
                    "evidence": {
                        "home_matches": len(home_matches),
                        "away_matches": len(away_matches),
                        "home_collection_complete": home_complete,
                        "away_collection_complete": away_complete,
                        "home_collection": home_history.get("collection", {}),
                        "away_collection": away_history.get("collection", {}),
                        "minimum_matches": 10,
                    },
                },
            )

        def average(rows, key):
            values = [
                row[key] for row in rows
                if isinstance(row.get(key), int)
                and not isinstance(row.get(key), bool)
                and row[key] >= 0
            ]
            return sum(values) / len(values) if values else None

        home_attack = average(home_matches, "team_goals")
        home_defense = average(home_matches, "opponent_goals")
        away_attack = average(away_matches, "team_goals")
        away_defense = average(away_matches, "opponent_goals")
        reference_values = [
            row["team_goals"] for row in home_matches + away_matches
            if isinstance(row.get("team_goals"), int)
            and not isinstance(row.get("team_goals"), bool)
            and row["team_goals"] >= 0
        ]
        league_reference = sum(reference_values) / len(reference_values) if reference_values else None
        if any(value is None for value in (home_attack, home_defense, away_attack, away_defense, league_reference)) or league_reference <= 0:
            raise HTTPException(
                status_code=409,
                detail={"code": "insufficient_goal_data", "message": "El historial ESPN no contiene datos suficientes de goles para calcular el modelo."},
            )

        expected = calculate_expected_goals(
            home_attack, home_defense, away_attack, away_defense,
            league_reference, league_reference,
        )
        home_markets = {
            metric: calculate_team_metric_probabilities(home_history, metric)
            for metric in ("total_shots", "shots_on_target", "corners", "yellow_cards", "red_cards", "total_cards")
        }
        away_markets = {
            metric: calculate_team_metric_probabilities(away_history, metric)
            for metric in ("total_shots", "shots_on_target", "corners", "yellow_cards", "red_cards", "total_cards")
        }
        total_markets = {
            metric: calculate_match_total_probabilities([home_history, away_history], metric)
            for metric in ("total_shots", "shots_on_target", "corners", "yellow_cards", "red_cards", "total_cards")
        }
        return {
            "sport": "football",
            "provider": "ESPN",
            "expected_goals": expected,
            "match_probabilities": calculate_match_probabilities(expected["home_expected_goals"], expected["away_expected_goals"]),
            "over_under": calculate_over_under(expected["home_expected_goals"], expected["away_expected_goals"]),
            "both_teams_score": calculate_both_teams_score(expected["home_expected_goals"], expected["away_expected_goals"]),
            "most_likely_scores": get_most_likely_scores(expected["home_expected_goals"], expected["away_expected_goals"]),
            "analysis": {
                "context_received": True,
                "probabilities_adjusted": False,
                "data_source": "ESPN",
                "goal_model_evidence": {
                    "home_matches": len(home_matches), "away_matches": len(away_matches),
                    "minimum_matches": 10, "sufficient_data": True,
                    "league_reference_average": round(league_reference, 4),
                    "reference_method": "media combinada de goles anotados en los últimos diez partidos de ambos equipos; no es una media oficial de toda la liga",
                },
            },
            "team_markets": {
                "status": "partial_data", "home": {"team_id": request.home_team_id, "markets": home_markets},
                "away": {"team_id": request.away_team_id, "markets": away_markets},
                "match_totals": {"markets": total_markets},
                "referee_card_analysis": {"status": "unavailable", "reason": "ESPN no proporcionó un historial verificable del árbitro para este encuentro.", "probabilities_adjusted": False},
            },
            "player_shots_markets": {"home": [], "away": [], "status": "unavailable", "reason": "No se generaron mercados de jugador porque el historial individual ESPN aún no está completo y verificado."},
            "evidence": {"provider": "ESPN", "league": request.league_slug, "event_id": request.event_id, "home_history": home_history.get("collection"), "away_history": away_history.get("collection")},
        }
    except HTTPException:
        raise
    except ESPNDataError as error:
        raise HTTPException(status_code=502, detail={"code": "espn_error", "message": str(error)})
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))




# ============================================================
# PREDICCION AUTOMATICA CON HISTORIAL VERIFICABLE API-FOOTBALL
# ============================================================

class AutomaticFootballPredictionRequest(BaseModel):
    league_id: StrictInt = Field(gt=0)
    season: StrictInt = Field(ge=2000)
    home_team_id: StrictInt = Field(gt=0)
    away_team_id: StrictInt = Field(gt=0)
    fixture_id: StrictInt | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_automatic_teams(self):
        if self.home_team_id == self.away_team_id:
            raise ValueError(
                "Los equipos local y visitante deben ser diferentes."
            )
        return self


@router.post("/predict/automatic")
def predict_football_automatic(
    request: AutomaticFootballPredictionRequest,
):
    """
    Predicción automática:
    - Últimos 10 partidos terminados por equipo.
    - Referencia de goles calculada con partidos de toda la liga.
    - No utiliza promedios inventados ni historiales incompletos.
    - Reutiliza el motor y los mercados del endpoint principal.
    """
    try:
        service = FootballDataService()

        # 1. Historial reciente de ambos equipos.
        home_history = service.get_recent_team_form(
            league_id=request.league_id,
            season=request.season,
            team_id=request.home_team_id,
            last=10,
        )

        away_history = service.get_recent_team_form(
            league_id=request.league_id,
            season=request.season,
            team_id=request.away_team_id,
            last=10,
        )

        if not isinstance(home_history, list):
            home_history = []

        if not isinstance(away_history, list):
            away_history = []

        if len(home_history) < 10 or len(away_history) < 10:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "insufficient_team_history",
                    "message": (
                        "Se requieren diez partidos terminados y "
                        "verificables por equipo. No se generó la predicción."
                    ),
                    "evidence": {
                        "home_matches": len(home_history),
                        "away_matches": len(away_history),
                        "minimum_matches": 10,
                    },
                },
            )

        def safe_average(rows, key):
            values = []
            for row in rows:
                if not isinstance(row, dict):
                    continue
                value = row.get(key)
                if (
                    isinstance(value, int)
                    and not isinstance(value, bool)
                    and value >= 0
                ):
                    values.append(value)
            if len(values) < 10:
                return None
            return sum(values) / len(values)

        home_attack = safe_average(home_history, "team_goals")
        home_defense = safe_average(home_history, "opponent_goals")
        away_attack = safe_average(away_history, "team_goals")
        away_defense = safe_average(away_history, "opponent_goals")

        if any(
            value is None
            for value in (
                home_attack,
                home_defense,
                away_attack,
                away_defense,
            )
        ):
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "invalid_team_goal_history",
                    "message": (
                        "El historial no contiene diez registros válidos "
                        "de goles por equipo."
                    ),
                },
            )

        # 2. Recuperar todas las páginas de partidos terminados
        # de la liga. No aceptar una primera página como historial completo.

        fixtures_method = getattr(service, "get_fixtures", None)

        if not callable(fixtures_method):
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "league_fixtures_unavailable",
                    "message": "No está disponible la consulta general de la liga.",
                },
            )

        def fetch_league_page(page_number):
            payload = fixtures_method(
                league_id=request.league_id,
                season=request.season,
                status="FT-AET-PEN",
                page=page_number,
            )

            if not isinstance(payload, dict):
                raise HTTPException(
                    status_code=502,
                    detail={
                        "code": "invalid_league_response",
                        "message": "API-Football devolvió una respuesta de liga inválida.",
                        "page": page_number,
                    },
                )

            paging = payload.get("paging")
            rows = payload.get("response")

            if not isinstance(paging, dict) or not isinstance(rows, list):
                raise HTTPException(
                    status_code=502,
                    detail={
                        "code": "missing_pagination",
                        "message": "La respuesta no contiene datos verificables de paginación.",
                        "page": page_number,
                    },
                )

            current = paging.get("current")
            total = paging.get("total")

            valid_pagination = (
                isinstance(current, int)
                and not isinstance(current, bool)
                and isinstance(total, int)
                and not isinstance(total, bool)
                and current == page_number
                and total >= 1
                and total >= current
            )

            if not valid_pagination:
                raise HTTPException(
                    status_code=502,
                    detail={
                        "code": "invalid_pagination",
                        "message": "La paginación de API-Football no es consistente.",
                        "requested_page": page_number,
                        "pagination": paging,
                    },
                )

            return rows, total

        first_rows, total_pages = fetch_league_page(1)
        league_fixtures = list(first_rows)

        for page_number in range(2, total_pages + 1):
            page_rows, reported_total = fetch_league_page(page_number)

            if reported_total != total_pages:
                raise HTTPException(
                    status_code=502,
                    detail={
                        "code": "pagination_changed",
                        "message": "El total de páginas cambió durante la consulta.",
                        "expected_pages": total_pages,
                        "reported_pages": reported_total,
                        "failed_page": page_number,
                    },
                )

            league_fixtures.extend(page_rows)

        # Exigir una muestra mínima de toda la competición.
        if len(valid_league_matches) < 20:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "insufficient_league_reference",
                    "message": (
                        "No hay al menos veinte partidos terminados "
                        "y verificables de toda la liga. No se calcularon "
                        "probabilidades."
                    ),
                    "evidence": {
                        "verified_league_matches": len(valid_league_matches),
                        "minimum_matches": 20,
                    },
                },
            )

        league_home_values = [
            row["home_goals"] for row in valid_league_matches
        ]
        league_away_values = [
            row["away_goals"] for row in valid_league_matches
        ]

        league_home_avg = (
            sum(league_home_values) / len(league_home_values)
        )
        league_away_avg = (
            sum(league_away_values) / len(league_away_values)
        )

        if league_home_avg <= 0 or league_away_avg <= 0:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "invalid_league_reference",
                    "message": (
                        "La referencia de goles de la liga no es válida."
                    ),
                },
            )

        # 3. Reutilizar el endpoint principal y sus mercados.
        automatic_request = FootballPredictionRequest(
            home_attack_avg=home_attack,
            home_defense_avg=home_defense,
            away_attack_avg=away_attack,
            away_defense_avg=away_defense,
            league_home_avg=league_home_avg,
            league_away_avg=league_away_avg,
            league_id=request.league_id,
            season=request.season,
            home_team_id=request.home_team_id,
            away_team_id=request.away_team_id,
            fixture_id=request.fixture_id,
        )

        result = predict_football(automatic_request)

        if not isinstance(result, dict):
            raise HTTPException(
                status_code=502,
                detail="El motor principal no devolvió una predicción válida.",
            )

        result["prediction_mode"] = "automatic"
        result["data_evidence"] = {
            "provider": "API-Football",
            "team_history": {
                "home_verified_matches": len(home_history),
                "away_verified_matches": len(away_history),
                "minimum_matches_per_team": 10,
            },
            "league_reference": {
                "verified_matches": len(valid_league_matches),
                "minimum_matches": 20,
                "home_average_goals": league_home_avg,
                "away_average_goals": league_away_avg,
            },
            "input_averages": {
                "home_attack": home_attack,
                "home_defense": home_defense,
                "away_attack": away_attack,
                "away_defense": away_defense,
            },
        }

        return result

    except HTTPException:
        raise
    except APISportsError as error:
        raise HTTPException(
            status_code=502,
            detail={
                "code": error.code,
                "message": f"Error de API-Football: {error}",
            },
        )
    except (ValueError, ZeroDivisionError) as error:
        raise HTTPException(status_code=400, detail=str(error))
    except RuntimeError as error:
        raise HTTPException(
            status_code=502,
            detail=f"Error recuperando datos: {error}",
        )


# Consultas de catálogo para la pantalla de partidos.
def _run_catalog_request(method_name, **kwargs):
    data_service = FootballDataService()

    try:
        method = getattr(data_service, method_name)
        return method(**kwargs)

    except APISportsError as error:
        raise HTTPException(
            status_code=502,
            detail={
                "code": error.code,
                "message": (
                    "No se pudieron recuperar datos de API-Football: "
                    f"{error}"
                ),
            },
        )

    except RuntimeError as error:
        raise HTTPException(
            status_code=502,
            detail=f"No se pudieron recuperar datos de API-Football: {error}",
        )

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/countries")
def get_football_countries(name: str | None = None):
    return _run_catalog_request("get_countries", name=name)


@router.get("/leagues")
def get_football_leagues(
    country: str | None = None,
    season: int | None = Query(default=None, ge=2000),
    league_id: int | None = Query(default=None, gt=0),
):
    return _run_catalog_request(
        "get_leagues",
        country=country,
        season=season,
        league_id=league_id,
    )


@router.get("/seasons")
def get_football_seasons():
    return _run_catalog_request("get_available_seasons")


@router.get("/teams")
def get_football_teams(
    league_id: int = Query(..., gt=0),
    season: int = Query(..., ge=2000),
):
    return _run_catalog_request(
        "get_teams",
        league_id=league_id,
        season=season,
    )


@router.get("/standings")
def get_football_standings(
    league_id: int = Query(..., gt=0),
    season: int = Query(..., ge=2000),
):
    return _run_catalog_request(
        "get_standings",
        league_id=league_id,
        season=season,
    )


@router.get("/matches")
def get_football_matches(
    date: str | None = None,
    league_id: int | None = Query(default=None, gt=0),
    season: int | None = Query(default=None, ge=2000),
    team_id: int | None = Query(default=None, gt=0),
    status: str | None = None,
    source: str = "apisports",
    league_slug: str | None = None,
):
    source = source.strip().lower()

    if source not in ("apisports", "espn"):
        raise HTTPException(
            status_code=400,
            detail="Proveedor no válido. Usa apisports o espn.",
        )

    if source == "espn":
        if date is None:
            raise HTTPException(status_code=400, detail="ESPN requiere una fecha YYYY-MM-DD.")
        if league_id is not None or season is not None:
            raise HTTPException(status_code=400, detail="Usa league_slug para seleccionar una competición ESPN.")
        try:
            return ESPNDataService().get_matches(
                date, league_slug=league_slug, status=status, team_id=team_id
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))
        except ESPNDataError as error:
            raise HTTPException(status_code=502, detail={"code": "espn_error", "message": str(error)})

    if (league_id is None) != (season is None):
        raise HTTPException(
            status_code=400,
            detail="Liga y temporada deben proporcionarse juntas.",
        )

    if date is None and league_id is None and team_id is None:
        raise HTTPException(
            status_code=400,
            detail="Se requiere fecha, liga con temporada o equipo.",
        )

    return _run_catalog_request(
        "get_matches",
        date=date,
        league_id=league_id,
        season=season,
        team_id=team_id,
        status=status,
    )
