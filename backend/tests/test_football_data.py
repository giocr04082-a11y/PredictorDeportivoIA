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


def test_get_referee_fixture_ids_filters_and_sorts():
    client = FakeClient()
    client.get = lambda endpoint, params=None: {
        "response": [
            {
                "fixture": {
                    "id": 10,
                    "date": "2024-05-01T18:00:00+00:00",
                    "status": {"short": "FT"},
                    "referee": " Referee A ",
                }
            },
            {
                "fixture": {
                    "id": 11,
                    "date": "2024-05-08T18:00:00+00:00",
                    "status": {"short": "FT"},
                    "referee": "referee a",
                }
            },
            {
                "fixture": {
                    "id": 12,
                    "date": "2024-05-10T18:00:00+00:00",
                    "status": {"short": "FT"},
                    "referee": "Referee A",
                }
            },
            {
                "fixture": {
                    "id": 13,
                    "date": "2024-05-07T18:00:00+00:00",
                    "status": {"short": "NS"},
                    "referee": "Referee A",
                }
            },
            {
                "fixture": {
                    "id": 14,
                    "date": "2024-05-06T18:00:00+00:00",
                    "status": {"short": "FT"},
                    "referee": "Referee B",
                }
            },
        ],
        "results": 5,
        "paging": {"current": 1, "total": 1},
    }

    service = FootballDataService(client)
    result = service.get_referee_fixture_ids(
        league_id=39,
        season=2024,
        referee="REFEREE A",
        before_date="2024-05-10",
        max_matches=20,
    )

    assert [item["fixture_id"] for item in result] == [11, 10]
    assert all(item["referee"].strip().casefold() == "referee a" for item in result)


@pytest.mark.parametrize(
    "referee, before_date, max_matches",
    [
        (" ", "2024-05-10", 20),
        ("Referee A", "fecha-invalida", 20),
        ("Referee A", "2024-05-10", 0),
        ("Referee A", "2024-05-10", 100),
        ("Referee A", "2024-05-10", True),
    ],
)
def test_get_referee_fixture_ids_rejects_invalid_values(
    referee, before_date, max_matches
):
    service = FootballDataService(FakeClient())

    with pytest.raises(ValueError):
        service.get_referee_fixture_ids(
            39, 2024, referee, before_date, max_matches
        )


def test_get_fixture_details():
    client = FakeClient()
    service = FootballDataService(client)

    service.get_fixture_details(123)

    assert client.endpoint == "fixtures"
    assert client.params == {"id": 123}


@pytest.mark.parametrize(
    "fixture_id",
    [0, -1, True, False, 1.5, "123"],
)
def test_get_fixture_details_rejects_invalid_ids(fixture_id):
    service = FootballDataService(FakeClient())

    with pytest.raises(ValueError):
        service.get_fixture_details(fixture_id)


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
                            "referee": "Árbitro A",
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
                            "referee": "Árbitro B",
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
        {
            "fixture_id": 102,
            "date": "2024-05-08",
            "home_team_id": 66,
            "away_team_id": 33,
            "referee": "Árbitro B",
        },
        {
            "fixture_id": 100,
            "date": "2024-05-01",
            "home_team_id": 33,
            "away_team_id": 44,
            "referee": "Árbitro A",
        },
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


def test_get_countries():
    client = FakeClient()
    service = FootballDataService(client)

    service.get_countries()

    assert client.endpoint == "countries"
    assert client.params == {}


def test_get_countries_with_name():
    client = FakeClient()
    service = FootballDataService(client)

    service.get_countries(" Mexico ")

    assert client.params == {"name": "Mexico"}


def test_get_leagues_with_filters():
    client = FakeClient()
    service = FootballDataService(client)

    service.get_leagues(country="Mexico", season=2024)

    assert client.endpoint == "leagues"
    assert client.params == {"country": "Mexico", "season": 2024}


def test_get_available_seasons():
    client = FakeClient()
    service = FootballDataService(client)

    service.get_available_seasons()

    assert client.endpoint == "leagues/seasons"
    assert client.params == {}


def test_get_teams():
    client = FakeClient()
    service = FootballDataService(client)

    service.get_teams(39, 2024)

    assert client.endpoint == "teams"
    assert client.params == {"league": 39, "season": 2024}


def test_get_standings():
    client = FakeClient()
    service = FootballDataService(client)

    service.get_standings(39, 2024)

    assert client.endpoint == "standings"
    assert client.params == {"league": 39, "season": 2024}


def test_get_matches_by_date():
    client = FakeClient()
    service = FootballDataService(client)

    service.get_matches(date="2024-05-19")

    assert client.endpoint == "fixtures"
    assert client.params == {"date": "2024-05-19"}


