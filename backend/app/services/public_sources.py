from __future__ import annotations

from pathlib import Path
import time
from datetime import datetime
from dataclasses import dataclass, asdict

import csv
import io
import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any

import httpx
from app.services.entity_identity import resolve_team_identity


TIMEOUT = httpx.Timeout(35.0, connect=12.0)
HEADERS = {
    "User-Agent": "PredictorDeportivoIA/1.0 (public football data integration)"
}

GITHUB_API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"


class PublicSourceError(RuntimeError):
    pass


def _get(url: str, *, json_response: bool = False):
    try:
        with httpx.Client(timeout=TIMEOUT, headers=HEADERS, follow_redirects=True) as client:
            response = client.get(url)
            response.raise_for_status()
            return response.json() if json_response else response.text
    except Exception as exc:
        raise PublicSourceError(f"No se pudo consultar {url}: {exc}") from exc


def _github_tree(owner: str, repo: str, branch: str = "master"):
    url = f"{GITHUB_API}/repos/{owner}/{repo}/git/trees/{branch}?recursive=1"
    payload = _get(url, json_response=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("tree"), list):
        raise PublicSourceError(f"Respuesta de árbol inválida: {owner}/{repo}")
    return payload["tree"], bool(payload.get("truncated", False))


def _csv_records(text: str):
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    return [dict(row) for row in reader]


def _filter_path(path: str, competition: str | None, season: str | None,
                 dataset: str | None):
    p = path.casefold()
    if competition and competition.casefold() not in p:
        return False
    if season and season.casefold() not in p:
        return False
    if dataset and dataset.casefold() not in p:
        return False
    return True


def catalog_open_matchday():
    tree, truncated = _github_tree("oladeeayo", "open-matchday")
    files = [
        x["path"] for x in tree
        if x.get("type") == "blob"
        and x.get("path", "").startswith("data/")
        and x.get("path", "").lower().endswith(".csv")
    ]
    return {
        "source": "open-matchday",
        "available": bool(files),
        "file_count": len(files),
        "tree_truncated": truncated,
        "datasets": sorted(files),
    }


def sync_open_matchday(competition=None, season=None, dataset=None):
    """Descarga open-matchday y persiste partidos y estadísticas individuales."""
    import re
    from pathlib import Path
    from app.services.espn_history_store import save_fixture_bundle

    tree, truncated = _github_tree("oladeeayo", "open-matchday")
    paths = [
        x["path"] for x in tree
        if x.get("type") == "blob"
        and x.get("path", "").startswith("data/")
        and x.get("path", "").lower().endswith(".csv")
        and _filter_path(x["path"], competition, season, dataset)
    ]

    if not paths:
        raise PublicSourceError(
            "No se encontraron CSV de open-matchday con esos filtros. "
            "Consulta /sources/catalog primero."
        )

    output = []
    errors = []
    downloaded = {}

    for csv_path in paths:
        url = f"{RAW}/oladeeayo/open-matchday/master/{csv_path}"
        try:
            rows = _csv_records(_get(url))
            downloaded[csv_path] = rows
            for row in rows:
                row["_source"] = "open-matchday"
                row["_source_file"] = csv_path
                row["_retrieved_at"] = datetime.now(timezone.utc).isoformat()
            output.extend(rows)
        except Exception as exc:
            errors.append({"file": csv_path, "error": str(exc)})

    def clean(value):
        return str(value or "").strip()

    def norm(value):
        return re.sub(r"\s+", " ", clean(value)).casefold()

    def number(value):
        value = clean(value)
        if not value:
            return None
        try:
            result = float(value)
            if not result.is_integer() or result < 0:
                return None
            return int(result)
        except (TypeError, ValueError, OverflowError):
            return None

    def season_number(csv_path):
        match = re.search(r"_(\d{4})\.csv$", csv_path, re.I)
        if not match:
            return None
        return 2000 + int(match.group(1)[:2])

    def team_identifier(folder, team):
        return f"open-matchday:{folder}:{norm(team)}"

    saved_fixtures = 0
    saved_players = 0
    skipped_fixtures = 0
    player_errors = []

    # Cada CSV de jugadores se enlaza con su CSV de resultados de la misma temporada.
    for player_path, player_rows in downloaded.items():
        if not re.search(r"/players_\d{4}\.csv$", player_path, re.I):
            continue

        result_path = re.sub(
            r"/players_(\d{4})\.csv$",
            r"/results_\1.csv",
            player_path,
            flags=re.I,
        )
        result_rows = downloaded.get(result_path)

        if result_rows is None:
            result_url = f"{RAW}/oladeeayo/open-matchday/master/{result_path}"
            try:
                result_rows = _csv_records(_get(result_url))
            except Exception as exc:
                player_errors.append({
                    "file": player_path,
                    "error": f"No se pudo obtener el CSV de resultados: {exc}",
                })
                continue

        folder = Path(player_path).parent.name
        season_value = season_number(player_path)

        results_by_match = {}
        for row in result_rows:
            key = (
                clean(row.get("date")),
                norm(row.get("home")),
                norm(row.get("away")),
            )
            if all(key):
                # Si hay duplicados contradictorios, no se elige uno arbitrariamente.
                results_by_match.setdefault(key, []).append(row)

        players_by_match = {}
        for row in player_rows:
            key = (
                clean(row.get("date")),
                norm(row.get("home")),
                norm(row.get("away")),
            )
            if all(key):
                players_by_match.setdefault(key, []).append(row)

        for match_key, rows in players_by_match.items():
            matching_results = results_by_match.get(match_key, [])

            if len(matching_results) != 1:
                skipped_fixtures += 1
                continue

            result = matching_results[0]
            home_score = number(result.get("ft_home"))
            away_score = number(result.get("ft_away"))

            # Sin marcador final no se incorpora al historial de partidos completados.
            if home_score is None or away_score is None:
                skipped_fixtures += 1
                continue

            date_value, home_norm, away_norm = match_key
            home_name = clean(result.get("home"))
            away_name = clean(result.get("away"))

            if not home_name or not away_name or home_norm == away_norm:
                skipped_fixtures += 1
                continue

            fixture_id = (
                f"open-matchday:{folder}:{date_value}:"
                f"{home_norm}:{away_norm}"
            )

            fixture = {
                "fixture_id": fixture_id,
                "event_date": date_value,
                "season": season_value,
                "competition": folder,
                "home_team_id": team_identifier(folder, home_name),
                "home_team_name": home_name,
                "away_team_id": team_identifier(folder, away_name),
                "away_team_name": away_name,
                "home_score": home_score,
                "away_score": away_score,
                "status": "FT",
            }

            # Estadísticas verificadas de ambos equipos desde results_*.csv.
            # Los campos vacíos permanecen como None (NULL en SQLite).
            # La validez colectiva y la individual se evalúan
            # por separado: un jugador inválido no debe descartar
            # un partido con estadísticas colectivas verificables.
            invalid_team_bundle = False
            invalid_player_bundle = False
            team_stats = []

            for team_name, prefix in (
                (home_name, "home"),
                (away_name, "away"),
            ):
                shots = number(result.get(f"{prefix}_shots"))
                shots_on_target = number(result.get(f"{prefix}_target"))

                # Rechazar datos contradictorios; no corregirlos inventando valores.
                if (
                    shots is not None
                    and shots_on_target is not None
                    and shots_on_target > shots
                ):
                    invalid_team_bundle = True
                    break

                team_stats.append({
                    "team_id": team_identifier(folder, team_name),
                    "team_name": team_name,
                    "total_shots": shots,
                    "shots_on_target": shots_on_target,
                    "corners": number(result.get(f"{prefix}_corners")),
                    "yellow_cards": number(result.get(f"{prefix}_yellow")),
                    "red_cards": number(result.get(f"{prefix}_red")),
                })

            player_stats = []
            seen_player_ids = set()

            for row in rows:
                raw_player_id = clean(row.get("player_id"))
                player_name = clean(row.get("name"))
                team_name = clean(row.get("team"))

                if not raw_player_id or not player_name or not team_name:
                    invalid_player_bundle = True
                    break

                if norm(team_name) not in {home_norm, away_norm}:
                    invalid_player_bundle = True
                    break

                player_id = f"open-matchday:{folder}:{raw_player_id}"

                # No se adivina cómo resolver dos filas del mismo jugador.
                if player_id in seen_player_ids:
                    invalid_player_bundle = True
                    break
                seen_player_ids.add(player_id)

                minutes = number(row.get("minutes"))
                shots = number(row.get("shots"))
                shots_on_target = number(row.get("sot"))

                if (
                    shots is not None
                    and shots_on_target is not None
                    and shots_on_target > shots
                ):
                    invalid_player_bundle = True
                    break

                player_stats.append({
                    "player_id": player_id,
                    "player_name": player_name,
                    "team_id": team_identifier(folder, team_name),
                    "appearances": 1 if minutes is not None and minutes > 0 else 0,
                    "minutes_played": minutes,
                    "total_shots": shots,
                    "shots_on_target": shots_on_target,
                })

            # Si el lote individual está ausente o contiene errores,
            # guardar el partido y los dos equipos sin reemplazar
            # los jugadores previamente almacenados.
            if invalid_team_bundle:
                skipped_fixtures += 1
                continue

            if invalid_player_bundle:
                player_stats = []

            try:
                saved = save_fixture_bundle(
                    fixture=fixture,
                    team_stats=team_stats,
                    player_stats=player_stats,
                    source="open-matchday",
                    integrity_status="validated",
                )
                saved_fixtures += 1
                saved_players += saved["players_saved"]
            except Exception as exc:
                player_errors.append({
                    "fixture_id": fixture_id,
                    "error": str(exc),
                })

    return {
        "source": "open-matchday",
        "files_found": len(paths),
        "files_read": len(paths) - len(errors),
        "records_count": len(output),
        "errors": errors,
        "tree_truncated": truncated,
        "records": output,
        "history_storage": {
            "database": "espn_history.sqlite3",
            "fixtures_saved": saved_fixtures,
            "players_saved": saved_players,
            "fixtures_skipped": skipped_fixtures,
            "errors": player_errors,
        },
    }
