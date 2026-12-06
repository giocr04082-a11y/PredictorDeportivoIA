import math


def calculate_player_prime(
    recent_performance: float,
    historical_peak_performance: float,
    matches_sample: int,
) -> dict:
    """
    Compara el rendimiento reciente con el máximo histórico
    del propio jugador.

    No utiliza la edad para determinar el prime.
    """

    performance_values = [
        recent_performance,
        historical_peak_performance,
    ]

    for value in performance_values:
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
        ):
            raise ValueError(
                "El rendimiento debe ser un número finito."
            )

        if value < 0:
            raise ValueError(
                "El rendimiento no puede ser negativo."
            )

    if historical_peak_performance <= 0:
        raise ValueError(
            "El máximo histórico debe ser mayor que cero."
        )

    if (
        not isinstance(matches_sample, int)
        or isinstance(matches_sample, bool)
    ):
        raise ValueError(
            "La muestra debe ser un número entero."
        )

    if matches_sample < 0:
        raise ValueError(
            "La muestra no puede ser negativa."
        )

    prime_percentage = (
        recent_performance / historical_peak_performance
    ) * 100

    prime_percentage = min(prime_percentage, 100)

    if matches_sample >= 20:
        confidence = "high"
    elif matches_sample >= 10:
        confidence = "medium"
    elif matches_sample >= 5:
        confidence = "low"
    else:
        confidence = "insufficient"

    if confidence == "insufficient":
        prime_status = "insufficient_data"
    elif prime_percentage >= 90:
        prime_status = "near_peak"
    elif prime_percentage >= 75:
        prime_status = "strong"
    elif prime_percentage >= 50:
        prime_status = "below_peak"
    else:
        prime_status = "far_from_peak"

    return {
        "recent_performance": recent_performance,
        "historical_peak_performance": historical_peak_performance,
        "matches_sample": matches_sample,
        "prime_percentage": round(prime_percentage, 2),
        "confidence": confidence,
        "prime_status": prime_status,
        "age_used": False,
    }
