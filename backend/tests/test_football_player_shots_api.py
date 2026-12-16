from types import SimpleNamespace

from app.api.v1.football import _build_player_shots_markets


def make_player(
    player_id=500,
    expected_minutes=90,
    availability=SimpleNamespace(status="available", confirmed=True),
    lineup_role=None,
):
    return SimpleNamespace(
        player_id=player_id,
        player_name="Jugador de prueba",
        expected_minutes=expected_minutes,
        lineup_role=lineup_role,
        availability=availability,
    )


def make_request():
    return SimpleNamespace(
        home_team_id=10,
        away_team_id=20,
        league_id=39,
        season=2024,
    )


def make_history(number_of_matches=10):
    return {
        "matches": [
            {
                "fixture_id": index + 1,
                "minutes_played": 90,
                "total_shots": 2,
                "shots_on_target": 1,
            }
            for index in range(number_of_matches)
        ],
        "evidence": {
            "appearances": number_of_matches,
            "total_shots_matches": number_of_matches,
            "shots_on_target_matches": number_of_matches,
            "minimum_matches": 10,
            "total_shots_sufficient": number_of_matches >= 10,
            "shots_on_target_sufficient": number_of_matches >= 10,
        },
    }


def make_context(player):
    return SimpleNamespace(
        home_players=[player],
        away_players=[],
    )


def test_player_shots_markets_calculate_independent_probabilities(monkeypatch):
    history = make_history()
    calls = []
    monkeypatch.setattr(
        "app.api.v1.football.collect_player_match_history",
        lambda **kwargs: (calls.append(kwargs) or history),
    )

    result = _build_player_shots_markets(
        object(),
        make_context(make_player()),
        make_request(),
    )

    player_result = result["home"][0]

    assert calls[0]["last"] == 30
    assert player_result["status"] == "ok"
    assert player_result["markets"]["total_shots"]["status"] == "ok"
    assert player_result["markets"]["shots_on_target"]["status"] == "ok"

    assert set(
        player_result["markets"]["total_shots"]["probabilities"]
    ) == {"1+", "2+", "3+"}

    assert set(
        player_result["markets"]["shots_on_target"]["probabilities"]
    ) == {"1+", "2+", "3+"}


def test_player_shots_markets_reject_insufficient_history(monkeypatch):
    history = make_history(9)
    monkeypatch.setattr(
        "app.api.v1.football.collect_player_match_history",
        lambda **kwargs: history,
    )

    result = _build_player_shots_markets(
        object(),
        make_context(make_player()),
        make_request(),
    )

    markets = result["home"][0]["markets"]

    assert markets["total_shots"]["status"] == "insufficient_data"
    assert markets["shots_on_target"]["status"] == "insufficient_data"
    assert markets["total_shots"]["probabilities"] is None
    assert markets["shots_on_target"]["probabilities"] is None


def test_player_shots_markets_estimate_minutes_from_unknown_role_history(monkeypatch):
    history = make_history()
    monkeypatch.setattr(
        "app.api.v1.football.collect_player_match_history",
        lambda **kwargs: history,
    )

    result = _build_player_shots_markets(
        object(),
        make_context(make_player(expected_minutes=None)),
        make_request(),
    )

    player = result["home"][0]
    assert player["expected_minutes"] == 90
    assert player["expected_minutes_source"] == "historical_all_roles"
    assert player["expected_minutes_matches_used"] == 10
    assert player["markets"]["total_shots"]["status"] == "ok"
    assert player["markets"]["shots_on_target"]["status"] == "ok"


def test_player_shots_markets_do_not_estimate_without_enough_history(monkeypatch):
    history = make_history(4)
    monkeypatch.setattr(
        "app.api.v1.football.collect_player_match_history",
        lambda **kwargs: history,
    )

    result = _build_player_shots_markets(
        object(),
        make_context(make_player(expected_minutes=None)),
        make_request(),
    )

    player = result["home"][0]
    assert player["expected_minutes"] is None
    assert player["expected_minutes_source"] == "insufficient_history"
    assert player["markets"]["total_shots"]["status"] == "insufficient_data"
    assert player["markets"]["total_shots"]["probabilities"] is None


def test_player_without_id_does_not_request_history(monkeypatch):
    def unexpected_call(**kwargs):
        raise AssertionError("No debe consultar el historial sin player_id.")

    monkeypatch.setattr(
        "app.api.v1.football.collect_player_match_history",
        unexpected_call,
    )

    result = _build_player_shots_markets(
        object(),
        make_context(make_player(player_id=None)),
        make_request(),
    )

    assert result["home"][0]["status"] == "missing_player_id"
    assert result["home"][0]["markets"] is None


def test_unavailable_player_does_not_receive_shot_probabilities(monkeypatch):
    def unexpected_call(**kwargs):
        raise AssertionError("No debe consultar el historial de una baja.")

    monkeypatch.setattr(
        "app.api.v1.football.collect_player_match_history",
        unexpected_call,
    )

    availability = SimpleNamespace(status="injured")

    result = _build_player_shots_markets(
        object(),
        make_context(make_player(availability=availability)),
        make_request(),
    )

    assert result["home"][0]["status"] == "player_unavailable"
    assert result["home"][0]["markets"] is None