def catalog_statsbomb():
    url = f"{RAW}/hudl/open-data/master/data/competitions.json"
    rows = _get(url, json_response=True)
    if not isinstance(rows, list):
        raise PublicSourceError("StatsBomb no devolvió una lista de competiciones.")
    return {
        "source": "statsbomb",
        "available": True,
        "competition_count": len(rows),
        "competitions": rows,
    }




def _persist_source_matches(source_name, records, url_hint=None, db_path=None):
    """
    Persiste únicamente partidos con fecha, equipos y marcador final.
    Los IDs son propios de cada proveedor: no se fusionan fuentes
    distintas hasta disponer de una identidad común verificada.
    """
    from app.services import espn_history_store as history_store
    save_fixture_bundle = history_store.save_fixture_bundle

    saved = 0
    skipped = 0
    errors = []

    def value_name(value):
        if isinstance(value, str):
            return value.strip() or None
        if isinstance(value, dict):
            for key in (
                'home_team_name', 'away_team_name',
                'season_name', 'competition_name',
                'team_name', 'name', 'display_name',
                'full_name', 'short_name',
            ):
                candidate = value.get(key)
                if isinstance(candidate, str) and candidate.strip():
                    return candidate.strip()
        return None

    def safe_int(value):
        if value is None or isinstance(value, bool):
            return None
        try:
            number = float(str(value).strip())
            return int(number) if number.is_integer() and number >= 0 else None
        except (TypeError, ValueError):
            return None

    def season_number(value):
        if value is None:
            return None
        match = re.search(r"(?:19|20)\d{2}", str(value))
        if match:
            return int(match.group(0))
        # Convención de carpetas Football-Data: 2526 -> temporada 2025.
        match = re.search(r"(?:^|/)(\d{2})(\d{2})/", str(url_hint or ""))
        if match:
            year = int(match.group(1))
            return 2000 + year if year < 70 else 1900 + year
        return None

    def slug(value):
        text = re.sub(r"[^a-z0-9]+", "-", str(value).casefold()).strip("-")
        return text[:90] or "unknown"

    for row in records:
        try:
            if not isinstance(row, dict):
                skipped += 1
                continue

            home = away = date_value = competition = season_value = None
            home_score = away_score = None
            source_id = None

            if source_name == "statsbomb":
                home_obj = row.get("home_team")
                away_obj = row.get("away_team")
                home = value_name(home_obj)
                away = value_name(away_obj)
                date_value = row.get("match_date") or row.get("date")
                home_score = safe_int(row.get("home_score"))
                away_score = safe_int(row.get("away_score"))
                source_id = row.get("match_id")
                comp_obj = row.get("competition")
                season_obj = row.get("season")
                competition = value_name(comp_obj)
                if not competition:
                    competition = f"StatsBomb {row.get('_competition_id', 'competition')}"
                season_value = value_name(season_obj) or row.get("_season_id")

            elif source_name == "openfootball":
                home = value_name(row.get("team1") or row.get("home"))
                away = value_name(row.get("team2") or row.get("away"))
                date_value = row.get("date")
                score = row.get("score") or {}
                if isinstance(score, dict):
                    full_time = score.get("ft") or score.get("full_time")
                    if isinstance(full_time, (list, tuple)) and len(full_time) >= 2:
                        home_score = safe_int(full_time[0])
                        away_score = safe_int(full_time[1])
                    elif isinstance(full_time, dict):
                        home_score = safe_int(full_time.get("home"))
                        away_score = safe_int(full_time.get("away"))
                competition = row.get("competition") or row.get("league")
                source_file = row.get("_source_file", "")
                season_match = re.search(r"((?:19|20)\d{2})-\d{2}", source_file)
                season_value = season_match.group(1) if season_match else None
                source_id = row.get("match_id") or row.get("id")

            elif source_name == "football-data.co.uk":
                normalized = normalize_match(row, "football-data")
                if not normalized:
                    skipped += 1
                    continue
                home = normalized["home_team"]
                away = normalized["away_team"]
                date_value = normalized["date"]
                home_score = safe_int(normalized["home_goals"])
                away_score = safe_int(normalized["away_goals"])
                competition = normalized.get("source_competition")
                source_id = normalized.get("source_match_id")
                season_value = normalized.get("source_season")

            if not home or not away or str(home).strip() == str(away).strip():
                skipped += 1
                continue

            event_date = _normalize_source_date(date_value)
            if not event_date or home_score is None or away_score is None:
                skipped += 1
                continue

            home = str(home).strip()
            away = str(away).strip()

            if not competition:
                if source_name == "football-data.co.uk" and url_hint:
                    code = Path(str(url_hint).split("?")[0]).stem.upper()
                    competition = f"Football-Data {code}"
                else:
                    competition = source_name

            season = season_number(season_value)
            home_id = f"{source_name}:team:{slug(home)}"
            away_id = f"{source_name}:team:{slug(away)}"

            # Recuperar primero el identificador antiguo si el partido
            # ya existe. Así no duplicamos históricos por corregir un marcador.
            fixture_id = None

            if not str(source_id or "").strip():
                connection = history_store._connect(db_path)
                try:
                    params = (
                        source_name, event_date, home_id, away_id,
                        str(competition),
                    )
                    legacy_rows = connection.execute("""
                        SELECT f.fixture_id
                        FROM fixtures AS f
                        INNER JOIN data_sources AS d
                            ON d.fixture_id = f.fixture_id
                        WHERE d.source_name = ?
                          AND f.event_date = ?
                          AND f.home_team_id = ?
                          AND f.away_team_id = ?
                          AND COALESCE(f.competition, '') = ?
                        ORDER BY f.created_at
                        LIMIT 2
                    """, params).fetchall()

                    # Si cambió o falta el nombre de la competición,
                    # aceptar solo una coincidencia inequívoca.
                    if not legacy_rows:
                        legacy_rows = connection.execute("""
                            SELECT f.fixture_id
                            FROM fixtures AS f
                            INNER JOIN data_sources AS d
                                ON d.fixture_id = f.fixture_id
                            WHERE d.source_name = ?
                              AND f.event_date = ?
                              AND f.home_team_id = ?
                              AND f.away_team_id = ?
                            ORDER BY f.created_at
                            LIMIT 2
                        """, (
                            source_name, event_date, home_id, away_id,
                        )).fetchall()

                    if len(legacy_rows) == 1:
                        fixture_id = legacy_rows[0]["fixture_id"]
                finally:
                    connection.close()

            # Los nuevos identificadores no incluyen el marcador.
            # Los IDs explícitos del proveedor siguen teniendo prioridad.
            if fixture_id is None:
                identity = str(source_id or "").strip()
                if not identity:
                    identity = "|".join((
                        "fallback",
                        slug(competition),
                        event_date,
                        slug(home),
                        slug(away),
                    ))

                digest = hashlib.sha256(
                    identity.encode("utf-8")
                ).hexdigest()[:24]
                fixture_id = f"{source_name}:fixture:{digest}"

            fixture = {
                "fixture_id": fixture_id,
                "event_date": event_date,
                "season": season,
                "competition": str(competition),
                "home_team_id": home_id,
                "away_team_id": away_id,
                "home_team_name": home,
                "away_team_name": away,
                "home_score": home_score,
                "away_score": away_score,
                "referee": None,
                "status": "FT",
            }

            # Estas fuentes no siempre ofrecen métricas de equipo.
            # NULL significa dato no disponible, nunca cero.
            team_stats = [
                {
                    "team_id": home_id,
                    "team_name": home,
                    "total_shots": None,
                    "shots_on_target": None,
                    "corners": None,
                    "yellow_cards": None,
                    "red_cards": None,
                },
                {
                    "team_id": away_id,
                    "team_name": away,
                    "total_shots": None,
                    "shots_on_target": None,
                    "corners": None,
                    "yellow_cards": None,
                    "red_cards": None,
                },
            ]

            save_fixture_bundle(
                fixture=fixture,
                team_stats=team_stats,
                player_stats=[],
                source=source_name,
                integrity_status="validated",
                db_path=db_path,
            )
            saved += 1

        except Exception as exc:
            errors.append({
                "source": source_name,
                "record_id": row.get("match_id") or row.get("id"),
                "error": str(exc),
            })

    return {
        "fixtures_saved": saved,
        "fixtures_skipped": skipped,
        "errors": errors,
    }


