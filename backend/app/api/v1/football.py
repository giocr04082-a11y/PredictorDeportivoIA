from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.schemas.football import FootballAnalysisContext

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

    analysis: FootballAnalysisContext | None = None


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

        analysis_context = None

        if request.analysis is not None:
            analysis_context = request.analysis.model_dump(
                exclude_none=True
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
            "analysis": {
                "context_received": analysis_context is not None,
                "probabilities_adjusted": False,
                "data": analysis_context,
            },
        }

    except (ValueError, ZeroDivisionError) as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        )
