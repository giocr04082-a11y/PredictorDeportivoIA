from app.services.public_sources import deduplicate_matches


def make_match(
    provider="open-matchday",
    date="2026-07-21",
    competition="liga_mx",
    season="2627",
    home="Cruz Azul",
    away="Tigres",
    home_goals=2,
    away_goals=1,
    statistics=None,
):
    return {
        "provider": provider,
        "date": date,
        "source_competition": competition,
        "source_season": season,
        "home_team": home,
        "away_team": away,
        "home_goals": home_goals,
        "away_goals": away_goals,
        "statistics": statistics or {},
    }


def test_matches_from_different_providers_are_grouped():
    first = make_match()
    second = make_match(
        provider="football-data",
        competition="Liga MX",
        season="2026/2027",
    )

    result = deduplicate_matches([first, second])

    assert len(result) == 1
    assert result[0]["status"] == "matched"
    assert result[0]["observation_count"] == 2
    assert result[0]["provider_count"] == 2
    assert result[0]["providers"] == [
        "football-data",
        "open-matchday",
    ]


def test_different_scores_are_reported_as_conflict():
    first = make_match(home_goals=2, away_goals=1)
    second = make_match(
        provider="football-data",
        competition="Liga MX",
        season="2026/2027",
        home_goals=3,
        away_goals=1,
    )

    result = deduplicate_matches([first, second])

    assert len(result) == 1
    assert result[0]["status"] == "conflict"
    assert result[0]["score"] is None
    assert result[0]["scores"] == [[2, 1], [3, 1]]


def test_statistics_are_preserved_separately_by_observation():
    first = make_match(
        statistics={"home_shots": 12}
    )
    second = make_match(
        provider="football-data",
        competition="Liga MX",
        season="2026/2027",
        statistics={"home_shots": 14},
    )

    result = deduplicate_matches([first, second])

    assert len(result) == 1
    observations = result[0]["observations"]

    assert observations[0]["statistics"]["home_shots"] == 12
    assert observations[1]["statistics"]["home_shots"] == 14


def test_missing_season_does_not_create_false_match():
    first = make_match(season=None)
    second = make_match(
        provider="football-data",
        competition="Liga MX",
        season="2026/2027",
    )

    result = deduplicate_matches([first, second])

    assert len(result) == 2
    assert result[0]["status"] == "unidentifiable"
    assert result[1]["status"] == "unique"


def test_invalid_date_does_not_create_identity():
    first = make_match(date="fecha desconocida")
    second = make_match(date="2026-07-21")

    result = deduplicate_matches([first, second])

    assert len(result) == 2
    assert result[0]["status"] == "unidentifiable"
    assert result[1]["status"] == "unique"


def test_different_home_away_order_is_not_merged():
    first = make_match(home="Cruz Azul", away="Tigres")
    second = make_match(
        provider="football-data",
        competition="Liga MX",
        season="2026/2027",
        home="Tigres",
        away="Cruz Azul",
    )

    result = deduplicate_matches([first, second])

    assert len(result) == 2


def test_text_accents_and_spacing_are_normalized():
    first = make_match(home=" Atlético   San Luis ")
    second = make_match(
        provider="football-data",
        competition="Liga MX",
        season="2026/2027",
        home="Atletico San Luis",
    )

    result = deduplicate_matches([first, second])

    assert len(result) == 1
    assert result[0]["status"] == "matched"


def test_single_match_is_unique():
    result = deduplicate_matches([make_match()])

    assert len(result) == 1
    assert result[0]["status"] == "unique"
    assert result[0]["observation_count"] == 1


def test_zero_goals_are_valid_and_not_treated_as_missing():
    result = deduplicate_matches([
        make_match(home_goals=0, away_goals=0)
    ])

    assert result[0]["score"] == {"home": 0, "away": 0}


def test_original_input_is_not_modified():
    original = make_match()
    snapshot = dict(original)

    deduplicate_matches([original])

    assert original == snapshot


