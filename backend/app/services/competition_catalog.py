"""
Descubrimiento internacional de competiciones y temporadas.
No declara disponibles datos que no hayan sido comprobados.
"""
from __future__ import annotations

import re
import time
from typing import Any

import httpx

from app.services.public_sources import StatsBombProvider

TIMEOUT = 25
HEADERS = {
    "User-Agent": "PredictorDeportivoIA/1.0 (public football data discovery)"
}

_CACHE: dict[str, Any] = {
    "created": 0.0,
    "catalog": None,
}
CACHE_SECONDS = 1800


def _get_json(url: str) -> Any:
    response = httpx.get(
        url,
        timeout=TIMEOUT,
        follow_redirects=True,
        headers=HEADERS,
    )
    response.raise_for_status()
    return response.json()


def _football_data_catalog() -> list[dict]:
    """
    Catálogo de códigos publicados por Football-Data.
    La presencia en el catálogo no implica que cada CSV exista
    para todas las temporadas.
    """
    divisions = [
        ("Inglaterra", "E0", "Premier League"),
        ("Inglaterra", "E1", "Championship"),
        ("Inglaterra", "E2", "League One"),
        ("Inglaterra", "E3", "League Two"),
        ("Inglaterra", "EC", "National League"),
        ("Escocia", "SC0", "Premiership"),
        ("Escocia", "SC1", "Championship"),
        ("Escocia", "SC2", "League One"),
        ("Escocia", "SC3", "League Two"),
        ("Alemania", "D1", "Bundesliga"),
        ("Alemania", "D2", "2. Bundesliga"),
        ("Italia", "I1", "Serie A"),
        ("Italia", "I2", "Serie B"),
        ("España", "SP1", "LaLiga"),
        ("España", "SP2", "Segunda División"),
        ("Francia", "F1", "Ligue 1"),
        ("Francia", "F2", "Ligue 2"),
        ("Países Bajos", "N1", "Eredivisie"),
        ("Bélgica", "B1", "Pro League"),
        ("Portugal", "P1", "Primeira Liga"),
        ("Turquía", "T1", "Süper Lig"),
        ("Grecia", "G1", "Super League"),
    ]

    extras = [
        ("Argentina", "ARG", "Primera División"),
        ("Austria", "AUT", "Bundesliga"),
        ("Brasil", "BRA", "Brasileirão"),
        ("China", "CHN", "Super League"),
        ("Dinamarca", "DNK", "Superliga"),
        ("Finlandia", "FIN", "Veikkausliiga"),
        ("Irlanda", "IRL", "Premier Division"),
        ("Japón", "JPN", "J League"),
        ("México", "MEX", "Liga MX"),
        ("Noruega", "NOR", "Eliteserien"),
        ("Polonia", "POL", "Ekstraklasa"),
        ("Rumanía", "ROU", "Liga I"),
        ("Rusia", "RUS", "Premier League"),
        ("Suecia", "SWE", "Allsvenskan"),
        ("Suiza", "SWZ", "Super League"),
        ("Estados Unidos", "USA", "MLS"),
    ]

    result = []

    for country, code, name in divisions:
        result.append({
            "provider": "Football-Data.co.uk",
            "country": country,
            "name": name,
            "provider_id": code,
            "kind": "season_division",
            "url_template": (
                "https://www.football-data.co.uk/mmz4281/"
                "{season}/" + code + ".csv"
            ),
            "data_types": ["resultados", "goles", "cuotas"],
            "discovery": "catalogo_publicado_no_verificacion_csv",
        })

    for country, code, name in extras:
        result.append({
            "provider": "Football-Data.co.uk",
            "country": country,
            "name": name,
            "provider_id": code,
            "kind": "all_seasons_file",
            "url": (
                "https://www.football-data.co.uk/new/"
                + code + ".csv"
            ),
            "data_types": ["resultados", "goles"],
            "discovery": "catalogo_publicado_no_verificacion_csv",
        })

    return result


def _github_tree(owner: str, repo: str, branch: str = "master") -> list[str]:
    url = (
        f"https://api.github.com/repos/{owner}/{repo}"
        f"/git/trees/{branch}?recursive=1"
    )
    payload = _get_json(url)

    if not isinstance(payload, dict):
        raise ValueError("Respuesta GitHub inválida")

    if payload.get("truncated"):
        raise ValueError("Árbol GitHub truncado; catálogo incompleto")

    tree = payload.get("tree")
    if not isinstance(tree, list):
        raise ValueError("GitHub no devolvió un árbol válido")

    return [
        item["path"]
        for item in tree
        if isinstance(item, dict)
        and isinstance(item.get("path"), str)
        and item.get("type") == "blob"
    ]



