import math


def calculate_player_fitness(
    minutes_played: int,
    distance_km: float,
    sprint_count: int,
    accelerations: int,
    decelerations: int,
    top_speed_kmh: float,
) -> dict:
    """
    Calcula indicadores físicos a partir de datos disponibles.
    No representa un diagnóstico médico ni una medición clínica.
    """

    integer_values = [
        minutes_played,
        sprint_count,
        accelerations,
        decelerations,
    ]

    if any(
        not isinstance(value, int) or isinstance(value, bool)
        for value in integer_values
    ):
        raise ValueError("Los conteos deben ser números enteros.")

    if any(value < 0 for value in integer_values):
        raise ValueError("Los conteos no pueden ser negativos.")

    decimal_values = [distance_km, top_speed_kmh]

    if any(
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(value)
        for value in decimal_values
    ):
        raise ValueError("Las métricas físicas deben ser números finitos.")

    if any(value < 0 for value in decimal_values):
        raise ValueError("Las métricas físicas no pueden ser negativas.")

    if minutes_played <= 0:
        raise ValueError("Los minutos jugados deben ser mayores que cero.")

    if top_speed_kmh > 45:
        raise ValueError("La velocidad máxima supera el límite de validación.")

    distance_per_90 = distance_km * 90 / minutes_played
    sprints_per_90 = sprint_count * 90 / minutes_played
    accelerations_per_90 = accelerations * 90 / minutes_played
    decelerations_per_90 = decelerations * 90 / minutes_played

    return {
        "minutes_played": minutes_played,
        "distance_km": distance_km,
        "distance_per_90_km": distance_per_90,
        "sprint_count": sprint_count,
        "sprints_per_90": sprints_per_90,
        "accelerations": accelerations,
        "accelerations_per_90": accelerations_per_90,
        "decelerations": decelerations,
        "decelerations_per_90": decelerations_per_90,
        "top_speed_kmh": top_speed_kmh,
    }

