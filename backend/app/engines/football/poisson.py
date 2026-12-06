import math


def poisson_probability(expected_goals: float, goals: int) -> float:
    """
    Calcula la probabilidad de marcar una cantidad
    determinada de goles utilizando Poisson.
    """

    if expected_goals < 0:
        raise ValueError("Los goles esperados no pueden ser negativos.")

    if goals < 0:
        raise ValueError("Los goles no pueden ser negativos.")

    return (
        math.exp(-expected_goals)
        * expected_goals**goals
        / math.factorial(goals)
    )


def calculate_score_probabilities(
    home_expected_goals: float,
    away_expected_goals: float,
    max_goals: int = 10,
) -> dict:
    """
    Calcula las probabilidades de los marcadores
    posibles de un partido.
    """

    if max_goals < 0:
        raise ValueError("max_goals no puede ser negativo.")

    probabilities = {}

    for home_goals in range(max_goals + 1):
        for away_goals in range(max_goals + 1):

            home_probability = poisson_probability(
                home_expected_goals,
                home_goals,
            )

            away_probability = poisson_probability(
                away_expected_goals,
                away_goals,
            )

            probabilities[
                f"{home_goals}-{away_goals}"
            ] = home_probability * away_probability

    return probabilities
def calculate_match_probabilities(
    home_expected_goals: float,
    away_expected_goals: float,
    max_goals: int = 10,
) -> dict:

    score_probabilities = calculate_score_probabilities(
        home_expected_goals,
        away_expected_goals,
        max_goals,
    )

    home_win = 0.0
    draw = 0.0
    away_win = 0.0

    for score, probability in score_probabilities.items():

        home_goals, away_goals = map(int, score.split("-"))

        if home_goals > away_goals:
            home_win += probability

        elif home_goals == away_goals:
            draw += probability

        else:
            away_win += probability

    total = home_win + draw + away_win

    return {
        "home_win": home_win / total,
        "draw": draw / total,
        "away_win": away_win / total,
    }
def calculate_over_under(
    home_expected_goals: float,
    away_expected_goals: float,
    lines: tuple = (1.5, 2.5, 3.5),
) -> dict:

    scores = calculate_score_probabilities(
        home_expected_goals,
        away_expected_goals,
        max_goals=15,
    )

    results = {}

    for line in lines:
        over = sum(
            probability
            for score, probability in scores.items()
            if sum(map(int, score.split("-"))) > line
        )

        under = sum(
            probability
            for score, probability in scores.items()
            if sum(map(int, score.split("-"))) < line
        )

        results[str(line)] = {
            "over": over,
            "under": under,
        }

    return results


def calculate_both_teams_score(
    home_expected_goals: float,
    away_expected_goals: float,
) -> dict:

    home_zero = poisson_probability(home_expected_goals, 0)
    away_zero = poisson_probability(away_expected_goals, 0)

    both_score = (1 - home_zero) * (1 - away_zero)

    return {
        "yes": both_score,
        "no": 1 - both_score,
    }


def get_most_likely_scores(
    home_expected_goals: float,
    away_expected_goals: float,
    limit: int = 5,
) -> list:

    scores = calculate_score_probabilities(
        home_expected_goals,
        away_expected_goals,
        max_goals=10,
    )

    ranked_scores = sorted(
        scores.items(),
        key=lambda item: item[1],
        reverse=True,
    )

    return [
        {
            "score": score,
            "probability": probability,
        }
        for score, probability in ranked_scores[:limit]
    ]