_OPEN_MATCHDAY_COUNTRIES = {
    "ALB": "Albania",
    "ALG": "Argelia",
    "ARG": "Argentina",
    "AUS": "Australia",
    "AUT": "Austria",
    "BEL": "Bélgica",
    "BOL": "Bolivia",
    "BRA": "Brasil",
    "BUL": "Bulgaria",
    "CAN": "Canadá",
    "CHI": "Chile",
    "CHN": "China",
    "COL": "Colombia",
    "CRC": "Costa Rica",
    "CRO": "Croacia",
    "CYP": "Chipre",
    "CZE": "Chequia",
    "DEN": "Dinamarca",
    "ECU": "Ecuador",
    "EGY": "Egipto",
    "ENG": "Inglaterra",
    "ESP": "España",
    "FIN": "Finlandia",
    "FRA": "Francia",
    "GER": "Alemania",
    "GRE": "Grecia",
    "HUN": "Hungría",
    "IRL": "Irlanda",
    "ISL": "Islandia",
    "ISR": "Israel",
    "ITA": "Italia",
    "JPN": "Japón",
    "KOR": "Corea del Sur",
    "MAR": "Marruecos",
    "MEX": "México",
    "NED": "Países Bajos",
    "NGA": "Nigeria",
    "NOR": "Noruega",
    "NZL": "Nueva Zelanda",
    "PAR": "Paraguay",
    "PER": "Perú",
    "POL": "Polonia",
    "POR": "Portugal",
    "ROU": "Rumanía",
    "RSA": "Sudáfrica",
    "RUS": "Rusia",
    "SCO": "Escocia",
    "SRB": "Serbia",
    "SUI": "Suiza",
    "SWE": "Suecia",
    "TUR": "Turquía",
    "UKR": "Ucrania",
    "URU": "Uruguay",
    "USA": "Estados Unidos",
    "VEN": "Venezuela",
    "WAL": "Gales",
}

def _open_matchday_catalog() -> list[dict]:
    paths = _github_tree("oladeeayo", "open-matchday")

    # folder -> season -> tipos de archivo realmente encontrados
    grouped: dict[str, dict[str, set[str]]] = {}

    for path in paths:
        match = re.match(
            r"^data/([^/]+)/(results|fixtures)_(\d{4})\.csv$",
            path,
            re.I,
        )
        if not match:
            continue

        folder, kind, season = match.groups()
        kind = kind.lower()

        grouped.setdefault(folder, {}).setdefault(
            season, set()
        ).add(kind)

    result = []

    for folder, seasons_data in sorted(grouped.items()):
        prefix_match = re.match(r"^([A-Z]{3})[_-]", folder, re.I)
        country_code = (
            prefix_match.group(1).upper()
            if prefix_match
            else None
        )

        country = (
            _OPEN_MATCHDAY_COUNTRIES.get(country_code)
            if country_code
            else None
        )

        season_files = []
        all_kinds = set()

        for season, kinds in sorted(seasons_data.items()):
            kinds = set(kinds)
            all_kinds.update(kinds)

            season_files.append({
                "season": season,
                "data_types": [
                    kind for kind in ("results", "fixtures")
                    if kind in kinds
                ],
            })

        data_types = []
        if "results" in all_kinds:
            data_types.append("resultados")
        if "fixtures" in all_kinds:
            data_types.append("calendarios")

        result.append({
            "provider": "open-matchday",
            "provider_id": folder,
            "name": folder,
            "country": country,
            "country_code": country_code,
            "seasons": sorted(seasons_data),
            "season_files": season_files,
            "data_types": data_types,
            "discovery": "github_tree_real",
        })

    return result



_OPENFOOTBALL_REGIONS = {
    "africa",
    "asia",
    "central-america",
    "middle-east",
    "north-america",
    "pacific",
    "south-america",
}

def _openfootball_country(repository: str, path: str):
    parts = [part for part in path.split("/") if part]

    if not parts:
        return None

    # En world, la primera carpeta puede ser una región.
    if repository == "world" and parts[0].lower() in _OPENFOOTBALL_REGIONS:
        if len(parts) >= 3:
            return parts[1]
        return None

    # En los repositorios regionales, la primera carpeta
    # suele identificar el país o territorio.
    if len(parts) >= 2:
        return parts[0]

    return None


def _openfootball_catalog() -> list[dict]:
    repositories = (
        ("world", "openfootball/world"),
        ("europe", "openfootball/europe"),
        ("south-america", "openfootball/south-america"),
    )

    result = []
    seen = set()

    for repo, full_name in repositories:
        owner, name = full_name.split("/")
        paths = _github_tree(owner, name)

        for path in paths:
            if not re.search(r"20\d{2}-\d{2}_.+\.txt$", path, re.I):
                continue

            key = (repo, path)
            if key in seen:
                continue

            filename = path.rsplit("/", 1)[-1]
            season_match = re.match(
                r"(20\d{2}-\d{2})_(.+)\.txt$",
                filename,
                re.I,
            )
            if not season_match:
                continue

            seen.add(key)

            season, competition_code = season_match.groups()
            country = _openfootball_country(repo, path)

            result.append({
                "provider": "openfootball",
                "repository": repo,
                "provider_id": path,
                "country": country,
                "name": competition_code,
                "season": season,
                "data_types": ["calendarios", "resultados"],
                "discovery": "github_tree_real",
            })

    return result



