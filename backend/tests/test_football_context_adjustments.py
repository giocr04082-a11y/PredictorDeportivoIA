from app.engines.football.context_adjustments import (
    adjust_expected_goals_with_context,
)

BASE = {
    "home_expected_goals": 1.5,
    "away_expected_goals": 1.1,
}


def adjust(context):
    return adjust_expected_goals_with_context(
        expected_goals=BASE,
        analysis_result=context,
        home_attack_avg=1.5,
        home_defense_avg=1.0,
        away_attack_avg=1.2,
        away_defense_avg=1.1,
    )


def test_without_context_keeps_original_expected_goals():
    result = adjust({})
    assert result["expected_goals"] == BASE
    assert result["details"]["applied"] is False


def test_recent_form_can_adjust_expected_goals():
    context = {
        "home_team": {
            "recent_form": {
                "matches_played": 5,
                "goals_scored_per_match": 2.5,
            }
        },
        "away_team": {
            "recent_form": {
                "matches_played": 5,
                "goals_conceded_per_match": 2.0,
            }
        },
    }
    result = adjust(context)
    assert result["expected_goals"]["home_expected_goals"] > 1.5
    assert result["details"]["applied"] is True


def test_home_away_stats_can_adjust_expected_goals():
    context = {
        "home_team": {
            "home_away_stats": {
                "matches_played": 8,
                "goals_scored_per_match": 2.4,
            }
        }
    }
    result = adjust(context)
    assert result["expected_goals"]["home_expected_goals"] > 1.5
    assert result["details"]["applied"] is True


def test_adjustments_never_exceed_ten_percent():
    context = {
        "home_team": {
            "recent_form": {
                "matches_played": 20,
                "goals_scored_per_match": 100.0,
            },
            "home_away_stats": {
                "matches_played": 20,
                "goals_scored_per_match": 100.0,
            },
        },
        "away_team": {
            "recent_form": {
                "matches_played": 20,
                "goals_conceded_per_match": 100.0,
            },
            "home_away_stats": {
                "matches_played": 20,
                "goals_conceded_per_match": 100.0,
            },
        },
    }
    result = adjust(context)
    details = result["details"]

    assert 0.90 <= details["home_factor"] <= 1.10
    assert 0.90 <= details["away_factor"] <= 1.10
    assert result["expected_goals"]["home_expected_goals"] <= 1.5 * 1.10
    assert result["expected_goals"]["away_expected_goals"] <= 1.1 * 1.10

def test_recent_form_has_priority_over_venue_stats():
    context = {
        "home_team": {
            "recent_form": {
                "matches_played": 5,
                "goals_scored_per_match": 2.5,
            },
            "home_away_stats": {
                "matches_played": 8,
                "goals_scored_per_match": 0.2,
            },
        }
    }

    result = adjust(context)

    assert result["details"]["home_evidence_count"] == 1
    assert result["details"]["home_evidence_sources"] == ["recent_form"]
    assert result["expected_goals"]["home_expected_goals"] > 1.5


def test_venue_stats_are_fallback_when_recent_sample_is_insufficient():
    context = {
        "home_team": {
            "recent_form": {
                "matches_played": 2,
                "goals_scored_per_match": 5.0,
            },
            "home_away_stats": {
                "matches_played": 8,
                "goals_scored_per_match": 2.4,
            },
        }
    }

    result = adjust(context)

    assert result["details"]["home_evidence_count"] == 1
    assert result["details"]["home_evidence_sources"] == [
        "home_away_stats"
    ]
    assert result["expected_goals"]["home_expected_goals"] > 1.5
