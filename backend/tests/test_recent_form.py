import pytest

from app.engines.football.statistics.recent_form import calculate_recent_form


def test_calculate_recent_form():
    matches = [
        {"team_goals": 2, "opponent_goals": 0},
        {"team_goals": 1, "opponent_goals": 1},
        {"team_goals": 0, "opponent_goals": 1},
        {"team_goals": 3, "opponent_goals": 1},
        {"team_goals": 1, "opponent_goals": 0},
    ]

    result = calculate_recent_form(matches)

    assert result["data_available"] is True
    assert result["matches_played"] == 5
    assert result["wins"] == 3
    assert result["draws"] == 1
    assert result["losses"] == 1
    assert result["points"] == 10
    assert result["goals_scored"] == 7
    assert result["goals_conceded"] == 3
    assert result["goal_difference"] == 4
    assert result["win_percentage"] == 60.0
    assert result["recent_streak"] == ["W", "D", "L", "W", "W"]
    assert result["last_result"] == "W"


def test_empty_matches():
    result = calculate_recent_form([])

    assert result["data_available"] is False
    assert result["reason"] == "No recent matches available"


def test_matches_must_be_a_list():
    with pytest.raises(ValueError):
        calculate_recent_form("invalid")


def test_each_match_must_be_a_dictionary():
    with pytest.raises(ValueError):
        calculate_recent_form([1])


def test_missing_goals_are_rejected():
    with pytest.raises(ValueError):
        calculate_recent_form([{"team_goals": 2}])


@pytest.mark.parametrize(
    "match",
    [
        {"team_goals": -1, "opponent_goals": 0},
        {"team_goals": 2, "opponent_goals": -1},
        {"team_goals": 1.5, "opponent_goals": 0},
        {"team_goals": 2, "opponent_goals": "1"},
        {"team_goals": True, "opponent_goals": 0},
        {"team_goals": 1, "opponent_goals": False},
    ],
)
def test_invalid_goals_are_rejected(match):
    with pytest.raises(ValueError):
        calculate_recent_form([match])
