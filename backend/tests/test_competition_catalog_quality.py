from types import SimpleNamespace

from app.services import competition_catalog as catalog


def test_statsbomb_uses_flat_original_fields(monkeypatch):
    records = [
        {
            "competition_id": 11,
            "season_id": 90,
            "country_name": "Spain",
            "competition_name": "La Liga",
            "season_name": "2020/2021",
            "competition_gender": "male",
            "competition_youth": False,
            "competition_international": False,
        },
        {
            "competition_id": None,
            "season_id": 90,
            "country_name": "Spain",
            "competition_name": "Invalid",
            "season_name": "2020/2021",
        },
        {
            "competition_id": 12,
            "season_id": 0,
            "country_name": "France",
            "competition_name": "Invalid season",
            "season_name": "2020/2021",
        },
    ]

    monkeypatch.setattr(
        catalog.StatsBombProvider,
        "fetch_competitions",
        lambda self: SimpleNamespace(
            status="available",
            data=records,
            message=None,
        ),
    )

    result = catalog._statsbomb_catalog()

    assert len(result) == 1
    item = result[0]
    assert item["provider_id"] == 11
    assert item["name"] == "La Liga"
    assert item["country"] == "Spain"
    assert item["season"] == "2020/2021"
    assert item["season_id"] == 90
    assert item["competition_gender"] == "male"
    assert "tiros" not in item["data_types"]
    assert item["discovery"] == "catalogo_api_real"


def test_statsbomb_rejects_invalid_response(monkeypatch):
    monkeypatch.setattr(
        catalog.StatsBombProvider,
        "fetch_competitions",
        lambda self: SimpleNamespace(
            status="error",
            data=None,
            message="fallo simulado",
        ),
    )

    import pytest
    with pytest.raises(RuntimeError, match="fallo simulado"):
        catalog._statsbomb_catalog()


def test_openfootball_extracts_country_after_world_region(monkeypatch):
    def fake_tree(owner, repo):
        if repo == "world":
            return [
                "north-america/mexico/2024-25_mx1.txt",
                "africa/2024-25_africa.txt",
                "asia/japan/2024-25_jp1.txt",
            ]
        if repo == "europe":
            return ["portugal/2024-25_pt1.txt"]
        return ["argentina/2024-25_ar1.txt"]

    monkeypatch.setattr(catalog, "_github_tree", fake_tree)

    result = catalog._openfootball_catalog()
    by_path = {item["provider_id"]: item for item in result}

    assert by_path[
        "north-america/mexico/2024-25_mx1.txt"
    ]["country"] == "mexico"

    assert by_path[
        "asia/japan/2024-25_jp1.txt"
    ]["country"] == "japan"

    assert by_path[
        "portugal/2024-25_pt1.txt"
    ]["country"] == "portugal"

    assert by_path[
        "argentina/2024-25_ar1.txt"
    ]["country"] == "argentina"

    # No se debe presentar una región como si fuera un país.
    assert by_path[
        "africa/2024-25_africa.txt"
    ]["country"] is None


def test_open_matchday_preserves_file_types_per_season(monkeypatch):
    monkeypatch.setattr(
        catalog,
        "_github_tree",
        lambda owner, repo: [
            "data/MEX_1_liga-mx/results_2627.csv",
            "data/MEX_1_liga-mx/fixtures_2627.csv",
            "data/MEX_1_liga-mx/results_2526.csv",
            "data/ARG_1_liga-profesional/fixtures_2627.csv",
            "data/UNK_1_league/results_2627.csv",
        ],
    )

    result = catalog._open_matchday_catalog()
    by_id = {item["provider_id"]: item for item in result}

    mexico = by_id["MEX_1_liga-mx"]
    assert mexico["country"] == "México"
    assert mexico["country_code"] == "MEX"
    assert mexico["seasons"] == ["2526", "2627"]

    seasons = {
        item["season"]: item["data_types"]
        for item in mexico["season_files"]
    }
    assert seasons["2526"] == ["results"]
    assert seasons["2627"] == ["results", "fixtures"]
    assert mexico["data_types"] == ["resultados", "calendarios"]

    argentina = by_id["ARG_1_liga-profesional"]
    assert argentina["country"] == "Argentina"
    assert argentina["data_types"] == ["calendarios"]

    unknown = by_id["UNK_1_league"]
    assert unknown["country"] is None
    assert unknown["country_code"] == "UNK"
    assert unknown["data_types"] == ["resultados"]


def test_open_matchday_ignores_unrelated_files(monkeypatch):
    monkeypatch.setattr(
        catalog,
        "_github_tree",
        lambda owner, repo: [
            "README.md",
            "data/MEX_1_liga-mx/results_2627.csv",
            "data/MEX_1_liga-mx/notes.txt",
            "data/MEX_1_liga-mx/fixtures_invalid.csv",
        ],
    )

    result = catalog._open_matchday_catalog()

    assert len(result) == 1
    assert result[0]["seasons"] == ["2627"]
    assert result[0]["data_types"] == ["resultados"]
