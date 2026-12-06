
def analyze_formation(
    formation: str,
    players_per_line: list[int],
) -> dict:
    """
    Analiza la estructura numérica de una formación táctica.

    Ejemplo:
    4-3-3 representa cuatro defensores,
    tres mediocampistas y tres delanteros.

    No determina automáticamente el estilo de juego.
    """

    if not isinstance(formation, str) or not formation.strip():
        raise ValueError("La formación es obligatoria.")

    if not isinstance(players_per_line, list):
        raise ValueError("Las líneas deben proporcionarse en una lista.")

    if len(players_per_line) < 2 or len(players_per_line) > 4:
        raise ValueError("La formación debe tener entre 2 y 4 líneas.")

    for players in players_per_line:
        if (
            not isinstance(players, int)
            or isinstance(players, bool)
            or players <= 0
            or players > 10
        ):
            raise ValueError("Cada línea debe tener entre 1 y 10 jugadores.")

    if sum(players_per_line) != 10:
        raise ValueError(
            "La formación debe distribuir exactamente 10 jugadores de campo."
        )

    expected_formation = "-".join(
        str(players) for players in players_per_line
    )

    if formation.strip() != expected_formation:
        raise ValueError(
            "El nombre de la formación no coincide con su distribución."
        )

    return {
        "formation": expected_formation,
        "players_per_line": players_per_line.copy(),
        "outfield_players": sum(players_per_line),
        "number_of_lines": len(players_per_line),
        "goalkeeper_included": False,
        "tactical_style_determined": False,
    }
