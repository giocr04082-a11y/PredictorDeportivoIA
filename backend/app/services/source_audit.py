from __future__ import annotations

from typing import Any


SOURCE_POLICIES = {
    "Football-Data.co.uk": {
        "catalog_state": "catalog_only",
        "download_policy": "manual_limited",
        "automatic_bulk_download": False,
    },
    "open-matchday": {
        "catalog_state": "repository_index",
        "download_policy": "explicit_selection",
        "automatic_bulk_download": False,
    },
    "openfootball": {
        "catalog_state": "repository_index",
        "download_policy": "explicit_selection",
        "automatic_bulk_download": False,
    },
    "StatsBomb Open Data": {
        "catalog_state": "public_catalog",
        "download_policy": "explicit_selection",
        "automatic_bulk_download": False,
    },
    "FBref": {
        "catalog_state": "not_enabled",
        "download_policy": "disabled",
        "automatic_bulk_download": False,
    },
    "Understat": {
        "catalog_state": "not_enabled",
        "download_policy": "disabled",
        "automatic_bulk_download": False,
    },
    "API-Football": {
        "catalog_state": "existing_integration",
        "download_policy": "existing_integration",
        "automatic_bulk_download": False,
    },
}

PROVIDER_TO_SOURCE = {
    "Football-Data.co.uk": "Football-Data.co.uk",
    "open-matchday": "open-matchday",
    "openfootball": "openfootball",
    "StatsBomb Open Data": "StatsBomb Open Data",
}


def _source_name(source: dict) -> str:
    return str(source.get("name") or source.get("provider") or "").strip()


def _catalog_source_state(name: str, source: dict) -> str:
    raw = str(
        source.get("status") or source.get("state") or ""
    ).lower()

    if name == "Football-Data.co.uk":
        return "static_catalog"

    if name in ("FBref", "Understat"):
        return "not_enabled"

    if name == "API-Football":
        return "existing_integration"

    if name == "StatsBomb Open Data":
        if raw in ("available", "ok", "success") and source.get("records", 0):
            return "public_catalog"
        return "catalog_unverified"

    if name in ("open-matchday", "openfootball"):
        if raw in ("available", "ok", "success") and source.get("records", 0):
            return "repository_index"
        return "catalog_unverified"

    return "unknown"


def audit_catalog(catalog: Any) -> dict:
    """
    Audita las entradas descubiertas sin descargar partidos.

    Las entradas del catálogo no se consideran partidos.
    Las cantidades de partidos no medidos se representan como None.
    """
    if not isinstance(catalog, dict):
        raise TypeError("El catálogo debe ser un diccionario.")

    raw_sources = catalog.get("sources")
    if not isinstance(raw_sources, list):
        raise ValueError("El catálogo no contiene una lista sources válida.")

    competitions = catalog.get("competitions", [])
    if not isinstance(competitions, list):
        raise ValueError(
            "El catálogo no contiene una lista competitions válida."
        )

    summaries = {}

    for source in raw_sources:
        if not isinstance(source, dict):
            continue

        name = _source_name(source)
        if name:
            summaries.setdefault(name, source)

    entries_by_source = {
        name: 0 for name in SOURCE_POLICIES
    }
    unattributed_entries = 0

    # Formato real: catalog["competitions"], con provider por registro.
    for entry in competitions:
        if not isinstance(entry, dict):
            unattributed_entries += 1
            continue

        provider = str(entry.get("provider") or "").strip()
        name = PROVIDER_TO_SOURCE.get(provider)

        if name is None:
            unattributed_entries += 1
            continue

        entries_by_source[name] += 1

    # Compatibilidad con el formato antiguo, cuando cada resumen
    # contenía su propia lista competitions.
    if not competitions:
        for name, source in summaries.items():
            if name not in entries_by_source:
                continue

            nested = source.get("competitions")
            if isinstance(nested, list):
                entries_by_source[name] += len(nested)
                continue

            for key in ("entries", "items", "catalog"):
                value = source.get(key)
                if isinstance(value, list):
                    entries_by_source[name] += len(value)
                    break

    audited = []

    for name, policy in SOURCE_POLICIES.items():
        source = summaries.get(name, {})
        state = _catalog_source_state(name, source)

        if name not in summaries:
            limitations = [
                "No se recibió información de catálogo para esta fuente."
            ]
        elif name == "Football-Data.co.uk":
            limitations = [
                "El catálogo es estático; no verifica la descarga de cada CSV.",
                "Las descargas automatizadas masivas permanecen deshabilitadas.",
            ]
        elif name in ("open-matchday", "openfootball"):
            limitations = [
                "El índice del repositorio no verifica cada archivo individual.",
                "No se han medido partidos descargados por esta auditoría.",
            ]
        elif name == "StatsBomb Open Data":
            limitations = [
                "La consulta verifica el catálogo público, no todas las temporadas.",
                "No se han medido partidos descargados por esta auditoría.",
            ]
        elif name in ("FBref", "Understat"):
            limitations = [
                "No hay un conector automatizado habilitado.",
            ]
        else:
            limitations = [
                "Integración existente preservada; no auditada como conector nuevo."
            ]

        audited.append({
            "name": name,
            "catalog_state": state,
            "catalog_entries": entries_by_source[name],
            "matches_downloaded": None,
            "matches_validated": None,
            "measurement_status": "not_measured",
            "download_policy": policy["download_policy"],
            "automatic_bulk_download": policy["automatic_bulk_download"],
            # Se conserva por compatibilidad. No significa que se haya
            # evaluado la elegibilidad predictiva de cada proveedor.
            "prediction_eligible": False,
            "eligibility_status": (
                "existing_integration_not_assessed"
                if name == "API-Football"
                else "not_assessed"
            ),
            "prediction_integration_status": (
                "existing_integration"
                if name == "API-Football"
                else "not_integrated"
            ),
            "original_catalog_status": (
                source.get("status") or source.get("state")
            ),
            "limitations": limitations,
        })

    attributed_total = sum(entries_by_source.values())

    return {
        "audit_version": 2,
        "sources": audited,
        "catalog_entries_total": attributed_total,
        "catalog_entries_unattributed": unattributed_entries,
        "catalog_entries_observed_total": len(competitions)
        if competitions else attributed_total,
        "matches_downloaded_total": None,
        "matches_validated_total": None,
        "measurement_status": "not_measured",
        "new_sources_prediction_integration": False,
        "prediction_integration": False,
        "discovery_only": True,
        "warning": (
            "Las entradas del catálogo no representan partidos descargados "
            "ni competiciones con cobertura validada. Las cantidades de "
            "partidos todavía no se han medido. Esta auditoría no habilita "
            "fuentes nuevas en el predictor. API-Football conserva su "
            "integración existente."
        ),
    }
