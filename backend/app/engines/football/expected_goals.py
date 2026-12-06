import math


def calculate_expected_goals(
    home_attack_avg: float,
    home_defense_avg: float,
    away_attack_avg: float,
    away_defense_avg: float,
    league_home_avg: float,
    league_away_avg: float,
) -> dict:

    values = [
        home_attack_avg,
        home_defense_avg,
        away_attack_avg,
        away_defense_avg,
        league_home_avg,
        league_away_avg,
    ]

    if not all(math.isfinite(value) for value in values):
        raise ValueError("Todos los valores deben ser números finitos.")

    if any(value < 0 for value in values):
        raise ValueError("Los promedios no pueden ser negativos.")

    if league_home_avg <= 0 or league_away_avg <= 0:
        raise ValueError("Los promedios de liga deben ser mayores que cero.")

    expected_home = (
        home_attack_avg * away_defense_avg / league_home_avg
    )

    expected_away = (
        away_attack_avg * home_defense_avg / league_away_avg
    )

    return {
        "home_expected_goals": expected_home,
        "away_expected_goals": expected_away,
    }
