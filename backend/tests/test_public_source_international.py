import app.services.public_sources as sources
from app.services.public_sources import (
    OpenFootballProvider,
    OpenMatchdayProvider,
)


def test_openmatchday_accepts_catalog_folder_and_preserves_metadata(monkeypatch):
    csv = (
        "date,home,away,home_goals,away_goals\n"
        "2026-08-01,Team A,Team B,2,1\n"
    )
    captured = {}

    def fake_get_text(url):
        captured["url"] = url
        return csv

    monkeypatch.setattr(sources, "_get_text", fake_get_text)

    result = OpenMatchdayProvider().fetch(
        competition="ARG_1_liga-profesional",
        season="2627",
        kind="results",
        competition_name="Liga Profesional",
        country="Argentina",
    )

    assert result.status == "available"
    assert result.records == 1
    assert captured["url"].endswith(
        "/ARG_1_liga-profesional/results_2627.csv"
    )
    match = result.data[0]
    assert match["source_competition"] == "Liga Profesional"
    assert match["source_competition_id"] == "ARG_1_liga-profesional"
    assert match["source_country"] == "Argentina"


def test_openmatchday_rejects_path_traversal():
    result = OpenMatchdayProvider().fetch(
        competition="../ARG_1_liga-profesional",
        season="2627",
    )
    assert result.status == "invalid_competition"


def test_openmatchday_keeps_legacy_liga_mx_alias(monkeypatch):
    csv = (
        "date,home,away,home_goals,away_goals\n"
        "2026-08-01,Cruz Azul,Tigres,1,0\n"
    )
    monkeypatch.setattr(sources, "_get_text", lambda url: csv)

    result = OpenMatchdayProvider().fetch(
        competition="liga_mx",
        season="2627",
    )

    assert result.status == "available"
    assert result.data[0]["source_competition"] == "Liga MX"
    assert result.data[0]["source_country"] == "Mexico"


def test_openfootball_fetches_international_catalog_path(monkeypatch):
    content = """
▪ Matchday 1
  Fri Jul 5 2024
    Team A v Team B 2-1
"""
    captured = {}

    def fake_get_text(url):
        captured["url"] = url
        return content

    monkeypatch.setattr(sources, "_get_text", fake_get_text)

    result = OpenFootballProvider().fetch(
        season_file="portugal/2024-25_pt1.txt",
        repository="europe",
        competition_name="Primeira Liga",
        country="Portugal",
    )

    assert result.status == "available"
    assert captured["url"] == (
        "https://raw.githubusercontent.com/"
        "openfootball/europe/master/portugal/2024-25_pt1.txt"
    )
    match = result.data[0]
    assert match["source_competition"] == "Primeira Liga"
    assert match["source_country"] == "Portugal"
    assert match["source_season"] == "2024-25"
    assert match["home_goals"] == 2
    assert match["away_goals"] == 1


def test_openfootball_international_does_not_invent_competition(monkeypatch):
    content = """
▪ Matchday 1
  Fri Jul 5 2024
    Team A v Team B
"""
    monkeypatch.setattr(sources, "_get_text", lambda url: content)

    result = OpenFootballProvider().fetch(
        season_file="portugal/2024-25_pt1.txt",
        repository="europe",
    )

    assert result.status == "available"
    assert result.data[0]["source_competition"] is None
    assert result.data[0]["source_country"] is None


def test_openfootball_rejects_path_traversal():
    result = OpenFootballProvider().fetch(
        season_file="../2024-25_pt1.txt",
        repository="europe",
    )
    assert result.status == "invalid_file"


def test_openfootball_rejects_unknown_repository():
    result = OpenFootballProvider().fetch(
        season_file="portugal/2024-25_pt1.txt",
        repository="unknown",
    )
    assert result.status == "invalid_repository"


def test_openfootball_legacy_mexico_url_and_metadata(monkeypatch):
    content = """
▪ Matchday 1
  Fri Jul 5 2024
    Puebla FC v Santos Laguna 1-0
"""
    captured = {}

    def fake_get_text(url):
        captured["url"] = url
        return content

    monkeypatch.setattr(sources, "_get_text", fake_get_text)

    result = OpenFootballProvider().fetch()

    assert result.status == "available"
    assert captured["url"].endswith(
        "/world/master/north-america/mexico/2024-25_mx1.txt"
    )
    assert result.data[0]["source_competition"] == "Liga MX"
    assert result.data[0]["source_country"] == "Mexico"
