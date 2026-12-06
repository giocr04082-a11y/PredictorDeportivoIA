
def calculate_player_fatigue(
    minutes_last_7_days: int,
    matches_last_7_days: int,
    rest_days: int,
) -> dict:
    """
    Calcula indicadores simples de carga reciente.
    No es un diagnóstico médico ni una medición clínica de fatiga.
    """

    values = [
        minutes_last_7_days,
        matches_last_7_days,
        rest_days,
    ]

    if any(
        not isinstance(value, int) or isinstance(value, bool)
        for value in values
    ):
        raise ValueError("Todos los valores deben ser números enteros.")

    if any(value < 0 for value in values):
        raise ValueError("Los valores no pueden ser negativos.")

    if minutes_last_7_days > 630:
        raise ValueError("Los minutos superan el límite de validación.")

    if matches_last_7_days > 7:
        raise ValueError("Los partidos no pueden superar siete.")

    if rest_days > 30:
        raise ValueError("Los días de descanso superan el límite.")

    if matches_last_7_days == 0 and minutes_last_7_days > 0:
        raise ValueError(
            "No puede haber minutos jugados sin partidos registrados."
        )

    minutes_per_match = (
        minutes_last_7_days / matches_last_7_days
        if matches_last_7_days > 0
        else 0
    )

    if minutes_last_7_days >= 450 and rest_days <= 1:
        workload_level = "high"
    elif minutes_last_7_days >= 270 and rest_days <= 2:
        workload_level = "moderate"
    else:
        workload_level = "low"

    return {
        "minutes_last_7_days": minutes_last_7_days,
        "matches_last_7_days": matches_last_7_days,
        "rest_days": rest_days,
        "minutes_per_match": minutes_per_match,
        "workload_level": workload_level,
        "medical_assessment": False,
    }