def sync_statsbomb(competition=None, season=None, dataset="matches",
                   match_id=None):
    if dataset not in {"matches", "events", "lineups", "three-sixty"}:
        raise PublicSourceError(
            "Dataset StatsBomb inválido: usa matches, events, lineups o three-sixty."
        )

    competitions = catalog_statsbomb()["competitions"]
    selected = competitions

    if competition:
        term = str(competition).casefold()
        selected = [
            c for c in competitions
            if term in str(c.get("competition_name", "")).casefold()
            or term == str(c.get("competition_id", "")).casefold()
        ]

    if not selected:
        raise PublicSourceError("StatsBomb: competición no encontrada.")

    output = []
    errors = []
    files_read = 0

    if dataset == "matches":
        for comp in selected:
            comp_id = comp.get("competition_id")
            season_id = comp.get("season_id")
            season_name = str(comp.get("season_name", ""))
            if season and str(season) not in {str(season_id), season_name}:
                continue
            url = (
                f"{RAW}/hudl/open-data/master/data/matches/"
                f"{comp_id}/{season_id}.json"
            )
            try:
                rows = _get(url, json_response=True)
                if isinstance(rows, list):
                    for row in rows:
                        row["_source"] = "StatsBomb Open Data"
                        row["_competition_id"] = comp_id
                        row["_season_id"] = season_id
                    output.extend(rows)
                    files_read += 1
            except Exception as exc:
                errors.append({"url": url, "error": str(exc)})
    else:
        if not match_id:
            raise PublicSourceError(
                "Para events, lineups y three-sixty debes indicar match_id. "
                "Primero consulta dataset=matches."
            )
        if not str(match_id).isdigit():
            raise PublicSourceError("match_id debe ser numérico.")
        url = (
            f"{RAW}/hudl/open-data/master/data/{dataset}/{match_id}.json"
        )
        try:
            payload = _get(url, json_response=True)
            output = payload if isinstance(payload, list) else [payload]
            for row in output:
                if isinstance(row, dict):
                    row["_source"] = "StatsBomb Open Data"
                    row["_match_id"] = str(match_id)
            files_read = 1
        except Exception as exc:
            errors.append({"url": url, "error": str(exc)})

    history_storage = (
        _persist_source_matches("statsbomb", output)
        if dataset == "matches"
        else {"fixtures_saved": 0, "fixtures_skipped": 0, "errors": []}
    )

    return {
        "source": "statsbomb",
        "dataset": dataset,
        "files_read": files_read,
        "records_count": len(output),
        "errors": errors,
        "records": output,
        "history_storage": history_storage,
    }


def catalog_openfootball():
    tree, truncated = _github_tree("openfootball", "football.json")
    files = [
        x["path"] for x in tree
        if x.get("type") == "blob"
        and re.match(r"^\d{4}-\d{2}/.+\.json$", x.get("path", ""))
    ]
    return {
        "source": "openfootball",
        "available": bool(files),
        "file_count": len(files),
        "tree_truncated": truncated,
        "datasets": sorted(files),
    }


def sync_openfootball(competition=None, season=None):
    tree, truncated = _github_tree("openfootball", "football.json")
    paths = [
        x["path"] for x in tree
        if x.get("type") == "blob"
        and re.match(r"^\d{4}-\d{2}/.+\.json$", x.get("path", ""))
        and _filter_path(x["path"], competition, season, None)
    ]
    if not paths:
        raise PublicSourceError(
            "No se encontraron archivos openfootball con esos filtros. "
            "Consulta /sources/catalog."
        )

    output = []
    errors = []
    for path in paths:
        url = f"{RAW}/openfootball/football.json/master/{path}"
        try:
            payload = _get(url, json_response=True)
            matches = payload.get("matches", []) if isinstance(payload, dict) else []
            if not isinstance(matches, list):
                raise PublicSourceError("El JSON no contiene matches como lista.")
            for row in matches:
                if isinstance(row, dict):
                    row["_source"] = "openfootball"
                    row["_source_file"] = path
            output.extend(matches)
        except Exception as exc:
            errors.append({"file": path, "error": str(exc)})

    history_storage = _persist_source_matches("openfootball", output)

    return {
        "source": "openfootball",
        "files_found": len(paths),
        "files_read": len(paths) - len(errors),
        "records_count": len(output),
        "errors": errors,
        "tree_truncated": truncated,
        "records": output,
        "history_storage": history_storage,
    }


def catalog_football_data():
    # El sitio publica CSV históricos por temporada y división.
    # Se comprueba el índice real antes de anunciar disponibilidad.
    url = "https://www.football-data.co.uk/data.php"
    html = _get(url)
    links = sorted(set(re.findall(
        r"""(?:href=["'])([^"']+\.csv(?:\?[^"']*)?)""",
        html,
        flags=re.IGNORECASE,
    )))
    return {
        "source": "football-data.co.uk",
        "available": bool(links),
        "file_count": len(links),
        "datasets": links,
        "note": "La cobertura depende de temporada y división.",
    }


