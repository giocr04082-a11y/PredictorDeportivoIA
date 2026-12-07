from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

from app.schemas.football import (
    FootballAnalysisContext,
    HomeAwayStatsContext,
    PlayerAvailabilityContext,
    PlayerContext,
    RecentMatchContext,
    TeamContext,
)
from app.services.football_analysis import analyze_football_context
from app.services.football_data import FootballDataService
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
)


class FootballPredictionRequest(BaseModel):
    home_attack_avg: float = Field(ge=0, le=10)
    home_defense_avg: float = Field(ge=0, le=10)
    away_attack_avg: float = Field(ge=0, le=10)
    away_defense_avg: float = Field(ge=0, le=10)
    league_home_avg: float = Field(gt=0, le=10)
    league_away_avg: float = Field(gt=0, le=10)

    # Datos opcionales para recuperar forma reciente automáticamente.
    league_id: int | None = Field(default=None, gt=0)
    season: int | None = Field(default=None, ge=2000)
    home_team_id: int | None = Field(default=None, gt=0)
    away_team_id: int | None = Field(default=None, gt=0)

    analysis: FootballAnalysisContext | None = None

    @model_validator(mode="after")
    def validate_api_identifiers(self):
        identifiers = (
            self.league_id,
            self.season,
            self.home_team_id,
            self.away_team_id,
        )

        if any(value is not None for value in identifiers):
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




def _extract_player_injuries(payload):
    """Identifica lesiones y sanciones explícitas de API-Football."""
    if not isinstance(payload, dict):
        return []

    response = payload.get("response")
    if not isinstance(response, list):
        return []

    results = []

    for item in response:
        if not isinstance(item, dict):
            continue

        player = item.get("player") or {}
        if not isinstance(player, dict):
            continue

        name = player.get("name")
        reason = player.get("reason")

        if not isinstance(name, str) or not name.strip():
            continue
        if not isinstance(reason, str) or not reason.strip():
            continue

        normalized = reason.strip().lower()

        suspension_terms = ("suspend", "banned", "ban")
        injury_terms = (
            "injur", "illness", "virus", "fracture",
            "muscle", "ligament", "strain", "sprain",
            "broken", "surgery", "concussion",
        )

        if any(term in normalized for term in suspension_terms):
            status = "suspended"
        elif any(term in normalized for term in injury_terms):
            status = "injured"
        else:
            continue

        results.append({
            "player_name": name.strip(),
            "status": status,
            "reason": reason.strip(),
            "source": "API-Football injuries",
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "confirmed": True,
        })

    return results


def _add_player_injuries(context, team_side, injuries):
    """Agrega bajas sin duplicar jugadores ni sobrescribir datos manuales."""
    if not injuries:
        return context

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

        existing_index = next(
            (
                index for index, player in enumerate(players)
                if player.player_name.strip().casefold() == name_key
            ),
            None,
        )

        availability = PlayerAvailabilityContext(
            status=injury["status"],
            source=injury["source"],
            updated_at=injury["updated_at"],
            confirmed=injury["confirmed"],
        )

        if existing_index is not None:
            existing = players[existing_index]

            if existing.availability is not None:
                continue

            players[existing_index] = existing.model_copy(
                update={"availability": availability}
            )
        else:
            players.append(
                PlayerContext(
                    player_name=name,
                    availability=availability,
                )
            )

    return context.model_copy(update={field: players})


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

        # La consulta automática solo se realiza cuando
        # se proporcionan los cuatro identificadores.
        if request.league_id is not None:
            data_service = FootballDataService()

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

            # API-Football devuelve estadísticas de local y visitante
            # dentro de la respuesta general de cada equipo.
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
                    home_stats = _extract_venue_stats(
                        home_payload, "home"
                    )
                    analysis_context = _add_home_away_stats(
                        analysis_context, "home_team", home_stats
                    )

                away_team = analysis_context.away_team
                if away_team is None or away_team.home_away_stats is None:
                    away_payload = get_team_statistics(
                        league_id=request.league_id,
                        season=request.season,
                        team_id=request.away_team_id,
                    )
                    away_stats = _extract_venue_stats(
                        away_payload, "away"
                    )
                    analysis_context = _add_home_away_stats(
                        analysis_context, "away_team", away_stats
                    )

            # Consultar lesiones y sanciones de ambos equipos.
            get_player_injuries = getattr(
                data_service, "get_player_injuries", None
            )

            if callable(get_player_injuries):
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
                    _extract_player_injuries(home_payload),
                )
                analysis_context = _add_player_injuries(
                    analysis_context,
                    "away_team",
                    _extract_player_injuries(away_payload),
                )

        analysis_result = analyze_football_context(
            analysis_context
        )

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
        }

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
