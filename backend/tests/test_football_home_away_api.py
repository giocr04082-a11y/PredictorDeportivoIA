from app.api.v1.football import (
    _add_home_away_stats,
    _extract_venue_stats,
)
from app.schemas.football import FootballAnalysisContext


def sample_payload():
    return {
        "response": {
            "fixtures": {
                "played": {"home": 10, "away": 9},
                "wins": {"home": 7, "away": 3},
                "draws": {"home": 2, "away": 3},
                "loses": {"home": 1, "away": 3},
            },
            "goals": {
                "for": {
                    "total": {"home": 20, "away": 12}
                },
                "against": {
                    "total": {"home": 8, "away": 11}
                },
            },
            "clean_sheet": {"home": 4, "away": 2},
        }
    }


def test_extract_home_statistics():
    result = _extract_venue_stats(sample_payload(), "home")

    assert result["venue"] == "home"
    assert result["matches_played"] == 10
    assert result["wins"] == 7
    assert result["goals_scored"] == 20
    assert result["goals_conceded"] == 8


def test_extract_away_statistics():
    result = _extract_venue_stats(sample_payload(), "away")

    assert result["venue"] == "away"
    assert result["matches_played"] == 9
    assert result["wins"] == 3
    assert result["goals_scored"] == 12
    assert result["goals_conceded"] == 11


def test_missing_statistics_are_not_converted_to_zero():
    payload = sample_payload()
    del payload["response"]["clean_sheet"]["home"]

    assert _extract_venue_stats(payload, "home") is None


def test_invalid_statistics_are_rejected():
    payload = sample_payload()
    payload["response"]["fixtures"]["played"]["home"] = 0

    assert _extract_venue_stats(payload, "home") is None


def test_home_away_stats_are_added_to_context():
    context = FootballAnalysisContext()
    stats = _extract_venue_stats(sample_payload(), "home")

    updated = _add_home_away_stats(context, "home_team", stats)

    assert updated.home_team.home_away_stats.venue == "home"
    assert updated.home_team.home_away_stats.wins == 7


def test_manual_home_away_stats_are_preserved():
    context = FootballAnalysisContext.model_validate({
        "home_team": {
            "home_away_stats": {
                "venue": "home",
                "matches_played": 5,
                "wins": 4,
                "draws": 1,
                "losses": 0,
                "goals_scored": 12,
                "goals_conceded": 2,
                "clean_sheets": 3,
            }
        }
    })

    automatic = _extract_venue_stats(sample_payload(), "home")
    updated = _add_home_away_stats(context, "home_team", automatic)

    assert updated.home_team.home_away_stats.matches_played == 5
    assert updated.home_team.home_away_stats.goals_scored == 12
