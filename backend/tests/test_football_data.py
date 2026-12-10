import pytest

from app.services.football_data import FootballDataService


class FakeClient:
    def __init__(self):
        self.endpoint = None
        self.params = None

    def get(self, endpoint, params=None):
        self.endpoint = endpoint
        self.params = params
        return {"response": []}


def test_get_fixtures():
    client = FakeClient()
    service = FootballDataService(client)

    result = service.get_fixtures(262, 2024)

    assert result == {"response": []}
    assert client.endpoint == "fixtures"
    assert client.params == {
        "league": 262,
        "season": 2024,
    }
def test_get_fixtures_with_filters():
    client = FakeClient()
    service = FootballDataService(client)

    service.get_fixtures(
        league_id=39,
        season=2024,
        date="2024-05-19",
        team_id=33,
        last=5,
    )

    assert client.params == {
        "league": 39,
        "season": 2024,
        "date": "2024-05-19",
        "team": 33,
        "last": 5,
    }


def test_get_fixture_statistics():
    client = FakeClient()
    service = FootballDataService(client)

    service.get_fixture_statistics(123)

    assert client.endpoint == "fixtures/statistics"
    assert client.params == {"fixture": 123}


def test_get_fixture_lineups():
    client = FakeClient()
    service = FootballDataService(client)

    service.get_fixture_lineups(123)

    assert client.endpoint == "fixtures/lineups"
    assert client.params == {"fixture": 123}


def test_get_fixture_players():
    client = FakeClient()
    service = FootballDataService(client)

    service.get_fixture_players(123)

    assert client.endpoint == "fixtures/players"
    assert client.params == {"fixture": 123}
def test_get_player_injuries():
    client = FakeClient()
    service = FootballDataService(client)

    service.get_player_injuries(262, 2024, team_id=2291)

    assert client.endpoint == "injuries"
    assert client.params == {
        "league": 262,
        "season": 2024,
        "team": 2291,
    }


def test_get_player_injuries_by_fixture():
    client = FakeClient()
    service = FootballDataService(client)

    service.get_player_injuries(fixture_id=123)

    assert client.endpoint == "injuries"
    assert client.params == {
        "fixture": 123,
    }


@pytest.mark.parametrize(
    "league_id, season",
    [
        (0, 2024),
        (-1, 2024),
        (262, 1999),
    ],
)
def test_get_fixtures_rejects_invalid_values(league_id, season):
    service = FootballDataService(FakeClient())

    with pytest.raises(ValueError):
        service.get_fixtures(league_id, season)


@pytest.mark.parametrize(
    "fixture_id",
    [0, -1],
)
def test_fixture_methods_reject_invalid_ids(fixture_id):
    service = FootballDataService(FakeClient())

    with pytest.raises(ValueError):
        service.get_fixture_statistics(fixture_id)
@pytest.mark.parametrize(
    "team_id, last",
    [
        (0, 5),
        (-1, 5),
        (33, 0),
        (33, -1),
    ],
)
def test_get_fixtures_rejects_invalid_filters(team_id, last):
    service = FootballDataService(FakeClient())

    with pytest.raises(ValueError):
        service.get_fixtures(
            league_id=39,
            season=2024,
            team_id=team_id,
            last=last,
        )


def test_get_player_injuries_rejects_invalid_values():
    service = FootballDataService(FakeClient())

    with pytest.raises(ValueError):
        service.get_player_injuries(0, 2024)

    with pytest.raises(ValueError):
        service.get_player_injuries(262, 1999)

    with pytest.raises(ValueError):
        service.get_player_injuries(262, 2024, team_id=0)
@pytest.mark.parametrize(
    "fixture_id",
    [0, -1, True, False, 1.5, "123"],
)
def test_get_player_injuries_rejects_invalid_fixture_id(fixture_id):
    service = FootballDataService(FakeClient())

    with pytest.raises(ValueError):
        service.get_player_injuries(fixture_id=fixture_id)


def test_get_team_statistics():
    client = FakeClient()
    service = FootballDataService(client)

    service.get_team_statistics(39, 2024, 33)

    assert client.endpoint == "teams/statistics"
    assert client.params == {
        "league": 39,
        "season": 2024,
        "team": 33,
    }


def test_get_team_statistics_with_venue():
    client = FakeClient()
    service = FootballDataService(client)

    service.get_team_statistics(39, 2024, 33, venue="home")

    assert client.params["venue"] == "home"


def test_get_team_statistics_rejects_invalid_values():
    service = FootballDataService(FakeClient())

    with pytest.raises(ValueError):
        service.get_team_statistics(0, 2024, 33)

    with pytest.raises(ValueError):
        service.get_team_statistics(39, 1999, 33)

    with pytest.raises(ValueError):
        service.get_team_statistics(39, 2024, 0)

    with pytest.raises(ValueError):
        service.get_team_statistics(39, 2024, 33, venue=" ")