def sync_football_data(url=None):
    if not url:
        catalog = catalog_football_data()
        if not catalog["available"]:
            raise PublicSourceError(
                "No se pudo descubrir el índice CSV de Football-Data.co.uk. "
                "No se marca como conectado."
            )
        return {
            "source": "football-data.co.uk",
            "files_found": len(catalog["datasets"]),
            "datasets": catalog["datasets"],
            "records": [],
            "records_count": 0,
            "note": "Indica una URL CSV del catálogo para descargar sus registros.",
        }

    if not str(url).startswith("https://www.football-data.co.uk/"):
        raise PublicSourceError("Solo se aceptan CSV del dominio oficial.")
    if not str(url).lower().endswith(".csv"):
        raise PublicSourceError("La URL indicada no termina en .csv.")

    text = _get(url)
    rows = _csv_records(text)
    for row in rows:
        row["_source"] = "Football-Data.co.uk"
        row["_source_file"] = url
        row["_retrieved_at"] = datetime.now(timezone.utc).isoformat()

    history_storage = _persist_source_matches(
        "football-data.co.uk",
        rows,
        url_hint=str(url),
    )

    return {
        "source": "football-data.co.uk",
        "files_read": 1,
        "records_count": len(rows),
        "records": rows,
        "errors": [],
        "history_storage": history_storage,
    }


def get_catalog():
    results = {}
    checks = (
        ("open-matchday", catalog_open_matchday),
        ("statsbomb", catalog_statsbomb),
        ("openfootball", catalog_openfootball),
        ("football-data.co.uk", catalog_football_data),
    )
    for name, function in checks:
        try:
            results[name] = function()
        except Exception as exc:
            results[name] = {
                "source": name,
                "available": False,
                "error": str(exc),
            }
    return {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "sources": results,
    }


def sync_source(source: str, **kwargs):
    """Despacha únicamente argumentos admitidos por cada conector."""
    import inspect

    functions = {
        "open-matchday": sync_open_matchday,
        "openfootball": sync_openfootball,
        "statsbomb": sync_statsbomb,
        "football-data": sync_football_data,
        "understat": sync_understat,
        "fbref": sync_fbref,
    }

    key = str(source or "").strip().lower()
    fn = functions.get(key)
    if fn is None:
        raise ValueError(f"Fuente no admitida: {source}")

    signature = inspect.signature(fn)
    accepts_extra = any(
        p.kind == inspect.Parameter.VAR_KEYWORD
        for p in signature.parameters.values()
    )
    filtered = kwargs if accepts_extra else {
        name: value for name, value in kwargs.items()
        if name in signature.parameters
    }
    return fn(**filtered)


# Compatibilidad con los conectores y pruebas de proveedores.
def _get_text(url):
    return _get(url)


class OpenFootballProvider:
    """Proveedor de resultados y calendarios públicos de openfootball."""

    REPOSITORIES = {"world", "europe"}

    @staticmethod
    def _parse_date_line(line, previous_date=None, base_year=None):
        from datetime import date, datetime

        text = str(line or "").strip()
        patterns = (
            (r"^[A-Za-z]{3}\s+([A-Za-z]{3})\s+(\d{1,2})\s+(\d{4})$", True),
            (r"^[A-Za-z]{3}\s+([A-Za-z]{3})\s+(\d{1,2})$", False),
            (r"^([A-Za-z]{3})\s+(\d{1,2})\s+(\d{4})$", True),
            (r"^([A-Za-z]{3})\s+(\d{1,2})$", False),
        )

        for pattern, has_year in patterns:
            match = re.match(pattern, text, re.IGNORECASE)
            if not match:
                continue
            groups = match.groups()
            if has_year:
                month_name, day_text, year_text = groups[-3:]
                year = int(year_text)
            else:
                month_name, day_text = groups[-2:]
                if previous_date is not None:
                    year = previous_date.year
                elif base_year is not None:
                    year = int(base_year)
                else:
                    return None

            try:
                month = datetime.strptime(month_name.title(), "%b").month
                day = int(day_text)
                parsed = date(year, month, day)

                if (
                    not has_year
                    and previous_date is not None
                    and parsed < previous_date
                    and previous_date.month == 12
                    and month == 1
                ):
                    parsed = date(year + 1, month, day)

                return parsed
            except (ValueError, TypeError):
                return None

        return None

    @staticmethod
    def _metadata(season_file, repository, competition_name=None, country=None):
        filename = str(season_file).rsplit("/", 1)[-1]
        match = re.match(r"^(\d{4}-\d{2})_(.+)\.txt$", filename, re.I)
        season = match.group(1) if match else None
        code = match.group(2).lower() if match else ""

        competition = competition_name
        nation = country

        if not competition and code == "mx1":
            competition = "Liga MX"
        if not nation and code == "mx1":
            nation = "Mexico"

        return competition, nation, season

    @classmethod
    def parse(cls, content, season_file, source_url,
              competition_name=None, country=None):
        lines = str(content or "").splitlines()
        competition, nation, season = cls._metadata(
            season_file, None, competition_name, country
        )

        results = []
        current_round = None
        current_date = None

        for raw_line in lines:
            line = raw_line.strip()
            if not line:
                continue

            if line.startswith(("▪", "=")):
                heading = line.lstrip("▪=").strip()
                if heading:
                    current_round = heading
                continue

            parsed_date = cls._parse_date_line(
                line, current_date,
                int(season[:4]) if season else None
            )
            if parsed_date is not None:
                current_date = parsed_date
                continue

            if current_date is None or " v " not in line:
                continue

            match = re.match(
                r"^(?:(\d{1,2}):(\d{2})\s+)?(.+?)\s+v\s+(.+?)"
                r"(?:\s+(\d{1,2})-(\d{1,2})"
                r"(?:\s+\(\d{1,2}-\d{1,2}\))?)?$",
                line,
            )
            if not match:
                continue

            time_hour, time_minute, home, away, hg, ag = match.groups()
            home = home.strip()
            away = away.strip()

            if not home or not away:
                continue

            home_goals = int(hg) if hg is not None else None
            away_goals = int(ag) if ag is not None else None

            key = (
                f"{current_date.isoformat()}|"
                f"{home.casefold()}|{away.casefold()}"
            )

            results.append({
                "date": current_date.isoformat(),
                "time": (
                    f"{time_hour}:{time_minute}"
                    if time_hour is not None else None
                ),
                "home_team": home,
                "away_team": away,
                "home_goals": home_goals,
                "away_goals": away_goals,
                "source_round": current_round,
                "provider": "openfootball",
                "source_competition": competition,
                "source_country": nation,
                "source_season": season,
                "source_url": source_url,
                "source_match_key": key,
                "statistics": {
                    "home_shots": None,
                    "away_shots": None,
                    "home_shots_on_target": None,
                    "away_shots_on_target": None,
                    "home_corners": None,
                    "away_corners": None,
                },
            })

        return results

    def fetch(self, season_file="north-america/mexico/2024-25_mx1.txt",
              repository="world", competition_name=None, country=None):
        from urllib.parse import quote

        raw_path = str(season_file or "").strip().replace("\\", "/")
        parts = raw_path.split("/")

        if (
            not raw_path
            or raw_path.startswith("/")
            or any(part in {"", ".", ".."} for part in parts)
            or not raw_path.lower().endswith(".txt")
            or any(":" in part for part in parts)
        ):
            return SimpleNamespace(status="invalid_file", data=[])

        repository = str(repository or "").strip().lower()
        if repository not in self.REPOSITORIES:
            return SimpleNamespace(status="invalid_repository", data=[])

        safe_path = "/".join(quote(part, safe="-_.") for part in parts)
        url = (
            "https://raw.githubusercontent.com/"
            f"openfootball/{repository}/master/{safe_path}"
        )

        try:
            content = _get_text(url)
            matches = self.parse(
                content,
                raw_path,
                url,
                competition_name=competition_name,
                country=country,
            )
            return SimpleNamespace(
                status="available",
                data=matches,
                source="openfootball",
                url=url,
                error=None,
            )
        except Exception as exc:
            return SimpleNamespace(
                status="error",
                data=None,
                source="openfootball",
                url=url,
                error=str(exc),
            )



