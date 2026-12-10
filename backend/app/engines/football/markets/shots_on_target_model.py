from app.engines.football.markets.shots_model import (
    calculate_metric_probabilities,
)


def calculate_shots_on_target_probabilities(
    history,
    expected_minutes=None,
):
    return calculate_metric_probabilities(
        history, "shots_on_target", expected_minutes
    )