def _statsbomb_catalog() -> list[dict]:
    result = StatsBombProvider().fetch_competitions()

    if result.status != "available" or not isinstance(result.data, list):
        raise RuntimeError(
            result.message or "No se pudo consultar el catálogo StatsBomb"
        )

    catalog = []

    for item in result.data:
        if not isinstance(item, dict):
            continue

        # competitions.json de StatsBomb devuelve campos planos,
        # no objetos competition/country/season anidados.
        competition_id = item.get("competition_id")
        season_id = item.get("season_id")
        competition_name = item.get("competition_name")
        season_name = item.get("season_name")

        if (
            not isinstance(competition_id, int)
            or isinstance(competition_id, bool)
            or competition_id <= 0
        ):
            continue

        if (
            not isinstance(season_id, int)
            or isinstance(season_id, bool)
            or season_id <= 0
        ):
            continue

        if not isinstance(competition_name, str) or not competition_name.strip():
            continue

        if not isinstance(season_name, str) or not season_name.strip():
            continue

        country_name = item.get("country_name")
        if not isinstance(country_name, str) or not country_name.strip():
            country_name = None

        catalog.append({
            "provider": "StatsBomb Open Data",
            "provider_id": competition_id,
            "name": competition_name.strip(),
            "country": country_name.strip() if country_name else None,
            "season": season_name.strip(),
            "season_id": season_id,
            "competition_gender": item.get("competition_gender"),
            "competition_youth": item.get("competition_youth"),
            "competition_international": item.get(
                "competition_international"
            ),
            "match_available": item.get("match_available"),
            "data_types": [
                "partidos",
                "eventos",
                "alineaciones",
            ],
            "event_data_note": (
                "Los eventos de tiro no equivalen automáticamente "
                "a tiros a puerta."
            ),
            "discovery": "catalogo_api_real",
        })

    return catalog


def discover_catalog(force: bool = False) -> dict:
    now = time.time()

    if (
        not force
        and _CACHE["catalog"] is not None
        and now - _CACHE["created"] < CACHE_SECONDS
    ):
        return _CACHE["catalog"]

    sources = []
    competitions = []

    jobs = [
        (
            "Football-Data.co.uk",
            _football_data_catalog,
        ),
        (
            "open-matchday",
            _open_matchday_catalog,
        ),
        (
            "openfootball",
            _openfootball_catalog,
        ),
        (
            "StatsBomb Open Data",
            _statsbomb_catalog,
        ),
    ]

    for name, function in jobs:
        checked_at = time.strftime(
            "%Y-%m-%dT%H:%M:%SZ", time.gmtime()
        )
        try:
            data = function()
            competitions.extend(data)
            sources.append({
                "name": name,
                "status": "available" if data else "empty",
                "records": len(data),
                "checked_at": checked_at,
                "message": None,
            })
        except Exception as exc:
            sources.append({
                "name": name,
                "status": "error",
                "records": 0,
                "checked_at": checked_at,
                "message": str(exc)[:300],
            })

    # Fuentes registradas, pero no habilitadas como conectores
    # automáticos hasta comprobar acceso y condiciones.
    sources.extend([
        {
            "name": "FBref",
            "status": "not_enabled",
            "records": 0,
            "message": (
                "Acceso automatizado no habilitado; "
                "requiere verificar condiciones."
            ),
        },
        {
            "name": "Understat",
            "status": "not_enabled",
            "records": 0,
            "message": (
                "No se declara conexión automatizada verificada."
            ),
        },
        {
            "name": "API-Football",
            "status": "existing_integration",
            "records": None,
            "message": (
                "Integración existente preservada; "
                "no se modifica desde este catálogo."
            ),
        },
    ])

    catalog = {
        "generated_at": time.strftime(
            "%Y-%m-%dT%H:%M:%SZ", time.gmtime()
        ),
        "discovery_only": True,
        "prediction_integration": False,
        "competition_count": len(competitions),
        "source_count": len(sources),
        "sources": sources,
        "competitions": competitions,
        "warnings": [
            "Descubrir una competición no verifica todos sus partidos.",
            "La disponibilidad de temporadas debe comprobarse al descargar.",
            "No se mezclan estadísticas de proveedores.",
            "Este catálogo todavía no alimenta el motor de predicción.",
            "El catálogo StatsBomb identifica temporadas publicadas; no garantiza que cada partido tenga todos los eventos o alineaciones.",
        ],
    }

    _CACHE["catalog"] = catalog
    _CACHE["created"] = now
    return catalog