# ===== IMPLEMENTACIONES RECUPERADAS DE LA COPIA ORIGINAL =====
def normalize_match(row: dict, provider: str) -> dict | None:
    """
    Normaliza campos existentes sin inventar estadísticas.
    Admite tanto el esquema Football-Data como open-matchday.
    """
    home = _first(row, 'HomeTeam', 'home_team', 'home', 'Home', 'Home Team', 'team1')
    away = _first(row, 'AwayTeam', 'away_team', 'away', 'Away', 'Away Team', 'team2')
    if not home or not away:
        return None
    date = _first(row, 'Date', 'date', 'match_date')
    normalized_date = _normalize_source_date(date)
    home_goals = _nullable_int(_first(row, 'FTHG', 'ft_home', 'home_goals', 'goals_home', 'HG'))
    away_goals = _nullable_int(_first(row, 'FTAG', 'ft_away', 'away_goals', 'goals_away', 'AG'))
    aliases = {'home_shots': ('HS', 'home_shots'), 'away_shots': ('AS', 'away_shots'), 'home_shots_on_target': ('HST', 'home_target', 'home_shots_on_target'), 'away_shots_on_target': ('AST', 'away_target', 'away_shots_on_target'), 'home_fouls': ('HF', 'home_fouls'), 'away_fouls': ('AF', 'away_fouls'), 'home_corners': ('HC', 'home_corners'), 'away_corners': ('AC', 'away_corners'), 'home_yellow_cards': ('HY', 'home_yellow', 'home_yellow_cards'), 'away_yellow_cards': ('AY', 'away_yellow', 'away_yellow_cards'), 'home_red_cards': ('HR', 'home_red', 'home_red_cards'), 'away_red_cards': ('AR', 'away_red', 'away_red_cards')}
    statistics = {}
    verified_fields = []
    for field, candidates in aliases.items():
        raw_value = _first(row, *candidates)
        parsed = _nullable_int(raw_value)
        if parsed is not None:
            statistics[field] = parsed
            verified_fields.append(field)
    result = {'provider': provider, 'date': normalized_date, 'home_team': str(home).strip(), 'away_team': str(away).strip(), 'home_goals': home_goals, 'away_goals': away_goals, 'statistics': statistics, 'verified_fields': verified_fields, 'source_match_id': _first(row, 'match_id', 'id'), 'source_competition': _first(row, 'competition', 'league', 'div'), 'source_round': _first(row, 'gw', 'round', 'matchday'), 'source_season': _first(row, 'season'), 'source_country': _first(row, 'country'), 'source_result': _first(row, 'res')}
    if normalized_date:
        result['verified_fields'].append('date')
    if home_goals is not None and away_goals is not None:
        result['verified_fields'].append('full_time_score')
    # Identidades canónicas opcionales: no alteran los nombres originales.
    result['home_team_identity'] = resolve_team_identity(
        str(home).strip(), provider, 'liga_mx'
    )
    result['away_team_identity'] = resolve_team_identity(
        str(away).strip(), provider, 'liga_mx'
    )
    return result

class OpenMatchdayProvider:
    BASE = 'https://raw.githubusercontent.com/oladeeayo/open-matchday/master/data'
    COMPETITIONS = {'liga_mx': 'MEX_1_liga-mx', 'expansion': 'MEX_2_liga-expansion'}
    COMPETITION_NAMES = {'liga_mx': 'Liga MX', 'expansion': 'Liga de Expansión MX'}

    def fetch(self, competition: str='liga_mx', season: str='2627', kind: str='results', competition_name: str | None=None, country: str | None=None) -> SourceResult:
        folder = self.COMPETITIONS.get(competition)
        if folder is None:
            if not isinstance(competition, str) or not re.fullmatch('[A-Za-z]{3}_[A-Za-z0-9_-]+', competition):
                return SourceResult('open-matchday', 'invalid_competition', checked_at=time.time(), message='Competición o carpeta no reconocida.')
            folder = competition
        if not re.fullmatch('\\d{4}', str(season)):
            return SourceResult('open-matchday', 'invalid_season', checked_at=time.time(), message='Temporada inválida. Usa cuatro dígitos, por ejemplo 2627.')
        if kind not in {'results', 'fixtures'}:
            return SourceResult('open-matchday', 'invalid_kind', checked_at=time.time(), message='Tipo permitido: results o fixtures.')
        url = f'{self.BASE}/{folder}/{kind}_{season}.csv'
        display_name = competition_name or self.COMPETITION_NAMES.get(competition) or folder
        display_country = country
        if display_country is None and competition in self.COMPETITIONS:
            display_country = 'Mexico'
        try:
            rows = _csv_records(_get_text(url))
            matches = []
            for row in rows:
                item = normalize_match(row, 'open-matchday')
                if item is None:
                    continue
                item['source_competition'] = display_name
                item['source_competition_id'] = folder
                item['source_country'] = display_country
                item['source_season'] = str(season)
                item['source_kind'] = kind
                item['source_url'] = url
                key_parts = (item.get('date'), item.get('home_team'), item.get('away_team'))
                if all(key_parts):
                    item['source_match_key'] = '|'.join((str(value).strip().casefold() for value in key_parts))
                else:
                    item['source_match_key'] = None
                matches.append(item)
            return SourceResult(provider='open-matchday', status='available' if matches else 'empty', records=len(matches), url=url, checked_at=time.time(), message=f'CSV {kind} leído desde {folder}. Los campos ausentes permanecen como None.', data=matches)
        except httpx.HTTPStatusError as error:
            code = error.response.status_code
            return SourceResult(provider='open-matchday', status='unavailable' if code == 404 else 'error', url=url, checked_at=time.time(), message=f'HTTP {code}: archivo no disponible o error remoto.')
        except Exception as error:
            return SourceResult('open-matchday', 'error', url=url, checked_at=time.time(), message=str(error)[:300])