def test_unknown_availability_does_not_generate_probabilities(monkeypatch):
    def unexpected_call(**kwargs):
        raise AssertionError("No debe consultar historial sin disponibilidad.")

    monkeypatch.setattr(
        "app.api.v1.football.collect_player_match_history",
        unexpected_call,
    )

    result = _build_player_shots_markets(
        object(),
        make_context(make_player(availability=None)),
        make_request(),
    )

    assert result["home"][0]["status"] == "availability_unknown"
    assert result["home"][0]["markets"] is None


def test_probable_player_does_not_generate_unconditional_probabilities(monkeypatch):
    def unexpected_call(**kwargs):
        raise AssertionError("No debe consultar historial de disponibilidad incierta.")

    monkeypatch.setattr(
        "app.api.v1.football.collect_player_match_history",
        unexpected_call,
    )

    availability = SimpleNamespace(status="probable", confirmed=False)

    result = _build_player_shots_markets(
        object(),
        make_context(make_player(availability=availability)),
        make_request(),
    )

    assert result["home"][0]["status"] == "availability_uncertain"
    assert result["home"][0]["markets"] is None


def test_multiple_players_share_grouped_history(monkeypatch):
    history = make_history()
    calls = []

    def grouped_collector(**kwargs):
        calls.append(kwargs)
        return {
            player_id: {
                **history,
                "player_id": player_id,
                "team_id": kwargs["team_id"],
            }
            for player_id in kwargs["player_ids"]
        }

    def unexpected_individual_call(**kwargs):
        raise AssertionError(
            "Con varios jugadores debe utilizarse el recolector agrupado."
        )

    monkeypatch.setattr(
        "app.api.v1.football.collect_players_match_history",
        grouped_collector,
    )
    monkeypatch.setattr(
        "app.api.v1.football.collect_player_match_history",
        unexpected_individual_call,
    )

    context = make_context(make_player(player_id=500))
    context.home_players.append(make_player(player_id=501))

    result = _build_player_shots_markets(
        object(),
        context,
        make_request(),
    )

    assert len(result["home"]) == 2
    assert all(player["status"] == "ok" for player in result["home"])
    assert len(calls) == 1
    assert calls[0]["last"] == 30
    assert calls[0]["team_id"] == 10
    assert set(calls[0]["player_ids"]) == {500, 501}


def test_incomplete_history_never_generates_shot_probabilities(monkeypatch):
    history = make_history()
    history["evidence"]["collection_complete"] = False
    history["evidence"]["failed_fixture_count"] = 1

    monkeypatch.setattr(
        "app.api.v1.football.collect_player_match_history",
        lambda **kwargs: history,
    )

    def unexpected_calculation(*args, **kwargs):
        raise AssertionError(
            "No deben calcularse probabilidades con historial incompleto."
        )

    monkeypatch.setattr(
        "app.api.v1.football.calculate_player_shots_markets",
        unexpected_calculation,
    )

    result = _build_player_shots_markets(
        object(),
        make_context(make_player()),
        make_request(),
    )

    player = result["home"][0]
    assert player["status"] == "history_incomplete"
    assert player["markets"] is None
    assert player["evidence"]["collection_complete"] is False
    assert player["evidence"]["failed_fixture_count"] == 1
    assert "falló" in player["reason"]



def test_grouped_incomplete_history_blocks_probabilities_for_all_players(
    monkeypatch,
):
    calls = []

    def grouped_collector(**kwargs):
        calls.append(kwargs)
        result = {}

        for player_id in kwargs["player_ids"]:
            history = make_history()
            history["player_id"] = player_id
            history["team_id"] = kwargs["team_id"]
            history["evidence"]["collection_complete"] = False
            history["evidence"]["failed_fixture_count"] = 1
            result[player_id] = history

        return result

    def unexpected_individual_call(**kwargs):
        raise AssertionError(
            "No debe utilizarse el recolector individual."
        )

    def unexpected_calculation(*args, **kwargs):
        raise AssertionError(
            "No deben calcularse probabilidades con historial incompleto."
        )

    monkeypatch.setattr(
        "app.api.v1.football.collect_players_match_history",
        grouped_collector,
    )
    monkeypatch.setattr(
        "app.api.v1.football.collect_player_match_history",
        unexpected_individual_call,
    )
    monkeypatch.setattr(
        "app.api.v1.football.calculate_player_shots_markets",
        unexpected_calculation,
    )

    context = make_context(make_player(player_id=500))
    context.home_players.append(make_player(player_id=501))

    result = _build_player_shots_markets(
        object(),
        context,
        make_request(),
    )

    players = result["home"]

    assert len(players) == 2
    assert {player["player_id"] for player in players} == {500, 501}

    for player in players:
        assert player["status"] == "history_incomplete"
        assert player["markets"] is None
        assert player["evidence"]["collection_complete"] is False
        assert player["evidence"]["failed_fixture_count"] == 1

    assert len(calls) == 1
    assert set(calls[0]["player_ids"]) == {500, 501}
