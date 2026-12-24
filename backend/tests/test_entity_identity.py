from app.services.entity_identity import (
    canonical_team_key,
    normalize_entity_name,
    resolve_team_identity,
    team_names_match,
)


def test_normalization_ignores_accents_case_and_punctuation():
    assert normalize_entity_name("  Atlético-México ") == "atleticomexico"


def test_guadalajara_verified_alias_matches_across_providers():
    api = resolve_team_identity("Guadalajara Chivas", "api-football")
    public = resolve_team_identity("Deportivo Guadalajara", "openfootball")

    assert api is not None
    assert public is not None
    assert api["canonical_id"] == "api-football:team:2278"
    assert api["canonical_id"] == public["canonical_id"]
    assert team_names_match(
        "Guadalajara Chivas",
        "api-football",
        "Deportivo Guadalajara",
        "openfootball",
    )


def test_cruz_azul_matches_across_providers():
    assert team_names_match(
        "Cruz Azul",
        "api-football",
        "Cruz Azul",
        "openfootball",
    )


def test_unknown_names_are_not_assigned_a_canonical_identity():
    assert resolve_team_identity("Club Desconocido", "openfootball") is None


def test_alias_does_not_leak_to_an_unverified_provider():
    assert resolve_team_identity(
        "Deportivo Guadalajara", "api-football"
    ) is None
    assert canonical_team_key(
        "Deportivo Guadalajara", "api-football"
    ) != canonical_team_key(
        "Guadalajara Chivas", "api-football"
    )


def test_unresolved_names_only_match_by_exact_normalized_name():
    assert team_names_match(
        "Equipo Desconocido",
        "openfootball",
        " equipo-desconocido ",
        "api-football",
    )
    assert not team_names_match(
        "Atlas Guadalajara",
        "openfootball",
        "Deportivo Guadalajara",
        "openfootball",
    )

def test_all_liga_mx_openfootball_aliases_are_verified():
    teams = [
        ("Atlas Guadalajara", "Atlas", 2283),
        ("Atlético San Luis", "Atletico San Luis", 2314),
        ("CF América", "Club America", 2287),
        ("CF Monterrey", "Monterrey", 2282),
        ("CF Pachuca", "CF Pachuca", 2292),
        ("Club León", "Leon", 2289),
        ("Club Necaxa", "Necaxa", 2288),
        ("Club Tijuana", "Club Tijuana", 2280),
        ("Cruz Azul", "Cruz Azul", 2295),
        ("Deportivo Guadalajara", "Guadalajara Chivas", 2278),
        ("Deportivo Toluca", "Toluca", 2281),
        ("FC Juárez", "FC Juarez", 2298),
        ("Gallos Blancos", "Club Queretaro", 2290),
        ("Mazatlán FC", "Mazatlán", 14002),
        ("Puebla FC", "Puebla", 2291),
        ("Pumas UNAM", "U.N.A.M. - Pumas", 2286),
        ("Santos Laguna", "Santos Laguna", 2285),
        ("UANL Tigres", "Tigres UANL", 2279),
    ]

    assert len(teams) == 18

    for openfootball_name, api_name, team_id in teams:
        expected = f"api-football:team:{team_id}"

        assert canonical_team_key(
            openfootball_name, "openfootball"
        ) == expected

        assert canonical_team_key(
            api_name, "api-football"
        ) == expected

        assert team_names_match(
            openfootball_name,
            "openfootball",
            api_name,
            "api-football",
        )