class OpenFootballProvider:
    """
    Parser y conector de archivos Football.TXT de OpenFootball.

    Acepta rutas del catálogo en los repositorios autorizados:
    world, europe y south-america.

    Mantiene la llamada histórica fetch("2024-25_mx1.txt")
    para Liga MX.
    """
    BASE = 'https://raw.githubusercontent.com/openfootball/world/master/north-america/mexico'
    INTERNATIONAL_OPENFOOTBALL_REPOSITORIES = {'world', 'europe', 'south-america'}

    @staticmethod
    def _parse_date_line(line, current_date, initial_year):
        text = line.strip()
        match = re.fullmatch('(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\\s+(\\d{1,2})(?:\\s+(\\d{4}))?', text)
        if not match:
            return None
        month, day, explicit_year = match.groups()
        year = int(explicit_year) if explicit_year else current_date.year if current_date else initial_year
        try:
            candidate = datetime.strptime(f'{year} {month} {day}', '%Y %b %d').date()
        except ValueError:
            return None
        if not explicit_year and current_date and (candidate < current_date) and (current_date.month >= 10) and (candidate.month <= 3):
            try:
                candidate = candidate.replace(year=year + 1)
            except ValueError:
                return None
        return candidate

    @staticmethod
    def parse(content, season_file, url, competition_name=None, country=None):
        records = []
        current_date = None
        current_round = None
        filename = season_file.rsplit('/', 1)[-1]
        season_match = re.match('(20\\d{2}-\\d{2})_', filename)
        season = season_match.group(1) if season_match else None
        year_match = re.match('^(20\\d{2})', filename)
        initial_year = int(year_match.group(1)) if year_match else datetime.now().year
        normalized_path = season_file.replace('\\', '/').lower()
        is_legacy_mexico = normalized_path == filename.lower() and filename.lower().endswith('_mx1.txt') or ('north-america/mexico/' in normalized_path and filename.lower().endswith('_mx1.txt'))
        source_competition = competition_name
        source_country = country
        if is_legacy_mexico:
            if source_competition is None:
                source_competition = 'Liga MX'
            if source_country is None:
                source_country = 'Mexico'
        for raw_line in content.splitlines():
            line = raw_line.strip()
            if not line or line.startswith('#'):
                continue
            if line.startswith('='):
                continue
            if line.startswith('▪') or line.startswith('::'):
                current_round = line[1:].strip() if line.startswith('▪') else line[2:].strip()
                continue
            if ' v ' not in line:
                parsed_date = OpenFootballProvider._parse_date_line(line, current_date, initial_year)
                if parsed_date:
                    current_date = parsed_date
                continue
            parts = re.split('\\s+v\\s+', line, maxsplit=1)
            if len(parts) != 2:
                continue
            left, right = parts
            left_match = re.match('^(?:(\\d{1,2}:\\d{2})\\s+)?(.+?)\\s*$', left.strip())
            if not left_match:
                continue
            match_time = left_match.group(1)
            home_team = left_match.group(2).strip()
            score_match = re.match('^(.*?)\\s+(\\d{1,2})-(\\d{1,2})(?:\\s|$)(.*)$', right.strip())
            if score_match:
                away_team = score_match.group(1).strip()
                home_goals = int(score_match.group(2))
                away_goals = int(score_match.group(3))
                score_details = score_match.group(4).strip()
                result_status = 'finished'
            else:
                away_team = right.strip()
                home_goals = None
                away_goals = None
                score_details = None
                result_status = 'scheduled'
            if not home_team or not away_team:
                continue
            date_value = current_date.isoformat() if current_date else None
            key = None
            if date_value:
                key = f'{date_value}|{home_team.casefold()}|{away_team.casefold()}'
            records.append({'provider': 'openfootball', 'date': date_value, 'time': match_time, 'home_team': home_team, 'away_team': away_team, 'home_goals': home_goals, 'away_goals': away_goals, 'statistics': {'home_shots': None, 'away_shots': None, 'home_shots_on_target': None, 'away_shots_on_target': None, 'home_corners': None, 'away_corners': None, 'home_yellow_cards': None, 'away_yellow_cards': None, 'home_red_cards': None, 'away_red_cards': None}, 'source_competition': source_competition, 'source_country': source_country, 'source_season': season, 'source_round': current_round, 'source_result': result_status, 'source_score_details': score_details, 'source_match_id': None, 'source_match_key': key, 'source_url': url, 'verified_fields': ['home_team', 'away_team', 'source_result'] + (['date'] if date_value else []) + (['home_goals', 'away_goals'] if result_status == 'finished' else [])})
        return records

    def fetch(self, season_file: str='2024-25_mx1.txt', repository: str='world', competition_name: str | None=None, country: str | None=None) -> SourceResult:
        if repository not in self.INTERNATIONAL_OPENFOOTBALL_REPOSITORIES:
            return SourceResult(provider='openfootball', status='invalid_repository', checked_at=time.time(), message='Repositorio no permitido.')
        if not isinstance(season_file, str) or not season_file:
            return SourceResult(provider='openfootball', status='invalid_file', checked_at=time.time(), message='Ruta de archivo no válida.')
        if '\\' in season_file or season_file.startswith('/'):
            return SourceResult(provider='openfootball', status='invalid_file', checked_at=time.time(), message='La ruta debe ser relativa y usar separadores seguros.')
        if '/' not in season_file:
            if repository == 'world' and re.fullmatch('20\\d{2}-\\d{2}_mx1\\.txt', season_file):
                relative_path = f'north-america/mexico/{season_file}'
            else:
                return SourceResult(provider='openfootball', status='invalid_file', checked_at=time.time(), message='Para archivos internacionales indica la ruta relativa descubierta en el catálogo.')
        else:
            relative_path = season_file
        parts = relative_path.split('/')
        if any((part in {'', '.', '..'} for part in parts)) or any((not re.fullmatch('[A-Za-z0-9._-]+', part) for part in parts)) or (not re.fullmatch('20\\d{2}-\\d{2}_.+\\.txt', parts[-1], re.I)):
            return SourceResult(provider='openfootball', status='invalid_file', checked_at=time.time(), message='Ruta o nombre de archivo no válido.')
        url = f'https://raw.githubusercontent.com/openfootball/{repository}/master/{relative_path}'
        try:
            content = _get_text(url)
            records = self.parse(content, relative_path, url, competition_name=competition_name, country=country)
            return SourceResult(provider='openfootball', status='available' if records else 'empty', records=len(records), url=url, checked_at=time.time(), message=f'Archivo Football.TXT leído desde {repository}. No se inventan estadísticas ausentes.', data=records)
        except httpx.HTTPStatusError as error:
            code = error.response.status_code
            return SourceResult(provider='openfootball', status='unavailable' if code == 404 else 'error', url=url, checked_at=time.time(), message=f'HTTP {code}: archivo no disponible o error remoto.')
        except Exception as error:
            return SourceResult(provider='openfootball', status='error', url=url, checked_at=time.time(), message=str(error)[:300])

class StatsBombProvider:
    """
    Adaptador para StatsBomb Open Data.

    Descarga catálogo, partidos, eventos y alineaciones bajo demanda.
    Conserva los objetos originales y añade metadatos de procedencia.
    No genera probabilidades ni supone cobertura de una competición.
    """
    BASE = 'https://raw.githubusercontent.com/statsbomb/open-data/master/data'

    @staticmethod
    def _valid_id(value):
        if isinstance(value, bool):
            return False
        try:
            number = int(value)
        except (TypeError, ValueError, OverflowError):
            return False
        return number > 0 and str(number) == str(value).strip()

    @staticmethod
    def _error_result(url, error):
        if isinstance(error, httpx.HTTPStatusError):
            code = error.response.status_code
            status = 'unavailable' if code == 404 else 'error'
            message = f'HTTP {code}: recurso StatsBomb no disponible o error remoto.'
        else:
            status = 'error'
            message = str(error)[:300]
        return SourceResult(provider='statsbomb', status=status, url=url, checked_at=time.time(), message=message)

    def fetch_competitions(self) -> SourceResult:
        url = f'{self.BASE}/competitions.json'
        try:
            payload = _get_json(url)
            if not isinstance(payload, list) or not all((isinstance(item, dict) for item in payload)):
                raise ValueError('Catálogo de competiciones inesperado.')
            return SourceResult(provider='statsbomb', status='available' if payload else 'empty', records=len(payload), url=url, checked_at=time.time(), message='Catálogo de competiciones y temporadas recibido.', data=payload)
        except Exception as error:
            return self._error_result(url, error)

    def fetch_matches(self, competition_id, season_id) -> SourceResult:
        if not self._valid_id(competition_id) or not self._valid_id(season_id):
            return SourceResult(provider='statsbomb', status='invalid_id', checked_at=time.time(), message='competition_id y season_id deben ser enteros positivos.')
        competition_id = int(competition_id)
        season_id = int(season_id)
        url = f'{self.BASE}/matches/{competition_id}/{season_id}.json'
        try:
            payload = _get_json(url)
            if not isinstance(payload, list) or not all((isinstance(item, dict) for item in payload)):
                raise ValueError('Formato de partidos StatsBomb inesperado.')
            matches = []
            for item in payload:
                match = dict(item)
                match['provider'] = 'statsbomb'
                match['source_competition_id'] = competition_id
                match['source_season_id'] = season_id
                match['source_url'] = url
                matches.append(match)
            return SourceResult(provider='statsbomb', status='available' if matches else 'empty', records=len(matches), url=url, checked_at=time.time(), message=f'{len(matches)} partidos recibidos.', data=matches)
        except Exception as error:
            return self._error_result(url, error)

    def fetch_events(self, match_id) -> SourceResult:
        if not self._valid_id(match_id):
            return SourceResult(provider='statsbomb', status='invalid_id', checked_at=time.time(), message='match_id debe ser un entero positivo.')
        match_id = int(match_id)
        url = f'{self.BASE}/events/{match_id}.json'
        try:
            payload = _get_json(url)
            if not isinstance(payload, list) or not all((isinstance(item, dict) for item in payload)):
                raise ValueError('Formato de eventos StatsBomb inesperado.')
            events = []
            shot_count = 0
            for item in payload:
                event = dict(item)
                event_type = event.get('type')
                type_name = event_type.get('name') if isinstance(event_type, dict) else None
                if type_name == 'Shot':
                    shot_count += 1
                    event['is_shot_event'] = True
                else:
                    event['is_shot_event'] = False
                event['provider'] = 'statsbomb'
                event['source_match_id'] = match_id
                event['source_url'] = url
                events.append(event)
            return SourceResult(provider='statsbomb', status='available' if events else 'empty', records=len(events), url=url, checked_at=time.time(), message=f'{len(events)} eventos recibidos; {shot_count} eventos de tiro (Shot).', data=events)
        except Exception as error:
            return self._error_result(url, error)

    def fetch_lineups(self, match_id) -> SourceResult:
        if not self._valid_id(match_id):
            return SourceResult(provider='statsbomb', status='invalid_id', checked_at=time.time(), message='match_id debe ser un entero positivo.')
        match_id = int(match_id)
        url = f'{self.BASE}/lineups/{match_id}.json'
        try:
            payload = _get_json(url)
            if not isinstance(payload, list) or not all((isinstance(item, dict) for item in payload)):
                raise ValueError('Formato de alineaciones StatsBomb inesperado.')
            lineups = []
            for item in payload:
                lineup = dict(item)
                lineup['provider'] = 'statsbomb'
                lineup['source_match_id'] = match_id
                lineup['source_url'] = url
                lineups.append(lineup)
            return SourceResult(provider='statsbomb', status='available' if lineups else 'empty', records=len(lineups), url=url, checked_at=time.time(), message=f'{len(lineups)} registros de alineación recibidos.', data=lineups)
        except Exception as error:
            return self._error_result(url, error)

