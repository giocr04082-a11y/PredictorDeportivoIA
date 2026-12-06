import math


def calculate_player_heatmap(
    positions: list[tuple[float, float]],
    grid_size: int = 5,
) -> dict:
    """
    Calcula la distribución de actividad de un jugador
    usando coordenadas reales del campo.

    Las coordenadas X e Y deben estar entre 0 y 100.
    No genera posiciones ficticias.
    """

    if not isinstance(positions, list):
        raise ValueError("Las posiciones deben ser una lista.")

    if (
        not isinstance(grid_size, int)
        or isinstance(grid_size, bool)
        or grid_size <= 0
        or grid_size > 20
    ):
        raise ValueError("grid_size debe ser un entero entre 1 y 20.")

    if not positions:
        raise ValueError("No hay posiciones disponibles.")

    heatmap = [
        [0 for _ in range(grid_size)]
        for _ in range(grid_size)
    ]

    for position in positions:
        if not isinstance(position, (tuple, list)) or len(position) != 2:
            raise ValueError("Cada posición debe contener X e Y.")

        x, y = position

        for coordinate in (x, y):
            if (
                not isinstance(coordinate, (int, float))
                or isinstance(coordinate, bool)
            ):
                raise ValueError("Las coordenadas deben ser numéricas.")

            if not math.isfinite(coordinate):
                raise ValueError("Las coordenadas deben ser números finitos.")

            if not 0 <= coordinate <= 100:
                raise ValueError("Las coordenadas deben estar entre 0 y 100.")

        column = min(int(x / 100 * grid_size), grid_size - 1)
        row = min(int(y / 100 * grid_size), grid_size - 1)

        heatmap[row][column] += 1

    total_positions = len(positions)

    return {
        "heatmap": heatmap,
        "grid_size": grid_size,
        "total_positions": total_positions,
        "data_available": True,
        "coordinate_system": "0-100",
    }
