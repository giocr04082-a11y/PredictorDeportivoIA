
import math


def calculate_advanced_metrics(
    goals: int,
    shots: int,
    expected_goals: float,
    expected_assists: float,
    passes_attempted: int,
    passes_completed: int,
    opponent_passes_allowed: int,
    defensive_actions: int,
) -> dict:
    """
    Calcula métricas avanzadas de rendimiento futbolístico.
    """

    integer_values = [
        goals,
        shots,
        passes_attempted,
        passes_completed,
        opponent_passes_allowed,
        defensive_actions,
    ]

    if any(
        not isinstance(value, int) or isinstance(value, bool)
        for value in integer_values
    ):
        raise ValueError("Las estadísticas enteras deben ser números enteros.")

    if any(value < 0 for value in integer_values):
        raise ValueError("Las estadísticas no pueden ser negativas.")

    decimal_values = [expected_goals, expected_assists]

    if any(
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(value)
        for value in decimal_values
    ):
        raise ValueError("xG y xA deben ser números finitos.")

    if expected_goals < 0 or expected_assists < 0:
        raise ValueError("xG y xA no pueden ser negativos.")

    if goals > shots:
        raise ValueError("Los goles no pueden superar los tiros totales.")

    if passes_completed > passes_attempted:
        raise ValueError("Los pases completados no pueden superar los intentados.")

    if opponent_passes_allowed > 0 and defensive_actions <= 0:
        raise ValueError("Se necesitan acciones defensivas para calcular PPDA.")

    if opponent_passes_allowed == 0 and defensive_actions == 0:
        ppda = None
    elif opponent_passes_allowed == 0:
        ppda = 0.0
    else:
        ppda = opponent_passes_allowed / defensive_actions

    return {
        "expected_goals": expected_goals,
        "expected_assists": expected_assists,
        "goals_minus_xg": goals - expected_goals,
        "shot_conversion_percentage": (
            goals / shots * 100 if shots > 0 else 0
        ),
        "pass_accuracy_percentage": (
            passes_completed / passes_attempted * 100
            if passes_attempted > 0 else 0
        ),
        "ppda": ppda,
    }