class FootballDataProvider:
    """
    Adaptador Football-Data.co.uk.

    fetch_csv mantiene la compatibilidad con URLs HTTPS explícitas.
    fetch_mexico_csv consulta el CSV público de México bajo demanda.
    La política del proveedor limita las descargas automatizadas ligeras
    a un máximo de dos por semana: no programar sondeos frecuentes.
    """
    MEXICO_URL = 'https://www.football-data.co.uk/new/MEX.csv'

    @staticmethod
    def _add_provenance(matches, url):
        for item in matches:
            item['source_url'] = url
            key_parts = (item.get('date'), item.get('home_team'), item.get('away_team'))
            if all(key_parts):
                item['source_match_key'] = '|'.join((str(value).strip().casefold() for value in key_parts))
            else:
                item['source_match_key'] = None
        return matches

    def fetch_csv(self, url: str) -> SourceResult:
        if not isinstance(url, str) or not url.startswith('https://'):
            return SourceResult('football-data', 'invalid_url', checked_at=time.time(), message='Se requiere una URL HTTPS válida.')
        try:
            rows = _csv_records(_get_text(url))
            matches = [item for row in rows if (item := normalize_match(row, 'football-data'))]
            self._add_provenance(matches, url)
            return SourceResult(provider='football-data', status='available' if matches else 'empty', records=len(matches), url=url, checked_at=time.time(), message=f'{len(matches)} registros normalizados de {len(rows)} filas CSV.', data=matches)
        except Exception as error:
            return SourceResult('football-data', 'error', url=url, checked_at=time.time(), message=str(error)[:300])

    def fetch_mexico_csv(self) -> SourceResult:
        """
        Consulta el archivo histórico de Liga MX.
        Ejecutar manualmente y respetar el máximo de dos descargas semanales.
        """
        result = self.fetch_csv(self.MEXICO_URL)
        if result.data:
            for item in result.data:
                item['source_country'] = item.get('source_country') or 'Mexico'
                item['source_competition'] = item.get('source_competition') or 'Liga MX'
        return result

def source_registry() -> list[dict]:
    return [{'name': 'Football-Data.co.uk', 'state': 'connected_verified_limited', 'coverage': 'Liga MX, temporadas 2012/13 a 2026/27; resultados y goles', 'data': ['resultados', 'goles'], 'limitations': ['La muestra mexicana auditada no contiene estadísticas de juego.', 'Descargas sujetas a las condiciones y frecuencia permitidas por el proveedor.']}, {'name': 'StatsBomb Open Data', 'state': 'connected_verified_selective_coverage', 'coverage': 'Catálogo público y muestra auditada: La Liga 2020/21', 'data': ['competiciones', 'partidos', 'eventos', 'eventos_de_tiro', 'alineaciones'], 'limitations': ['Cobertura selectiva; no se confirmó Liga MX.', 'La prueba de eventos y alineaciones corresponde a partidos concretos.', 'Un evento de tiro no equivale automáticamente a tiro a puerta.']}, {'name': 'open-matchday', 'state': 'connected_verified_liga_mx_2026_27', 'coverage': 'Liga MX 2026/27, archivo results auditado', 'data': ['resultados', 'goles', 'tiros', 'tiros_a_puerta', 'faltas', 'corners', 'tarjetas'], 'limitations': ['La verificación corresponde al archivo y temporada consultados.', 'No se verificaron estadísticas individuales de jugadores.']}, {'name': 'openfootball', 'state': 'connected_verified_liga_mx_2024_25', 'coverage': 'Liga MX 2024/25, archivo Football.TXT auditado', 'data': ['calendarios', 'resultados', 'goles'], 'limitations': ['La prueba cubre una temporada concreta.', 'El archivo auditado no contiene estadísticas de juego ni de jugadores.']}, {'name': 'FBref', 'state': 'automated_access_not_enabled', 'coverage': 'No verificada mediante conector autorizado', 'data': [], 'limitations': ['No se habilita extracción automatizada sin autorización y condiciones compatibles.']}, {'name': 'Understat', 'state': 'liga_mx_coverage_not_verified', 'coverage': 'Sin cobertura de Liga MX confirmada', 'data': [], 'limitations': ['No se incorpora un extractor no oficial como fuente verificada.']}, {'name': 'API-Football', 'state': 'existing_integration_preserved', 'coverage': 'Integración existente; cobertura depende de la competición y plan configurados', 'data': ['partidos', 'estadisticas', 'alineaciones', 'jugadores'], 'limitations': ['No se modifica ni se declara una nueva auditoría de esta integración.']}]

def public_sources_status() -> dict:
    return {'sources': source_registry(), 'prediction_integration': False, 'warning': 'Las conexiones verificadas todavía no alimentan el motor de predicción. Falta implementar deduplicación, validación de identidad y calidad, y reglas de cobertura antes de integrar sus datos.'}



# ===== RECUPERACIÓN DE DEDUPLICACIÓN ORIGINAL =====
def _normalize_source_date(value: Any) -> str | None:
    """
    Acepta fechas de calendario inequívocas.
    Rechaza timestamps con zona horaria para no cambiar el día local
    de un partido mediante una conversión temporal no autorizada.
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    for date_format in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(text, date_format).date().isoformat()
        except ValueError:
            continue
    return None

def _identity_text(value: Any) -> str | None:
    """Normaliza texto para comparar identidades sin inventar alias."""
    import unicodedata
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    text = unicodedata.normalize('NFKD', text)
    text = ''.join((char for char in text if not unicodedata.combining(char)))
    text = text.casefold()
    text = re.sub('[^a-z0-9]+', ' ', text)
    text = ' '.join(text.split())
    return text or None

def _identity_competition(value: Any) -> str | None:
    """Unifica únicamente variantes inequívocas de Liga MX."""
    text = _identity_text(value)
    if text is None:
        return None
    compact = text.replace(' ', '')
    if compact in {'ligamx', 'mex1ligamx', 'mexico1ligamx'}:
        return 'liga mx'
    return text

def _identity_season(value: Any) -> str | None:
    """Normaliza temporadas equivalentes, por ejemplo 2627 y 2026/2027."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    compact = re.sub('\\s+', '', text)
    match = re.fullmatch('(20\\d{2})[/\\-](20\\d{2})', compact)
    if match:
        start, end = map(int, match.groups())
        if end == start + 1:
            return f'{start}-{str(end)[-2:]}'
        return f'{start}-{end}'
    match = re.fullmatch('(20\\d{2})[/\\-](\\d{2})', compact)
    if match:
        start = int(match.group(1))
        end = int(match.group(2))
        if end == (start + 1) % 100:
            return f'{start}-{match.group(2)}'
        return None
    match = re.fullmatch('(\\d{2})(\\d{2})', compact)
    if match:
        start = 2000 + int(match.group(1))
        end = int(match.group(2))
        if end == (start + 1) % 100:
            return f'{start}-{match.group(2)}'
        return None
    return _identity_text(compact)

