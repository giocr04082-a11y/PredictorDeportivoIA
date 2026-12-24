"""Almacenamiento histórico verificable de ESPN mediante SQLite."""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_DB_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "espn_history.sqlite3"
)

TEAM_METRICS = (
    "total_shots",
    "shots_on_target",
    "corners",
    "yellow_cards",
    "red_cards",
)

PLAYER_METRICS = (
    "total_shots",
    "shots_on_target",
)


def _database_path(db_path=None):
    return Path(db_path) if db_path is not None else DEFAULT_DB_PATH


def _connect(db_path=None):
    path = _database_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(str(path))
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _identifier(value, field):
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{field} no es válido")

    result = str(value).strip()
    if not result:
        raise ValueError(f"{field} no puede estar vacío")

    return result


def _optional_int(value, field):
    if value is None:
        return None

    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field} debe ser un entero o None")

    if value < 0:
        raise ValueError(f"{field} no puede ser negativo")

    return value


def init_database(db_path=None):
    """Crea las tablas sin borrar los registros existentes."""
    connection = _connect(db_path)

    try:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS fixtures (
                fixture_id TEXT PRIMARY KEY,
                event_date TEXT,
                season INTEGER,
                competition TEXT,
                home_team_id TEXT NOT NULL,
                home_team_name TEXT,
                away_team_id TEXT NOT NULL,
                away_team_name TEXT,
                home_score INTEGER,
                away_score INTEGER,
                referee TEXT,
                status TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS team_fixture_stats (
                fixture_id TEXT NOT NULL,
                team_id TEXT NOT NULL,
                team_name TEXT,
                total_shots INTEGER,
                shots_on_target INTEGER,
                corners INTEGER,
                yellow_cards INTEGER,
                red_cards INTEGER,
                PRIMARY KEY (fixture_id, team_id),
                FOREIGN KEY (fixture_id)
                    REFERENCES fixtures(fixture_id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS player_fixture_stats (
                fixture_id TEXT NOT NULL,
                player_id TEXT NOT NULL,
                player_name TEXT,
                team_id TEXT NOT NULL,
                appearances INTEGER NOT NULL
                    CHECK (appearances IN (0, 1)),
                minutes_played INTEGER,
                total_shots INTEGER,
                shots_on_target INTEGER,
                PRIMARY KEY (fixture_id, player_id),
                FOREIGN KEY (fixture_id)
                    REFERENCES fixtures(fixture_id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS data_sources (
                fixture_id TEXT NOT NULL,
                source_name TEXT NOT NULL,
                collected_at TEXT NOT NULL,
                integrity_status TEXT NOT NULL,
                PRIMARY KEY (fixture_id, source_name),
                FOREIGN KEY (fixture_id)
                    REFERENCES fixtures(fixture_id)
                    ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_fixtures_date
                ON fixtures(event_date);

            CREATE INDEX IF NOT EXISTS idx_team_stats_team
                ON team_fixture_stats(team_id, fixture_id);

            CREATE INDEX IF NOT EXISTS idx_player_stats_player
                ON player_fixture_stats(player_id, fixture_id);
        """)
        # Migración compatible: conserva todos los registros existentes.
        columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(player_fixture_stats)"
            ).fetchall()
        }
        if "minutes_played" not in columns:
            connection.execute(
                "ALTER TABLE player_fixture_stats ADD COLUMN minutes_played INTEGER"
            )
            connection.commit()
    finally:
        connection.close()


def save_fixture_bundle(
    fixture,
    team_stats,
    player_stats,
    source="ESPN",
    integrity_status="validated",
    db_path=None,
):
    """
    Guarda un partido y sus estadísticas en una sola transacción.

    Los registros de equipo y jugador se reemplazan como conjunto
    para ese partido. Los datos faltantes permanecen como NULL.
    """
    if not isinstance(fixture, dict):
        raise ValueError("fixture debe ser un diccionario")

    if not isinstance(team_stats, list):
        raise ValueError("team_stats debe ser una lista")

    if not isinstance(player_stats, list):
        raise ValueError("player_stats debe ser una lista")

    fixture_id = _identifier(fixture.get("fixture_id"), "fixture_id")
    home_id = _identifier(fixture.get("home_team_id"), "home_team_id")
    away_id = _identifier(fixture.get("away_team_id"), "away_team_id")

    if home_id == away_id:
        raise ValueError("Los equipos local y visitante deben ser distintos")

    season = _optional_int(fixture.get("season"), "season")
    home_score = _optional_int(fixture.get("home_score"), "home_score")
    away_score = _optional_int(fixture.get("away_score"), "away_score")

    if season is not None and season < 1900:
        raise ValueError("season no es válida")

    normalized_teams = []
    seen_teams = set()

    for row in team_stats:
        if not isinstance(row, dict):
            raise ValueError("Cada estadística de equipo debe ser un diccionario")

        team_id = _identifier(row.get("team_id"), "team_id")

        if team_id in seen_teams:
            raise ValueError(f"Equipo duplicado: {team_id}")

        seen_teams.add(team_id)

        metrics = [
            _optional_int(row.get(metric), metric)
            for metric in TEAM_METRICS
        ]

        team_name = row.get("team_name")
        if not isinstance(team_name, str) or not team_name.strip():
            raise ValueError("Cada equipo debe tener un nombre válido")

        # No aceptar equipos adicionales ni omitir local/visitante.
        normalized_teams.append((
            fixture_id,
            team_id,
            team_name.strip(),
            *metrics,
        ))

        # Rechazar contradicciones en las métricas colectivas.
        values = dict(zip(TEAM_METRICS, metrics))
        shots = values.get("total_shots")
        shots_on_target = values.get("shots_on_target")
        if (
            shots is not None
            and shots_on_target is not None
            and shots_on_target > shots
        ):
            raise ValueError(
                f"Tiros a puerta superiores a tiros totales: {team_id}"
            )

    if seen_teams != {home_id, away_id}:
        raise ValueError(
            "team_stats debe contener exactamente al equipo local "
            "y al visitante, sin duplicados ni equipos adicionales"
        )

    normalized_players = []
    seen_players = set()

    for row in player_stats:
        if not isinstance(row, dict):
            raise ValueError("Cada estadística de jugador debe ser un diccionario")

        player_id = _identifier(row.get("player_id"), "player_id")
        team_id = _identifier(row.get("team_id"), "team_id")

        if team_id not in {home_id, away_id}:
            raise ValueError(
                f"El jugador {player_id} pertenece a un equipo "
                "que no participa en este partido"
            )

        player_name = row.get("player_name")
        if not isinstance(player_name, str) or not player_name.strip():
            raise ValueError(
                f"El jugador {player_id} no tiene un nombre válido"
            )

        if player_id in seen_players:
            raise ValueError(f"Jugador duplicado: {player_id}")

        seen_players.add(player_id)

        appearances = row.get("appearances")
        if (
            isinstance(appearances, bool)
            or not isinstance(appearances, int)
            or appearances not in (0, 1)
        ):
            raise ValueError("appearances debe ser 0 o 1")

        minutes_played = _optional_int(
            row.get("minutes_played"), "minutes_played"
        )
        if minutes_played is not None and minutes_played > 130:
            raise ValueError("minutes_played no puede superar 130")

        if appearances == 0 and minutes_played is not None and minutes_played > 0:
            raise ValueError(
                "Un jugador sin aparición no puede tener minutos jugados"
            )
        if appearances == 1 and minutes_played == 0:
            raise ValueError(
                "Un jugador con aparición no puede tener cero minutos"
            )

        metrics = [
            _optional_int(row.get(metric), metric)
            for metric in PLAYER_METRICS
        ]

        player_values = dict(zip(PLAYER_METRICS, metrics))
        shots = player_values.get("total_shots")
        shots_on_target = player_values.get("shots_on_target")

        if (
            shots is not None
            and shots_on_target is not None
            and shots_on_target > shots
        ):
            raise ValueError(
                f"Tiros a puerta superiores a tiros totales: {player_id}"
            )

        normalized_players.append((
            fixture_id,
            player_id,
            player_name.strip(),
            team_id,
            appearances,
            minutes_played,
            *metrics,
        ))

    source = _identifier(source, "source")
    integrity_status = _identifier(
        integrity_status, "integrity_status"
    )

    collected_at = datetime.now(timezone.utc).isoformat()

    init_database(db_path)
    connection = _connect(db_path)

    try:
        with connection:
            connection.execute("""
                INSERT INTO fixtures (
                    fixture_id, event_date, season, competition,
                    home_team_id, home_team_name,
                    away_team_id, away_team_name,
                    home_score, away_score, referee, status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(fixture_id) DO UPDATE SET
                    event_date = excluded.event_date,
                    season = excluded.season,
                    competition = excluded.competition,
                    home_team_id = excluded.home_team_id,
                    home_team_name = excluded.home_team_name,
                    away_team_id = excluded.away_team_id,
                    away_team_name = excluded.away_team_name,
                    home_score = excluded.home_score,
                    away_score = excluded.away_score,
                    referee = excluded.referee,
                    status = excluded.status
            """, (
                fixture_id,
                fixture.get("event_date"),
                season,
                fixture.get("competition"),
                home_id,
                fixture.get("home_team_name"),
                away_id,
                fixture.get("away_team_name"),
                home_score,
                away_score,
                fixture.get("referee"),
                fixture.get("status"),
                collected_at,
            ))

            connection.execute(
                "DELETE FROM team_fixture_stats WHERE fixture_id = ?",
                (fixture_id,),
            )

            connection.executemany("""
                INSERT INTO team_fixture_stats (
                    fixture_id, team_id, team_name,
                    total_shots, shots_on_target, corners,
                    yellow_cards, red_cards
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, normalized_teams)

            # Un lote vacío significa que esta fuente no aportó
            # estadísticas individuales nuevas. No borrar el historial
            # individual verificado que ya existe para el partido.
            # Un lote no vacío ya fue validado completamente arriba:
            # en ese caso sí reemplazamos el conjunto anterior.
            if normalized_players:
                connection.execute(
                    "DELETE FROM player_fixture_stats WHERE fixture_id = ?",
                    (fixture_id,),
                )

                connection.executemany("""
                    INSERT INTO player_fixture_stats (
                        fixture_id, player_id, player_name,
                        team_id, appearances, minutes_played,
                        total_shots, shots_on_target
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, normalized_players)

            connection.execute("""
                INSERT INTO data_sources (
                    fixture_id, source_name, collected_at, integrity_status
                )
                VALUES (?, ?, ?, ?)
                ON CONFLICT(fixture_id, source_name) DO UPDATE SET
                    collected_at = excluded.collected_at,
                    integrity_status = excluded.integrity_status
            """, (
                fixture_id,
                source,
                collected_at,
                integrity_status,
            ))

    finally:
        connection.close()

    return {
        "fixture_id": fixture_id,
        "teams_saved": len(normalized_teams),
        "players_saved": len(normalized_players),
        "source": source,
        "integrity_status": integrity_status,
    }


def get_fixture_bundle(fixture_id, db_path=None):
    """Recupera el partido, equipos, jugadores y procedencia."""
    fixture_id = _identifier(fixture_id, "fixture_id")

    init_database(db_path)
    connection = _connect(db_path)

    try:
        fixture = connection.execute(
            "SELECT * FROM fixtures WHERE fixture_id = ?",
            (fixture_id,),
        ).fetchone()

        if fixture is None:
            return None

        teams = connection.execute("""
            SELECT * FROM team_fixture_stats
            WHERE fixture_id = ?
            ORDER BY team_id
        """, (fixture_id,)).fetchall()

        players = connection.execute("""
            SELECT * FROM player_fixture_stats
            WHERE fixture_id = ?
            ORDER BY player_id
        """, (fixture_id,)).fetchall()

        sources = connection.execute("""
            SELECT * FROM data_sources
            WHERE fixture_id = ?
            ORDER BY source_name
        """, (fixture_id,)).fetchall()

        return {
            "fixture": dict(fixture),
            "teams": [dict(row) for row in teams],
            "players": [dict(row) for row in players],
            "sources": [dict(row) for row in sources],
        }
    finally:
        connection.close()


def get_database_counts(db_path=None):
    """Devuelve los totales almacenados en cada tabla."""
    init_database(db_path)
    connection = _connect(db_path)

    try:
        tables = (
            "fixtures",
            "team_fixture_stats",
            "player_fixture_stats",
            "data_sources",
        )

        return {
            table: connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in tables
        }
    finally:
        connection.close()
