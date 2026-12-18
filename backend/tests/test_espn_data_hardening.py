from app.services.espn_data import ESPNDataService


def test_count_int_accepts_valid_integer_counts():
    assert ESPNDataService._count_int("12") == 12
    assert ESPNDataService._count_int("12.0") == 12
    assert ESPNDataService._count_int(0) == 0


def test_count_int_rejects_invalid_counts():
    for value in (None, True, False, "", "-1", -1, "2.5", 2.5, "abc"):
        assert ESPNDataService._count_int(value) is None


def test_stat_map_falls_back_to_value_when_display_value_is_empty():
    result = ESPNDataService._stat_map([
        {"name": "totalShots", "displayValue": None, "value": "12"},
        {"name": "woncorners", "displayValue": "", "value": "5"},
    ])
    assert result["total_shots"] == 12
    assert result["corners"] == 5


def test_stat_map_rejects_fractional_and_negative_counts():
    result = ESPNDataService._stat_map([
        {"name": "totalShots", "displayValue": "2.5"},
        {"name": "woncorners", "value": "-3"},
        {"name": "yellowCards", "value": "2"},
        {"name": "redCards", "value": "0"},
        None,
        "invalid",
    ])
    assert "total_shots" not in result
    assert "corners" not in result
    assert result["total_cards"] == 2


def test_stat_map_derives_total_cards_only_with_both_values():
    result = ESPNDataService._stat_map([
        {"name": "yellowCards", "value": "3"},
    ])
    assert result == {"yellow_cards": 3}