def _identity_date(value: Any) -> str | None:
    """
    Solo compara fechas de calendario inequívocas.
    Los timestamps se dejan sin identificar hasta conocer su zona horaria.
    """
    return _normalize_source_date(value)

def _identity_score(match: dict) -> tuple[int, int] | None:
    """Acepta únicamente marcadores completos y no negativos."""
    values = (match.get('home_goals'), match.get('away_goals'))
    parsed = []
    for value in values:
        if isinstance(value, bool) or value is None:
            return None
        try:
            number = int(str(value).strip())
        except (TypeError, ValueError):
            return None
        if number < 0 or str(value).strip() not in (str(number), f'{number}.0'):
            return None
        parsed.append(number)
    return tuple(parsed)

def _match_identity(match: dict) -> tuple | None:
    """
    Crea una identidad conservadora.

    Requiere fecha válida, competición, temporada y equipos.
    No usa source_match_id como clave global entre proveedores.
    """
    if not isinstance(match, dict):
        return None
    date = _identity_date(match.get('date'))
    competition = _identity_competition(match.get('source_competition') or match.get('competition'))
    season = _identity_season(match.get('source_season') or match.get('season'))
    home = _identity_text(match.get('home_team'))
    away = _identity_text(match.get('away_team'))
    round_name = _identity_text(match.get('source_round') or match.get('round') or match.get('matchday'))
    if not all((date, competition, season, home, away)):
        return None
    if home == away:
        return None
    return (date, competition, season, home, away, round_name)

def deduplicate_matches(matches: list[dict]) -> list[dict]:
    """
    Deduplicación conservadora:
    - La identidad base exige fecha, competición, temporada y equipos.
    - Una ronda conocida se respeta.
    - Una ronda ausente se asocia a la única ronda conocida, si solo hay una.
    - Si hay varias rondas conocidas, los registros sin ronda son ambiguos.
    - Las estadísticas originales permanecen separadas por observación.
    """
    if not isinstance(matches, list):
        raise TypeError('matches debe ser una lista')
    base_groups = {}
    entries = []
    for index, match in enumerate(matches):
        if not isinstance(match, dict):
            entries.append((index, {'identity': None, 'status': 'invalid_observation', 'reason': 'El registro no es un diccionario.', 'observation_count': 1, 'provider_count': 0, 'providers': [], 'scores': [], 'score': None, 'observations': []}))
            continue
        identity = _match_identity(match)
        observation = dict(match)
        provider = str(match.get('provider') or 'unknown').strip() or 'unknown'
        if identity is None:
            score = _identity_score(match)
            entries.append((index, {'identity': None, 'status': 'unidentifiable', 'reason': 'Faltan datos válidos de fecha, competición, temporada o equipos.', 'observation_count': 1, 'provider_count': 1, 'providers': [provider], 'scores': [list(score)] if score is not None else [], 'score': {'home': score[0], 'away': score[1]} if score is not None else None, 'observations': [observation]}))
            continue
        base = identity[:5]
        round_name = identity[5]
        if base not in base_groups:
            base_groups[base] = {'date': identity[0], 'competition': identity[1], 'season': identity[2], 'home_team': identity[3], 'away_team': identity[4], 'round_groups': {}, 'missing_round': []}
        item = (index, observation)
        if round_name:
            groups = base_groups[base]['round_groups']
            if round_name not in groups:
                groups[round_name] = []
            groups[round_name].append(item)
        else:
            base_groups[base]['missing_round'].append(item)
    for base, base_group in base_groups.items():
        round_groups = base_group['round_groups']
        missing = base_group['missing_round']
        known_rounds = list(round_groups)
        if missing and len(known_rounds) == 1:
            round_groups[known_rounds[0]].extend(missing)
            missing = []
        for round_name, observations in round_groups.items():
            entries.append((min((i for i, _ in observations)), {'_identity': {'date': base_group['date'], 'competition': base_group['competition'], 'season': base_group['season'], 'home_team': base_group['home_team'], 'away_team': base_group['away_team'], 'round': round_name}, '_observations': observations}))
        if missing and len(known_rounds) > 1:
            for index, observation in missing:
                provider = str(observation.get('provider') or 'unknown').strip() or 'unknown'
                score = _identity_score(observation)
                entries.append((index, {'identity': {'date': base_group['date'], 'competition': base_group['competition'], 'season': base_group['season'], 'home_team': base_group['home_team'], 'away_team': base_group['away_team'], 'round': None}, 'status': 'ambiguous_round', 'reason': 'Hay varias rondas conocidas para este partido; no es seguro asignar el registro sin ronda.', 'observation_count': 1, 'provider_count': 1, 'providers': [provider], 'scores': [list(score)] if score is not None else [], 'score': {'home': score[0], 'away': score[1]} if score is not None else None, 'same_provider_duplicates': False, 'provider_observation_counts': {provider: 1}, 'duplicate_observation_counts': {}, 'observations': [observation]}))
        elif missing:
            entries.append((min((i for i, _ in missing)), {'_identity': {'date': base_group['date'], 'competition': base_group['competition'], 'season': base_group['season'], 'home_team': base_group['home_team'], 'away_team': base_group['away_team'], 'round': None}, '_observations': missing}))
    finalized = []
    for index, item in entries:
        if '_identity' not in item:
            finalized.append((index, item))
            continue
        observations_with_index = item['_observations']
        observations_with_index.sort(key=lambda pair: pair[0])
        observations = [observation for _, observation in observations_with_index]
        counts = {}
        for observation in observations:
            provider = str(observation.get('provider') or 'unknown').strip() or 'unknown'
            counts[provider] = counts.get(provider, 0) + 1
        providers = sorted(counts)
        duplicate_counts = {provider: count - 1 for provider, count in counts.items() if count > 1}
        same_provider_duplicates = bool(duplicate_counts)
        scores = sorted({score for observation in observations if (score := _identity_score(observation)) is not None})
        if len(scores) > 1:
            status = 'conflict'
            score_result = None
        elif len(observations) > 1 and len(providers) == 1:
            status = 'duplicate'
            score_result = {'home': scores[0][0], 'away': scores[0][1]} if scores else None
        elif len(observations) > 1:
            status = 'matched'
            score_result = {'home': scores[0][0], 'away': scores[0][1]} if scores else None
        else:
            status = 'unique'
            score_result = {'home': scores[0][0], 'away': scores[0][1]} if scores else None
        finalized.append((index, {'identity': item['_identity'], 'status': status, 'observation_count': len(observations), 'provider_count': len(providers), 'same_provider_duplicates': same_provider_duplicates, 'provider_observation_counts': counts, 'duplicate_observation_counts': duplicate_counts, 'providers': providers, 'scores': [list(score) for score in scores], 'score': score_result, 'observations': observations}))
    finalized.sort(key=lambda pair: pair[0])
    return [item for _, item in finalized]



# ===== DEPENDENCIAS RECUPERADAS DEL RESPALDO ORIGINAL =====
@dataclass
class SourceResult:
    provider: str
    status: str
    records: int = 0
    url: str | None = None
    checked_at: float = 0
    message: str | None = None
    data: list[dict[str, Any]] | None = None

    def public_dict(self):
        result = asdict(self)
        result.pop('data', None)
        return result

def _get_json(url: str) -> Any:
    response = httpx.get(url, timeout=TIMEOUT, follow_redirects=True, headers={'User-Agent': 'PredictorDeportivoIA/1.0'})
    response.raise_for_status()
    return response.json()

def _first(row: dict, *names):
    normalized = {str(key).strip().casefold(): value for key, value in row.items()}
    for name in names:
        value = normalized.get(name.casefold())
        if value not in (None, ''):
            return value
    return None

def _nullable_int(value):
    """Convierte números reales; los vacíos y valores inválidos quedan None."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        number = float(text)
        if not number.is_integer():
            return None
        return int(number)
    except (TypeError, ValueError):
        return None
