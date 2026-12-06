

def calculate_home_away_stats(
    venue: str,
    matches_played: int,
    wins: int,
    draws: int,
    losses: int,
    goals_scored: int,
    goals_conceded: int,
    clean_sheets: int,
) -> dict:
    """
    Calcula el rendimiento de un equipo como local o visitante.
    """

    if venue not in ("home", "away"):
        raise ValueError("La condición debe ser 'home' o 'away'.")

    values = [
        matches_played,
        wins,
        draws,
        losses,
        goals_scored,
        goals_conceded,
        clean_sheets,
    ]

    if any(
        not isinstance(value, int) or isinstance(value, bool)
        for value in values
    ):
        raise ValueError("Todas las estadísticas deben ser números enteros.")

    if any(value < 0 for value in values):
        raise ValueError("Las estadísticas no pueden ser negativas.")

    if matches_played <= 0:
        raise ValueError("Los partidos jugados deben ser mayores que cero.")

    if wins + draws + losses != matches_played:
        raise ValueError(
            "La suma de victorias, empates y derrotas debe coincidir "
            "con los partidos jugados."
        )

    if clean_sheets > matches_played:
        raise ValueError(
            "Las porterías a cero no pueden superar los partidos jugados."
        )

    points = wins * 3 + draws

    return {
        "venue": venue,
        "matches_played": matches_played,
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "points": points,
        "points_per_match": points / matches_played,
        "win_percentage": wins / matches_played * 100,
        "draw_percentage": draws / matches_played * 100,
        "loss_percentage": losses / matches_played * 100,
        "goals_scored": goals_scored,
        "goals_conceded": goals_conceded,
        "goals_scored_per_match": goals_scored / matches_played,
        "goals_conceded_per_match": goals_conceded / matches_played,
        "goal_difference": goals_scored - goals_conceded,
        "clean_sheets": clean_sheets,
        "clean_sheet_percentage": clean_sheets / matches_played * 100,
    }
