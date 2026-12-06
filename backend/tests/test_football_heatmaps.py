
import pytest

from app.engines.football.tactical.heatmaps import (
    calculate_player_heatmap,
)


def test_heatmap_counts_positions():
    result = calculate_player_heatmap(
        [(10, 10), (10, 10), (90, 90)]
    )
    assert result["total_positions"] == 3
    assert result["heatmap"][0][0] == 2
    assert result["heatmap"][4][4] == 1


def test_custom_grid_size():
    result = calculate_player_heatmap(
        [(50, 50)],
        grid_size=10,
    )
    assert result["grid_size"] == 10
    assert len(result["heatmap"]) == 10


def test_empty_positions_rejected():
    with pytest.raises(ValueError):
        calculate_player_heatmap([])


def test_invalid_grid_size_rejected():
    with pytest.raises(ValueError):
        calculate_player_heatmap([(10, 10)], 0)


def test_grid_size_above_limit_rejected():
    with pytest.raises(ValueError):
        calculate_player_heatmap([(10, 10)], 21)


def test_coordinates_below_zero_rejected():
    with pytest.raises(ValueError):
        calculate_player_heatmap([(-1, 50)])


def test_coordinates_above_100_rejected():
    with pytest.raises(ValueError):
        calculate_player_heatmap([(101, 50)])


def test_invalid_coordinate_type_rejected():
    with pytest.raises(ValueError):
        calculate_player_heatmap([("left", 50)])


def test_invalid_position_format_rejected():
    with pytest.raises(ValueError):
        calculate_player_heatmap([(10,)])


def test_boundary_coordinates():
    result = calculate_player_heatmap(
        [(0, 0), (100, 100)]
    )
    assert result["heatmap"][0][0] == 1
    assert result["heatmap"][4][4] == 1
