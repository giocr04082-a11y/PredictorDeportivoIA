"""Orquestador conservador de las siete fuentes de Predictor Deportivo IA.

No sustituye los proveedores existentes ni declara disponible una fuente
sin haber recibido una respuesta real. Las fuentes con restricciones o
sin acceso autorizado permanecen explícitamente deshabilitadas.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


SOURCE_NAMES = (
    "Football-Data.co.uk",
    "StatsBomb Open Data",
    "open-matchday",
    "openfootball",
    "FBref",
    "Understat",
    "API-Football",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_result(result):
    """
    Conserva los datos completos para uso interno del orquestador.
    La serialización pública debe seguir excluyendo el campo data.
    """
    if result is None:
        return None

    if hasattr(result, "public_dict"):
        public = result.public_dict()
        if not isinstance(public, dict):
            public = {}
    elif hasattr(result, "__dataclass_fields__"):
        from dataclasses import asdict
        public = asdict(result)
    elif isinstance(result, dict):
        public = dict(result)
    else:
        return {
            "status": "invalid_result",
            "message": "El proveedor devolvió un resultado no compatible.",
            "records": 0,
            "data": [],
        }

    # Recuperar datos internos sin alterar public_dict().
    internal_data = getattr(result, "data", None)

    if internal_data is None and isinstance(result, dict):
        internal_data = result.get("data")

    if not isinstance(internal_data, list):
        internal_data = []

    public["data"] = internal_data
    public["records"] = public.get("records", len(internal_data))

    return public


def _run_provider(label: str, callback) -> dict:
    try:
        result = callback()
        summary = _safe_result(result)
        summary["connection_tested"] = True
        return summary
    except Exception as exc:
        return {
            "provider": label,
            "status": "error",
            "records": 0,
            "connection_tested": True,
            "message": f"{type(exc).__name__}: {exc}",
        }


def _disabled(label: str, status: str, reason: str) -> dict:
    return {
        "provider": label,
        "status": status,
        "records": None,
        "connection_tested": False,
        "message": reason,
    }


def connect_all(
    *,
    open_matchday_competition: str = "MEX_1_liga-mx",
    open_matchday_season: str = "2627",
    open_matchday_kind: str = "results",
    openfootball_repository: str = "world",
    openfootball_file: str = "2026-27_mx1.txt",
    statsbomb_competition_id: int | None = None,
    statsbomb_season_id: int | None = None,
    statsbomb_match_id: int | None = None,
) -> dict:
    """Prueba las fuentes accesibles y devuelve su estado individual.

    Para StatsBomb, el catálogo se consulta siempre. Los partidos, eventos y
    alineaciones se consultan solo si se facilitan IDs reales del catálogo.
    """
    from app.services.public_sources import (
        OpenMatchdayProvider,
        OpenFootballProvider,
        StatsBombProvider,
    )

    output = {
        "checked_at": _now(),
        "sources": {},
        "summary": {},
        "policy": (
            "Solo se consideran conectadas las fuentes que devuelven "
            "resultados verificables. Los datos no se fusionan aquí."
        ),
    }

    # 1. Football-Data.co.uk
    # Su política de descargas requiere revisión. No se inicia una descarga
    # automatizada ni se incorpora al predictor sin confirmar autorización.
    output["sources"]["Football-Data.co.uk"] = _disabled(
        "Football-Data.co.uk",
        "terms_review_required",
        "Conector no habilitado: revisar condiciones de uso y límites de "
        "descarga antes de automatizar o utilizar sus datos en el proyecto.",
    )

    # 2. StatsBomb Open Data
    statsbomb = StatsBombProvider()
    sb = _run_provider(
        "StatsBomb Open Data",
        statsbomb.fetch_competitions,
    )

    # Si se proporcionan IDs, se consultan recursos reales concretos.
    if statsbomb_competition_id is not None and statsbomb_season_id is not None:
        sb["matches"] = _run_provider(
            "StatsBomb Open Data - matches",
            lambda: statsbomb.fetch_matches(
                int(statsbomb_competition_id),
                int(statsbomb_season_id),
            ),
        )

    if statsbomb_match_id is not None:
        sb["events"] = _run_provider(
            "StatsBomb Open Data - events",
            lambda: statsbomb.fetch_events(int(statsbomb_match_id)),
        )
        sb["lineups"] = _run_provider(
            "StatsBomb Open Data - lineups",
            lambda: statsbomb.fetch_lineups(int(statsbomb_match_id)),
        )

    output["sources"]["StatsBomb Open Data"] = sb

    # 3. open-matchday
    open_matchday = OpenMatchdayProvider()
    output["sources"]["open-matchday"] = _run_provider(
        "open-matchday",
        lambda: open_matchday.fetch(
            competition=open_matchday_competition,
            season=open_matchday_season,
            kind=open_matchday_kind,
        ),
    )

    # 4. openfootball
    openfootball = OpenFootballProvider()
    output["sources"]["openfootball"] = _run_provider(
        "openfootball",
        lambda: openfootball.fetch(
            season_file=openfootball_file,
            repository=openfootball_repository,
        ),
    )

    # 5. FBref
    output["sources"]["FBref"] = _disabled(
        "FBref",
        "authorization_required",
        "No se activa scraping automatizado. Requiere un método de acceso "
        "autorizado y compatible con sus condiciones.",
    )

    # 6. Understat
    output["sources"]["Understat"] = _disabled(
        "Understat",
        "access_not_verified",
        "No se activa un extractor no oficial. Primero debe verificarse "
        "un método de acceso permitido y cobertura real.",
    )

    # 7. API-Football
    # La integración ya existe en el backend. No se crea una segunda
    # instancia ni se solicita una API key desde este orquestador.
    output["sources"]["API-Football"] = {
        "provider": "API-Football",
        "status": "existing_integration",
        "records": None,
        "connection_tested": False,
        "message": (
            "Integración preexistente preservada. Este orquestador no "
            "duplica llamadas ni modifica su autenticación."
        ),
    }

    # Resumen: una fuente solo cuenta como disponible si el proveedor
    # respondió con estado available y registros.
    available = []
    unavailable = []
    for name, item in output["sources"].items():
        status = item.get("status")
        records = item.get("records")
        if status == "available" and isinstance(records, int) and records > 0:
            available.append(name)
        else:
            unavailable.append(name)

    output["summary"] = {
        "total_sources": len(SOURCE_NAMES),
        "available_with_records": available,
        "not_confirmed_or_restricted": unavailable,
        "available_count": len(available),
        "not_confirmed_count": len(unavailable),
        "prediction_eligible": False,
        "prediction_eligibility_reason": (
            "La conexión por sí sola no valida identidad de partidos, "
            "calidad estadística, cobertura por mercado ni consistencia "
            "entre proveedores. No se habilita automáticamente el predictor."
        ),
    }

    return output


def connect_statsbomb_match(
    competition_id: int,
    season_id: int,
    match_id: int,
) -> dict:
    """Consulta catálogo, partidos, eventos y alineaciones de un partido."""
    from app.services.public_sources import StatsBombProvider

    provider = StatsBombProvider()
    return {
        "checked_at": _now(),
        "competitions": _safe_result(provider.fetch_competitions()),
        "matches": _safe_result(
            provider.fetch_matches(int(competition_id), int(season_id))
        ),
        "events": _safe_result(provider.fetch_events(int(match_id))),
        "lineups": _safe_result(provider.fetch_lineups(int(match_id))),
    }