def test_get_matches_with_filters():
    client = FakeClient()
    service = FootballDataService(client)

    service.get_matches(
        date="2024-05-19",
        league_id=39,
        season=2024,
        team_id=33,
        status="NS",
    )

    assert client.params == {
        "date": "2024-05-19",
        "league": 39,
        "season": 2024,
        "team": 33,
        "status": "NS",
    }


@pytest.mark.parametrize(
    "kwargs",
    [
        {"date": "19-05-2024"},
        {"date": "2024-13-40"},
        {"league_id": 39},
        {"season": 2024},
        {"team_id": 0},
        {},
    ],
)
def test_get_matches_rejects_invalid_filters(kwargs):
    service = FootballDataService(FakeClient())

    with pytest.raises(ValueError):
        service.get_matches(**kwargs)


def test_catalog_methods_reject_invalid_ids_and_seasons():
    service = FootballDataService(FakeClient())

    with pytest.raises(ValueError):
        service.get_teams(0, 2024)

    with pytest.raises(ValueError):
        service.get_teams(39, 1999)

    with pytest.raises(ValueError):
        service.get_standings(39, 1999)

    with pytest.raises(ValueError):
        service.get_leagues(season=1999)

def test_get_recent_team_form_filters_before_applying_limit():
    class RecentHistoryClient:
        def get(self, endpoint, params=None):
            assert endpoint == "fixtures"
            assert params.get("last") == 2
            assert params.get("status") == "FT-AET-PEN"
            return {
                "response": [
                    {
                        "fixture": {
                            "id": 1, "date": "2024-05-01",
                            "status": {"short": "FT"},
                        },
                        "teams": {"home": {"id": 33}, "away": {"id": 44}},
                        "goals": {"home": 1, "away": 0},
                    },
                    {
                        "fixture": {
                            "id": 2, "date": "2024-05-02",
                            "status": {"short": "NS"},
                        },
                        "teams": {"home": {"id": 33}, "away": {"id": 44}},
                        "goals": {"home": None, "away": None},
                    },
                    {
                        "fixture": {
                            "id": 3, "date": "2024-05-03",
                            "status": {"short": "FT"},
                        },
                        "teams": {"home": {"id": 33}, "away": {"id": 44}},
                        "goals": {"home": 2, "away": 1},
                    },
                    {
                        "fixture": {
                            "id": 4, "date": "2024-05-04",
                            "status": {"short": "FT"},
                        },
                        "teams": {"home": {"id": 33}, "away": {"id": 44}},
                        "goals": {"home": 0, "away": 0},
                    },
                ]
            }

    service = FootballDataService(RecentHistoryClient())
    assert service.get_recent_team_form(39, 2024, 33, last=2) == [
        {"team_goals": 2, "opponent_goals": 1},
        {"team_goals": 0, "opponent_goals": 0},
    ]


def test_get_completed_fixture_ids_filters_before_applying_limit():
    class CompletedHistoryClient:
        def get(self, endpoint, params=None):
            assert endpoint == "fixtures"
            assert params.get("last") == 2
            assert params.get("status") == "FT-AET-PEN"
            return {
                "response": [
                    {
                        "fixture": {
                            "id": 100, "date": "2024-05-01",
                            "status": {"short": "FT"},
                        },
                        "teams": {"home": {"id": 33}, "away": {"id": 44}},
                    },
                    {
                        "fixture": {
                            "id": 101, "date": "2024-05-10",
                            "status": {"short": "NS"},
                        },
                        "teams": {"home": {"id": 33}, "away": {"id": 55}},
                    },
                    {
                        "fixture": {
                            "id": 102, "date": "2024-05-08",
                            "status": {"short": "FT"},
                        },
                        "teams": {"home": {"id": 66}, "away": {"id": 33}},
                    },
                    {
                        "fixture": {
                            "id": 103, "date": "2024-05-12",
                            "status": {"short": "FT"},
                        },
                        "teams": {"home": {"id": 33}, "away": {"id": 77}},
                    },
                ]
            }

    service = FootballDataService(CompletedHistoryClient())
    result = service.get_completed_fixture_ids(39, 2024, 33, last=2)
    assert result == [
        {
            "fixture_id": 103,
            "date": "2024-05-12",
            "home_team_id": 33,
            "away_team_id": 77,
            "referee": None,
        },
        {
            "fixture_id": 102,
            "date": "2024-05-08",
            "home_team_id": 66,
            "away_team_id": 33,
            "referee": None,
        },
    ]