def test_invalid_date_is_not_verified_by_normalizer():
    from app.services.public_sources import normalize_match

    result = normalize_match({
        "Date": "fecha desconocida",
        "HomeTeam": "Cruz Azul",
        "AwayTeam": "Tigres",
        "FTHG": 1,
        "FTAG": 0,
    }, "football-data")

    assert result is not None
    assert result["date"] is None
    assert "date" not in result["verified_fields"]


def test_timezone_timestamp_is_not_used_as_match_date():
    match = make_match(date="2026-07-21T00:30:00-05:00")
    result = deduplicate_matches([match])

    assert result[0]["status"] == "unidentifiable"


def test_different_rounds_are_not_merged():
    first = make_match()
    first["source_round"] = "Jornada 1"

    second = make_match(provider="football-data")
    second["source_round"] = "Jornada 2"

    result = deduplicate_matches([first, second])

    assert len(result) == 2
    assert all(item["status"] == "unique" for item in result)


def test_repeated_observations_from_same_provider_are_duplicates():
    first = make_match()
    second = make_match()

    result = deduplicate_matches([first, second])

    assert len(result) == 1
    assert result[0]["status"] == "duplicate"
    assert result[0]["provider_count"] == 1
    assert result[0]["same_provider_duplicates"] is True


def test_invalid_non_dictionary_observation_is_not_silently_discarded():
    result = deduplicate_matches([make_match(), "registro inválido"])

    assert len(result) == 2
    assert result[1]["status"] == "invalid_observation"


def test_statsbomb_ids_are_not_guessed_as_competition_or_season():
    match = {
        "provider": "statsbomb",
        "date": "2020-10-31",
        "home_team": "Deportivo Alavés",
        "away_team": "Barcelona",
        "home_goals": 1,
        "away_goals": 1,
        "source_competition_id": 11,
        "source_season_id": 90,
    }

    result = deduplicate_matches([match])

    assert result[0]["status"] == "unidentifiable"

def test_missing_round_matches_the_only_known_round():
    first = make_match()
    first["source_round"] = "Jornada 5"

    second = make_match(provider="football-data")
    second["source_round"] = None

    result = deduplicate_matches([first, second])

    assert len(result) == 1
    assert result[0]["status"] == "matched"
    assert result[0]["observation_count"] == 2
    assert result[0]["identity"]["round"] == "jornada 5"


def test_missing_round_is_ambiguous_when_multiple_rounds_exist():
    first = make_match()
    first["source_round"] = "Jornada 5"

    second = make_match(provider="statsbomb")
    second["source_round"] = "Jornada 6"

    third = make_match(provider="football-data")
    third["source_round"] = None

    result = deduplicate_matches([first, second, third])

    assert len(result) == 3
    assert result[0]["status"] == "unique"
    assert result[1]["status"] == "unique"
    assert result[2]["status"] == "ambiguous_round"
    assert len(result[2]["observations"]) == 1


def test_mixed_provider_group_reports_internal_duplicates():
    first = make_match(provider="open-matchday")
    second = make_match(provider="open-matchday")
    third = make_match(provider="football-data")

    result = deduplicate_matches([first, second, third])

    assert len(result) == 1
    assert result[0]["status"] == "matched"
    assert result[0]["provider_count"] == 2
    assert result[0]["observation_count"] == 3
    assert result[0]["same_provider_duplicates"] is True
    assert result[0]["provider_observation_counts"] == {
        "open-matchday": 2,
        "football-data": 1,
    }
    assert result[0]["duplicate_observation_counts"] == {
        "open-matchday": 1,
    }


def test_mixed_provider_group_without_internal_duplicates_is_clean():
    first = make_match(provider="open-matchday")
    second = make_match(provider="football-data")

    result = deduplicate_matches([first, second])

    assert result[0]["status"] == "matched"
    assert result[0]["same_provider_duplicates"] is False
    assert result[0]["duplicate_observation_counts"] == {}
