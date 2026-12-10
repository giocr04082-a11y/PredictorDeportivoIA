from app.engines.football.markets.shots_model import (
    calculate_shots_probabilities,
)
from app.engines.football.markets.shots_on_target_model import (
    calculate_shots_on_target_probabilities,
)


def calculate_player_shots_markets(history, expected_minutes=None):
    """Coordina los modelos independientes de tiros del jugador."""
    return {
        "total_shots": calculate_shots_probabilities(
            history, expected_minutes
        ),
        "shots_on_target": calculate_shots_on_target_probabilities(
            history, expected_minutes
        ),
    }
