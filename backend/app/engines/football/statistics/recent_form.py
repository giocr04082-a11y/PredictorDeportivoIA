def calculate_recent_form(matches: list[dict]) -> dict:
    """
    Analiza los resultados recientes de un equipo.
    Los partidos deben estar ordenados del más antiguo
    al más reciente.
    """
    if not isinstance(matches, list):
        raise ValueError("Los partidos deben estar en una lista.")

    if not matches:
        return {
            "data_available": False,
            "reason": "No recent matches available",
        }

    wins = 0
    draws = 0
    losses = 0
    goals_scored = 0
    goals_conceded = 0
    streak = []

    for match in matches:
        if not isinstance(match, dict):
            raise ValueError("Cada partido debe ser un diccionario.")

        if "team_goals" not in match or "opponent_goals" not in match:
            raise ValueError("Faltan goles en los datos del partido.")

        team_goals = match["team_goals"]
        opponent_goals = match["opponent_goals"]

        values = (team_goals, opponent_goals)

        if any(
            not isinstance(value, int)
            or isinstance(value, bool)
            or value < 0
            for value in values
        ):
            raise ValueError("Los goles deben ser enteros no negativos.")

        goals_scored += team_goals
        goals_conceded += opponent_goals

        if team_goals > opponent_goals:
            wins += 1
            streak.append("W")
        elif team_goals == opponent_goals:
            draws += 1
            streak.append("D")
        else:
            losses += 1
            streak.append("L")

    total = len(matches)

    return {
        "data_available": True,
        "matches_played": total,
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "points": wins * 3 + draws,
        "win_percentage": round(wins / total * 100, 2),
        "goals_scored": goals_scored,
        "goals_conceded": goals_conceded,
        "goal_difference": goals_scored - goals_conceded,
        "goals_scored_per_match": round(goals_scored / total, 2),
        "goals_conceded_per_match": round(goals_conceded / total, 2),
        "recent_streak": streak,
        "last_result": streak[-1],
    }
