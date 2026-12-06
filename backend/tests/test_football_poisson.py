import math
import pytest

from app.engines.football.poisson import (
    poisson_probability,
    calculate_match_probabilities,
    calculate_over_under,
    calculate_both_teams_score,
    get_most_likely_scores,
)


def test_poisson_probability():
    result = poisson_probability(1.5, 0)
    assert result == pytest.approx(math.exp(-1.5))


def test_negative_expected_goals():
    with pytest.raises(ValueError):
        poisson_probability(-1, 0)


def test_match_probabilities_sum_to_one():
    result = calculate_match_probabilities(1.5, 1.0)
    total = sum(result.values())
    assert total == pytest.approx(1.0)


def test_over_under_sum_to_one():
    result = calculate_over_under(1.5, 1.0)

    for market in result.values():
        assert market["over"] + market["under"] == pytest.approx(1.0)


def test_both_teams_score():
    result = calculate_both_teams_score(1.5, 1.0)
    assert result["yes"] + result["no"] == pytest.approx(1.0)


def test_most_likely_scores():
    result = get_most_likely_scores(1.5, 1.0)

    assert len(result) == 5

    probabilities = [item["probability"] for item in result]

    assert probabilities == sorted(probabilities, reverse=True)
