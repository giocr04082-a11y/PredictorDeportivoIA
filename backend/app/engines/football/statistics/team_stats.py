
def calculate_team_stats(
    matches_played: int,
    wins: int,
    draws: int,
    losses: int,
    goals_scored: int,
    goals_conceded: int,
    clean_sheets: int,
) -> dict:
    """
    Calcula estadísticas generales de un equipo.
    """

    values = [
        matches_played,
        wins,
        draws,
        losses,
        goals_scored,
        goals_conceded,
        clean_sheets,
    ]

    if any(not isinstance(value, int) or isinstance(value, bool) for value in values):
        raise ValueError("Todas las estadísticas deben ser números enteros.")

    if any(value < 0 for value in values):
        raise ValueError("Las estadísticas no pueden ser negativas.")

    if matches_played <= 0:
        raise ValueError("Debe existir al menos un partido jugado.")

    if wins + draws + losses != matches_played:
        raise ValueError("Victorias, empates y derrotas deben sumar los partidos jugados.")

    if clean_sheets > matches_played:
        raise ValueError("Las porterías a cero no pueden superar los partidos jugados.")

    return {
        "matches_played": matches_played,
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "goals_scored": goals_scored,
        "goals_conceded": goals_conceded,
        "clean_sheets": clean_sheets,
        "points": wins * 3 + draws,
        "win_percentage": wins / matches_played * 100,
        "draw_percentage": draws / matches_played * 100,
        "loss_percentage": losses / matches_played * 100,
        "goals_scored_per_match": goals_scored / matches_played,
        "goals_conceded_per_match": goals_conceded / matches_played,
        "clean_sheet_percentage": clean_sheets / matches_played * 100,
        "goal_difference": goals_scored - goals_conceded,
    }
