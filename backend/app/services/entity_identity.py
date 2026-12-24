"""
Resolución centralizada y conservadora de identidades deportivas.

Los alias están delimitados por proveedor y competición.
Los nombres originales de cada fuente nunca se reemplazan.
"""

import re
import unicodedata


def normalize_entity_name(value: str) -> str:
    """Normaliza acentos, mayúsculas, espacios y puntuación."""
    if not isinstance(value, str):
        return ""
    value = unicodedata.normalize("NFKD", value)
    value = "".join(
        char for char in value
        if not unicodedata.combining(char)
    )
    return re.sub(r"[^a-z0-9]+", "", value.casefold())


# Solo alias observados y comprobados en los datos del proyecto.
# El ID canónico se basa en el identificador de API-Football.
# Alias observados en los catálogos de Liga MX de ambos proveedores.
# Los IDs canónicos corresponden al catálogo API-Football, temporada 2024.
_TEAM_ALIASES = {
    ("liga_mx", "api-football", "atlas"): "api-football:team:2283",
    ("liga_mx", "openfootball", "atlasguadalajara"): "api-football:team:2283",
    ("liga_mx", "api-football", "atleticosanluis"): "api-football:team:2314",
    ("liga_mx", "openfootball", "atleticosanluis"): "api-football:team:2314",
    ("liga_mx", "api-football", "clubamerica"): "api-football:team:2287",
    ("liga_mx", "openfootball", "cfamerica"): "api-football:team:2287",
    ("liga_mx", "api-football", "monterrey"): "api-football:team:2282",
    ("liga_mx", "openfootball", "cfmonterrey"): "api-football:team:2282",
    ("liga_mx", "api-football", "cfpachuca"): "api-football:team:2292",
    ("liga_mx", "openfootball", "cfpachuca"): "api-football:team:2292",
    ("liga_mx", "api-football", "leon"): "api-football:team:2289",
    ("liga_mx", "openfootball", "clubleon"): "api-football:team:2289",
    ("liga_mx", "api-football", "necaxa"): "api-football:team:2288",
    ("liga_mx", "openfootball", "clubnecaxa"): "api-football:team:2288",
    ("liga_mx", "api-football", "clubtijuana"): "api-football:team:2280",
    ("liga_mx", "openfootball", "clubtijuana"): "api-football:team:2280",
    ("liga_mx", "api-football", "cruzazul"): "api-football:team:2295",
    ("liga_mx", "openfootball", "cruzazul"): "api-football:team:2295",
    ("liga_mx", "api-football", "guadalajarachivas"): "api-football:team:2278",
    ("liga_mx", "openfootball", "deportivoguadalajara"): "api-football:team:2278",
    ("liga_mx", "api-football", "toluca"): "api-football:team:2281",
    ("liga_mx", "openfootball", "deportivotoluca"): "api-football:team:2281",
    ("liga_mx", "api-football", "fcjuarez"): "api-football:team:2298",
    ("liga_mx", "openfootball", "fcjuarez"): "api-football:team:2298",
    ("liga_mx", "api-football", "clubqueretaro"): "api-football:team:2290",
    ("liga_mx", "openfootball", "gallosblancos"): "api-football:team:2290",
    ("liga_mx", "api-football", "mazatlan"): "api-football:team:14002",
    ("liga_mx", "openfootball", "mazatlanfc"): "api-football:team:14002",
    ("liga_mx", "api-football", "puebla"): "api-football:team:2291",
    ("liga_mx", "openfootball", "pueblafc"): "api-football:team:2291",
    ("liga_mx", "api-football", "unampumas"): "api-football:team:2286",
    ("liga_mx", "openfootball", "pumasunam"): "api-football:team:2286",
    ("liga_mx", "api-football", "santoslaguna"): "api-football:team:2285",
    ("liga_mx", "openfootball", "santoslaguna"): "api-football:team:2285",
    ("liga_mx", "api-football", "tigresuanl"): "api-football:team:2279",
    ("liga_mx", "openfootball", "uanltigres"): "api-football:team:2279",
}


def resolve_team_identity(
    name: str,
    provider: str,
    competition: str = "liga_mx",
) -> dict | None:
    """
    Devuelve identidad canónica solo si existe un alias verificado.
    Un nombre desconocido permanece sin resolver.
    """
    normalized = normalize_entity_name(name)
    if not normalized:
        return None

    key = (
        str(competition).strip().casefold(),
        str(provider).strip().casefold(),
        normalized,
    )
    canonical_id = _TEAM_ALIASES.get(key)
    if canonical_id is None:
        return None

    return {
        "entity_type": "team",
        "canonical_id": canonical_id,
        "competition": key[0],
        "provider": key[1],
        "source_name": str(name).strip(),
        "normalized_name": normalized,
        "resolution": "verified_alias",
    }


def canonical_team_key(
    name: str,
    provider: str,
    competition: str = "liga_mx",
) -> str:
    """
    Clave comparable entre proveedores.
    Los nombres sin alias solo coinciden por normalización exacta.
    """
    identity = resolve_team_identity(name, provider, competition)
    if identity:
        return identity["canonical_id"]

    normalized = normalize_entity_name(name)
    if not normalized:
        return ""
    return f"unresolved:{normalized}"


def team_names_match(
    first_name: str,
    first_provider: str,
    second_name: str,
    second_provider: str,
    competition: str = "liga_mx",
) -> bool:
    """Compara identidades verificadas o nombres normalizados exactos."""
    first_key = canonical_team_key(
        first_name, first_provider, competition
    )
    second_key = canonical_team_key(
        second_name, second_provider, competition
    )
    return bool(first_key) and first_key == second_key
