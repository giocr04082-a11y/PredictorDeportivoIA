from app.schemas.football import (
    FootballAnalysisContext,
    TeamContext,
)
from app.services.football_analysis import (
    analyze_football_context,
)


def test_analyzes_home_and_away_recent_form():
    context = FootballAnalysisContext(
        home_team=TeamContext(
            matches_played=5,
            wins=3,
            draws=1,
            losses=1,
            goals_scored=8,
            goals_conceded=4,
            clean_sheets=2,
            recent_matches=[
                {"team_goals": 2, "opponent_goals": 0},
                {"team_goals": 1, "opponent_goals": 1},
                {"team_goals": 0, "opponent_goals": 1},
                {"team_goals": 3, "opponent_goals": 1},
                {"team_goals": 2, "opponent_goals": 1},
            ],
        ),
        away_team=TeamContext(
            matches_played=5,
            wins=1,
            draws=1,
            losses=3,
            goals_scored=4,
            goals_conceded=8,
            clean_sheets=1,
            recent_matches=[
                {"team_goals": 0, "opponent_goals": 2},
                {"team_goals": 1, "opponent_goals": 1},
                {"team_goals": 1, "opponent_goals": 0},
                {"team_goals": 0, "opponent_goals": 3},
                {"team_goals": 0, "opponent_goals": 2},
            ],
        ),
    )

    result = analyze_football_context(context)

    home_form = result["home_team"]["recent_form"]
    away_form = result["away_team"]["recent_form"]

    assert home_form["data_available"] is True
    assert home_form["wins"] == 3
    assert home_form["draws"] == 1
    assert home_form["losses"] == 1
    assert home_form["recent_streak"] == [
        "W", "D", "L", "W", "W"
    ]

    assert away_form["data_available"] is True
    assert away_form["wins"] == 1
    assert away_form["draws"] == 1
    assert away_form["losses"] == 3
    assert away_form["recent_streak"] == [
        "L", "D", "W", "L", "L"
    ]

    assert result["probabilities_adjusted"] is False


def test_recent_form_unavailable_without_matches():
    context = FootballAnalysisContext(
        home_team=TeamContext(
            matches_played=5,
            wins=2,
            draws=2,
            losses=1,
            goals_scored=7,
            goals_conceded=5,
            clean_sheets=1,
        )
    )

    result = analyze_football_context(context)

    recent_form = result["home_team"]["recent_form"]

    assert recent_form["data_available"] is False
    assert recent_form["reason"] == "No recent matches available"


def test_recent_form_works_with_incomplete_team_statistics():
    context = FootballAnalysisContext(
        home_team=TeamContext(
            recent_matches=[
                {"team_goals": 2, "opponent_goals": 0},
                {"team_goals": 1, "opponent_goals": 1},
            ]
        )
    )

    result = analyze_football_context(context)

    home_team = result["home_team"]

    assert home_team["data_available"] is False
    assert home_team["reason"] == "Incomplete team statistics"
    assert home_team["recent_form"]["data_available"] is True
    assert home_team["recent_form"]["wins"] == 1
    assert home_team["recent_form"]["draws"] == 1


def test_none_context_does_not_adjust_probabilities():
    result = analyze_football_context(None)

    assert result["context_received"] is False
    assert result["probabilities_adjusted"] is False
    assert result["data"] is None