def test_get_referee_fixture_ids_reads_all_verified_pages():
    client = FakeClient()
    calls = []

    def paged_get(endpoint, params=None):
        calls.append(dict(params or {}))
        page = (params or {}).get("page", 1)
        return {
            "response": [{
                "fixture": {
                    "id": 100 + page,
                    "date": f"2024-05-0{page}T18:00:00+00:00",
                    "status": {"short": "FT"},
                    "referee": "Referee A",
                }
            }],
            "results": 1,
            "paging": {"current": page, "total": 2},
        }

    client.get = paged_get
    result = FootballDataService(client).get_referee_fixture_ids(
        39, 2024, "Referee A", "2024-05-10", 20
    )

    assert [item["fixture_id"] for item in result] == [102, 101]
    assert [call["page"] for call in calls] == [1, 2]


def test_get_referee_fixture_ids_rejects_seasons_over_page_limit():
    client = FakeClient()
    calls = []

    def paged_get(endpoint, params=None):
        calls.append(dict(params or {}))
        page = (params or {}).get("page", 1)
        return {
            "response": [{"fixture": {"id": 100 + page}}],
            "results": 1,
            "paging": {"current": page, "total": 21},
        }

    client.get = paged_get
    result = FootballDataService(client).get_referee_fixture_ids(
        39, 2024, "Referee A", "2024-05-10", 20
    )

    assert result is None
    assert [call["page"] for call in calls] == [1]


def test_get_referee_fixture_ids_rejects_unverifiable_pagination():
    client = FakeClient()
    client.get = lambda endpoint, params=None: {"response": []}

    result = FootballDataService(client).get_referee_fixture_ids(
        39, 2024, "Referee A", "2024-05-10", 20
    )

    assert result is None


def test_recent_team_form_sorts_dates_and_removes_duplicate_ids():
    from unittest.mock import Mock
    from app.services.football_data import FootballDataService

    service = FootballDataService.__new__(FootballDataService)
    service.get_fixtures = Mock(return_value=[
        {"fixture": {"id": 2, "date": "2025-01-02T00:00:00Z", "status": {"short": "FT"}}, "teams": {"home": {"id": 10}, "away": {"id": 20}}, "goals": {"home": 2, "away": 1}},
        {"fixture": {"id": 1, "date": "2025-01-01T00:00:00Z", "status": {"short": "FT"}}, "teams": {"home": {"id": 10}, "away": {"id": 20}}, "goals": {"home": 0, "away": 1}},
        {"fixture": {"id": 2, "date": "2025-01-02T00:00:00Z", "status": {"short": "FT"}}, "teams": {"home": {"id": 10}, "away": {"id": 20}}, "goals": {"home": 2, "away": 1}},
    ])
    assert service.get_recent_team_form(1, 2025, 10) == [
        {"team_goals": 0, "opponent_goals": 1},
        {"team_goals": 2, "opponent_goals": 1},
    ]


def test_recent_team_form_ignores_undated_matches_when_dates_exist():
    from unittest.mock import Mock
    from app.services.football_data import FootballDataService

    service = FootballDataService.__new__(FootballDataService)
    service.get_fixtures = Mock(return_value=[
        {"fixture": {"id": 1, "status": {"short": "FT"}}, "teams": {"home": {"id": 10}, "away": {"id": 20}}, "goals": {"home": 9, "away": 0}},
        {"fixture": {"id": 2, "date": "2025-01-01T00:00:00Z", "status": {"short": "FT"}}, "teams": {"home": {"id": 10}, "away": {"id": 20}}, "goals": {"home": 1, "away": 0}},
    ])
    assert service.get_recent_team_form(1, 2025, 10) == [
        {"team_goals": 1, "opponent_goals": 0}
    ]


def test_recent_team_form_invalid_duplicate_does_not_block_valid_record():
    from unittest.mock import Mock
    from app.services.football_data import FootballDataService

    service = FootballDataService.__new__(FootballDataService)
    service.get_fixtures = Mock(return_value=[
        {"fixture": {"id": 5, "date": "2025-01-01T00:00:00Z", "status": {"short": "FT"}}, "teams": {"home": {"id": 10}, "away": {"id": 20}}, "goals": {"home": None, "away": 1}},
        {"fixture": {"id": 5, "date": "2025-01-01T00:00:00Z", "status": {"short": "FT"}}, "teams": {"home": {"id": 10}, "away": {"id": 20}}, "goals": {"home": 2, "away": 1}},
    ])
    assert service.get_recent_team_form(1, 2025, 10) == [
        {"team_goals": 2, "opponent_goals": 1}
    ]
