
def calculate_player_stats(
    minutes_played: int,
    goals: int,
    assists: int,
    shots: int,
    shots_on_target: int,
    passes_attempted: int,
    passes_completed: int,
) -> dict:
    """
    Calcula estadísticas individuales y métricas por cada 90 minutos.
    """

    values = [
        minutes_played,
        goals,
        assists,
        shots,
        shots_on_target,
        passes_attempted,
        passes_completed,
    ]

    if any(
        not isinstance(value, int) or isinstance(value, bool)
        for value in values
    ):
        raise ValueError("Todas las estadísticas deben ser números enteros.")

    if any(value < 0 for value in values):
        raise ValueError("Las estadísticas no pueden ser negativas.")

    if minutes_played <= 0:
        raise ValueError("Los minutos jugados deben ser mayores que cero.")

    if shots_on_target > shots:
        raise ValueError("Los tiros a puerta no pueden superar los tiros totales.")

    if passes_completed > passes_attempted:
        raise ValueError("Los pases completados no pueden superar los intentados.")

    minutes_factor = 90 / minutes_played

    return {
        "minutes_played": minutes_played,
        "goals": goals,
        "assists": assists,
        "shots": shots,
        "shots_on_target": shots_on_target,
        "passes_attempted": passes_attempted,
        "passes_completed": passes_completed,
        "goals_per_90": goals * minutes_factor,
        "assists_per_90": assists * minutes_factor,
        "goal_contributions_per_90": (goals + assists) * minutes_factor,
        "shots_per_90": shots * minutes_factor,
        "shots_on_target_per_90": shots_on_target * minutes_factor,
        "shot_accuracy_percentage": (
            shots_on_target / shots * 100 if shots > 0 else 0
        ),
        "pass_accuracy_percentage": (
            passes_completed / passes_attempted * 100
            if passes_attempted > 0 else 0
        ),
    }
