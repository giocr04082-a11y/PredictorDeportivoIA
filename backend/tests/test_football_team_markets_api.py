from types import SimpleNamespace

from app.api.v1.football import _build_team_markets


METRICS = (
    "total_shots",
    "shots_on_target",
    "corners",
    "yellow_cards",
    "red_cards",
    "total_cards",
)


def make_request():
    return SimpleNamespace(
        league_id=39,
        season=2024,
        home_team_id=10,
        away_team_id=20,
    )


def test_team_markets_integrate_home_away_and_match_totals(monkeypatch):
    collected = []
    team_calculations = []
    total_calculations = []

    def fake_collect(**kwargs):
        collected.append(kwargs)
        return {
            "team_id": kwargs["team_id"],
            "matches": [],
        }

    def fake_team_model(history, metric):
        team_calculations.append((history["team_id"], metric))
        return {
            "status": "ok",
            "expected_count": 12 if history["team_id"] == 10 else 8,
            "probabilities": {"1+": 0.8, "2+": 0.5, "3+": 0.2},
        }

    def fake_total_model(histories, metric):
        total_calculations.append(metric)
        return {
            "status": "ok",
            "expected_count": 20,
            "probabilities": {"1+": 0.9, "2+": 0.7, "3+": 0.4},
        }

    monkeypatch.setattr(
        "app.api.v1.football.collect_team_match_history",
        fake_collect,
    )
    monkeypatch.setattr(
        "app.api.v1.football.calculate_team_metric_probabilities",
        fake_team_model,
    )
    monkeypatch.setattr(
        "app.api.v1.football.calculate_match_total_probabilities",
        fake_total_model,
    )

    service = SimpleNamespace(
        get_completed_fixture_ids=lambda **kwargs: [],
        get_fixture_statistics=lambda **kwargs: {},
    )
    result = _build_team_markets(service, make_request())

    assert result["status"] == "ok"
    assert result["home"]["team_id"] == 10
    assert result["away"]["team_id"] == 20

    assert set(result["home"]["markets"]) == set(METRICS)
    assert set(result["away"]["markets"]) == set(METRICS)
    assert set(result["match_totals"]["markets"]) == set(METRICS)

    assert result["home"]["markets"]["total_shots"]["expected_count"] == 12
    assert result["away"]["markets"]["total_shots"]["expected_count"] == 8
    assert result["match_totals"]["markets"]["total_shots"]["expected_count"] == 20

    assert len(collected) == 2
    assert len(team_calculations) == 12
    assert len(total_calculations) == 6

    assert all(item["last"] == 10 for item in collected)


def test_team_markets_return_history_unavailable_without_service():
    result = _build_team_markets(None, make_request())

    assert result["status"] == "history_unavailable"
    assert result["home"] is None
    assert result["away"] is None
    assert result["match_totals"] is None


def test_team_markets_return_history_unavailable_without_required_methods():
    result = _build_team_markets(object(), make_request())

    assert result["status"] == "history_unavailable"
    assert result["home"] is None
    assert result["away"] is None
    assert result["match_totals"] is None


def test_team_markets_require_league_season_and_both_teams():
    request = make_request()
    request.away_team_id = None

    result = _build_team_markets(object(), request)

    assert result["status"] == "history_unavailable"
    assert result["match_totals"] is None


import pytest


@pytest.mark.parametrize("incomplete_side", ["home", "away"])
def test_incomplete_team_history_preserves_independent_market_evidence(
    monkeypatch, incomplete_side
):
    def fake_collect(**kwargs):
        team_id = kwargs["team_id"]
        is_home = team_id == 10

        matches = []
        for fixture_id in range(1, 11):
            corners = (
                (6 if is_home else 4)
                if fixture_id <= 8 or not is_home
                else None
            )

            matches.append({
                "fixture_id": fixture_id,
                "total_shots": 12 if is_home else 8,
                "corners": corners,
                "match_totals": {
                    "total_shots": 20,
                    "corners": 10 if fixture_id <= 8 else None,
                },
            })

        return {
            "team_id": team_id,
            "matches": matches,
            "collection_complete": incomplete_side != (
                "home" if is_home else "away"
            ),
        }

    monkeypatch.setattr(
        "app.api.v1.football.collect_team_match_history",
        fake_collect,
    )

    result = _build_team_markets(
        SimpleNamespace(
            get_completed_fixture_ids=lambda **kwargs: [],
            get_fixture_statistics=lambda **kwargs: {},
        ),
        make_request(),
    )

    home = result["home"]["markets"]
    away = result["away"]["markets"]
    totals = result["match_totals"]["markets"]

    # Los mercados de tiros no deben bloquearse por la
    # incompletitud global del historial.
    assert home["total_shots"]["status"] == "ok"
    assert away["total_shots"]["status"] == "ok"

    # Cada equipo conserva su propia evidencia por métrica.
    assert home["corners"]["status"] == "insufficient_data"
    assert home["corners"]["evidence"]["matches_available"] == 8

    assert away["corners"]["status"] == "ok"
    assert away["corners"]["evidence"]["matches_available"] == 10

    # Los totales solo aprovechan los encuentros con datos
    # válidos de ambos equipos para esa métrica.
    assert totals["total_shots"]["status"] == "ok"
    assert totals["total_shots"]["evidence"]["matches_available"] == 10

    assert totals["corners"]["status"] == "insufficient_data"
    assert totals["corners"]["evidence"]["matches_available"] == 8

    # La incompletitud de un equipo no debe borrar la evidencia
    # válida del otro ni forzar history_incomplete en todos.
    assert all(
        market["status"] != "history_incomplete"
        for market in home.values()
    )
    assert all(
        market["status"] != "history_incomplete"
        for market in away.values()
    )
