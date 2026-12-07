from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

from app.schemas.football import (
    FootballAnalysisContext,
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