def test_get_recent_team_form_maps_home_and_away_results():
    client = FakeClient()

    client.get = lambda endpoint, params=None: {
        "response": [
            {
                "fixture": {"status": {"short": "FT"}},
                "teams": {
                    "home": {"id": 33},
                    "away": {"id": 40},
                },
                "goals": {"home": 2, "away": 0},
            },
            {
                "fixture": {"status": {"short": "FT"}},
                "teams": {
                    "home": {"id": 40},
                    "away": {"id": 33},
                },
                "goals": {"home": 1, "away": 1},
            },
            {
                "fixture": {"status": {"short": "FT"}},
                "teams": {
                    "home": {"id": 33},
                    "away": {"id": 50},
                },
                "goals": {"home": 0, "away": 1},
            },
        ]
    }

    service = FootballDataService(client)
    result = service.get_recent_team_form(39, 2024, 33)

    assert result == [
        {"team_goals": 2, "opponent_goals": 0},
        {"team_goals": 1, "opponent_goals": 1},
        {"team_goals": 0, "opponent_goals": 1},
    ]


def test_get_recent_team_form_ignores_unfinished_and_missing_scores():
    client = FakeClient()

    client.get = lambda endpoint, params=None: {
        "response": [
            {
                "fixture": {"status": {"short": "NS"}},
                "teams": {
                    "home": {"id": 33},
                    "away": {"id": 40},
                },
                "goals": {"home": None, "away": None},
            },
            {
                "fixture": {"status": {"short": "FT"}},
                "teams": {
                    "home": {"id": 33},
                    "away": {"id": 40},
                },
                "goals": {"home": None, "away": 1},
            },
            {
                "fixture": {"status": {"short": "FT"}},
                "teams": {
                    "home": {"id": 33},
                    "away": {"id": 40},
                },
                "goals": {"home": 2, "away": 1},
            },
        ]
    }

    service = FootballDataService(client)
    result = service.get_recent_team_form(39, 2024, 33)

    assert result == [
        {"team_goals": 2, "opponent_goals": 1},
    ]


def test_get_recent_team_form_rejects_invalid_team_id():
    service = FootballDataService(FakeClient())

    with pytest.raises(ValueError):
        service.get_recent_team_form(39, 2024, 0)


def test_get_completed_fixture_ids_filters_and_sorts():
    class HistoryClient:
        def get(self, endpoint, params=None):
            assert endpoint == "fixtures"
            return {
                "response": [
                    {
                        "fixture": {
                            "id": 100,
                            "date": "2024-05-01",
                            "status": {"short": "FT"},
                        },
                        "teams": {
                            "home": {"id": 33},
                            "away": {"id": 44},
                        },
                    },
                    {
                        "fixture": {
                            "id": 101,
                            "date": "2024-05-10",
                            "status": {"short": "NS"},
                        },
                        "teams": {
                            "home": {"id": 33},
                            "away": {"id": 55},
                        },
                    },
                    {
                        "fixture": {
                            "id": 102,
                            "date": "2024-05-08",
                            "status": {"short": "FT"},
                        },
                        "teams": {
                            "home": {"id": 66},
                            "away": {"id": 33},
                        },
                    },
                    {
                        "fixture": {
                            "id": 103,
                            "date": "2024-05-12",
                            "status": {"short": "FT"},
                        },
                        "teams": {
                            "home": {"id": 77},
                            "away": {"id": 88},
                        },
                    },
                ]
            }

    service = FootballDataService(HistoryClient())

    result = service.get_completed_fixture_ids(
        league_id=39,
        season=2024,
        team_id=33,
        last=10,
    )

    assert result == [
        {"fixture_id": 102, "date": "2024-05-08"},
        {"fixture_id": 100, "date": "2024-05-01"},
    ]


def test_get_completed_fixture_ids_respects_limit():
    class HistoryClient:
        def get(self, endpoint, params=None):
            return {
                "response": [
                    {
                        "fixture": {
                            "id": fixture_id,
                            "date": f"2024-05-{day:02d}",
                            "status": {"short": "FT"},
                        },
                        "teams": {
                            "home": {"id": 33},
                            "away": {"id": 44},
                        },
                    }
                    for fixture_id, day in [(100, 1), (101, 5), (102, 10)]
                ]
            }

    service = FootballDataService(HistoryClient())

    result = service.get_completed_fixture_ids(39, 2024, 33, last=2)

    assert [item["fixture_id"] for item in result] == [102, 101]


@pytest.mark.parametrize(
    "fixture_id",
    [True, False, 1.5, "123", 0, -1, None],
)
@pytest.mark.parametrize(
    "method_name",
    [
        "get_fixture_statistics",
        "get_fixture_lineups",
        "get_fixture_players",
    ],
)
def test_fixture_methods_reject_non_integer_or_invalid_ids(
    fixture_id, method_name
):
    service = FootballDataService(FakeClient())

    with pytest.raises(ValueError):
        getattr(service, method_name)(fixture_id)
