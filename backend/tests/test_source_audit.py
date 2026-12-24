import pytest

from app.services.source_audit import audit_catalog


def test_real_catalog_entries_are_counted_by_provider():
    catalog = {
        "sources": [
            {"name": "Football-Data.co.uk", "status": "available", "records": 38},
            {"name": "open-matchday", "status": "available", "records": 150},
            {"name": "openfootball", "status": "available", "records": 317},
            {"name": "StatsBomb Open Data", "status": "available", "records": 80},
            {"name": "FBref", "status": "not_enabled", "records": 0},
            {"name": "Understat", "status": "not_enabled", "records": 0},
            {"name": "API-Football", "status": "existing_integration", "records": None},
        ],
        "competitions": (
            [{"provider": "Football-Data.co.uk"} for _ in range(38)]
            + [{"provider": "open-matchday"} for _ in range(150)]
            + [{"provider": "openfootball"} for _ in range(317)]
            + [{"provider": "StatsBomb Open Data"} for _ in range(80)]
        ),
        "competition_count": 585,
    }

    result = audit_catalog(catalog)
    by_name = {item["name"]: item for item in result["sources"]}

    assert result["catalog_entries_total"] == 585
    assert result["catalog_entries_observed_total"] == 585
    assert result["catalog_entries_unattributed"] == 0

    assert by_name["Football-Data.co.uk"]["catalog_entries"] == 38
    assert by_name["open-matchday"]["catalog_entries"] == 150
    assert by_name["openfootball"]["catalog_entries"] == 317
    assert by_name["StatsBomb Open Data"]["catalog_entries"] == 80


def test_catalog_entries_are_not_counted_as_matches():
    catalog = {
        "sources": [
            {"name": "openfootball", "status": "available", "records": 2}
        ],
        "competitions": [
            {"provider": "openfootball", "name": "Liga A"},
            {"provider": "openfootball", "name": "Liga B"},
        ],
    }

    result = audit_catalog(catalog)
    source = next(
        item for item in result["sources"]
        if item["name"] == "openfootball"
    )

    assert source["catalog_state"] == "repository_index"
    assert source["catalog_entries"] == 2
    assert source["matches_downloaded"] is None
    assert source["matches_validated"] is None
    assert source["measurement_status"] == "not_measured"


def test_legacy_nested_catalog_is_supported():
    catalog = {
        "sources": [
            {
                "name": "openfootball",
                "status": "available",
                "competitions": [{"name": "Liga A"}, {"name": "Liga B"}],
            }
        ]
    }

    result = audit_catalog(catalog)
    source = next(
        item for item in result["sources"]
        if item["name"] == "openfootball"
    )

    assert source["catalog_entries"] == 2


def test_football_data_is_never_bulk_downloaded():
    catalog = {
        "sources": [
            {
                "name": "Football-Data.co.uk",
                "status": "available",
                "records": 38,
            }
        ],
        "competitions": [
            {"provider": "Football-Data.co.uk", "name": "Liga"}
        ],
    }

    result = audit_catalog(catalog)
    source = next(
        item for item in result["sources"]
        if item["name"] == "Football-Data.co.uk"
    )

    assert source["catalog_state"] == "static_catalog"
    assert source["download_policy"] == "manual_limited"
    assert source["automatic_bulk_download"] is False


def test_fbref_and_understat_remain_disabled():
    result = audit_catalog({"sources": [], "competitions": []})
    by_name = {item["name"]: item for item in result["sources"]}

    assert by_name["FBref"]["catalog_state"] == "not_enabled"
    assert by_name["Understat"]["catalog_state"] == "not_enabled"
    assert by_name["FBref"]["prediction_eligible"] is False
    assert by_name["Understat"]["prediction_eligible"] is False


def test_api_football_is_preserved_as_existing_integration():
    result = audit_catalog({"sources": [], "competitions": []})
    source = next(
        item for item in result["sources"]
        if item["name"] == "API-Football"
    )

    assert source["catalog_state"] == "existing_integration"
    assert source["prediction_integration_status"] == "existing_integration"
    assert source["eligibility_status"] == "existing_integration_not_assessed"


def test_unknown_provider_is_reported_without_being_attributed():
    result = audit_catalog({
        "sources": [],
        "competitions": [{"provider": "unknown-provider"}],
    })

    assert result["catalog_entries_total"] == 0
    assert result["catalog_entries_unattributed"] == 1
    assert result["catalog_entries_observed_total"] == 1


def test_invalid_catalog_is_rejected():
    with pytest.raises(TypeError):
        audit_catalog([])

    with pytest.raises(ValueError):
        audit_catalog({"sources": None})

    with pytest.raises(ValueError):
        audit_catalog({"sources": [], "competitions": None})


def test_catalog_totals_do_not_claim_match_coverage():
    result = audit_catalog({
        "sources": [
            {
                "name": "StatsBomb Open Data",
                "status": "available",
                "records": 1,
            }
        ],
        "competitions": [
            {"provider": "StatsBomb Open Data", "name": "Competition"}
        ],
    })

    assert result["catalog_entries_total"] == 1
    assert result["matches_downloaded_total"] is None
    assert result["matches_validated_total"] is None
    assert result["prediction_integration"] is False
    assert result["new_sources_prediction_integration"] is False
