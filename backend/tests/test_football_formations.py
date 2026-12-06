
import pytest

from app.engines.football.tactical.formations import (
    analyze_formation,
)


def test_valid_formation_433():
    result = analyze_formation("4-3-3", [4, 3, 3])
    assert result["formation"] == "4-3-3"
    assert result["outfield_players"] == 10


def test_valid_formation_442():
    result = analyze_formation("4-4-2", [4, 4, 2])
    assert result["number_of_lines"] == 3


def test_valid_formation_352():
    result = analyze_formation("3-5-2", [3, 5, 2])
    assert result["players_per_line"] == [3, 5, 2]


def test_formation_with_four_lines():
    result = analyze_formation("4-2-3-1", [4, 2, 3, 1])
    assert result["number_of_lines"] == 4


def test_goalkeeper_not_included():
    result = analyze_formation("4-3-3", [4, 3, 3])
    assert result["goalkeeper_included"] is False


def test_empty_formation_rejected():
    with pytest.raises(ValueError):
        analyze_formation("", [4, 3, 3])


def test_wrong_player_total_rejected():
    with pytest.raises(ValueError):
        analyze_formation("4-3-2", [4, 3, 2])


def test_formation_name_mismatch_rejected():
    with pytest.raises(ValueError):
        analyze_formation("4-4-2", [4, 3, 3])


def test_invalid_line_count_rejected():
    with pytest.raises(ValueError):
        analyze_formation("10", [10])


def test_invalid_player_count_rejected():
    with pytest.raises(ValueError):
        analyze_formation("0-5-5", [0, 5, 5])
