"""Historial individual verificado desde SQLite Open-Matchday."""

import sqlite3
from pathlib import Path


MINIMUM_MATCHES = 10
DATABASE = Path(__file__).resolve().parents[4] / "data" / "espn_history.sqlite3"


def collect_open_matchday_player_history(
    player_id,
    team_id,
    season=None,
    competition=None,
    database_path=None,
    last=30,
):
    if not isinstance(player_id, str) or not player_id.strip():
        return {"status": "invalid_identity", "history": [], "matches": 0}

    if not isinstance(team_id, str) or not team_id.strip():
        return {"status": "invalid_team", "history": [], "matches": 0}

    if isinstance(last, bool) or not isinstance(last, int) or last < MINIMUM_MATCHES:
        return {"status": "invalid_limit", "history": [], "matches": 0}

    db = Path(database_path) if database_path else DATABASE
    if not db.exists():
        return {"status": "database_unavailable", "history": [], "matches": 0}

    query = """
        SELECT
            p.fixture_id,
            p.player_id,
            p.player_name,
            p.team_id,
            p.appearances,
            p.total_shots,
            p.shots_on_target,
            p.minutes_played,
            f.event_date,
            f.season,
            f.competition,
            f.status
        FROM player_fixture_stats AS p
        JOIN fixtures AS f
          ON CAST(f.fixture_id AS TEXT) = CAST(p.fixture_id AS TEXT)
        WHERE p.player_id = ?
          AND p.team_id = ?
          AND f.status = 'FT'
          AND p.appearances = 1
          AND p.minutes_played BETWEEN 1 AND 130
          AND p.total_shots IS NOT NULL
          AND p.total_shots >= 0
          AND p.shots_on_target IS NOT NULL
          AND p.shots_on_target BETWEEN 0 AND p.total_shots
          AND EXISTS (
              SELECT 1
              FROM data_sources AS d
              WHERE CAST(d.fixture_id AS TEXT) = CAST(f.fixture_id AS TEXT)
                AND d.source_name = 'open-matchday'
                AND d.integrity_status = 'validated'
          )
        ORDER BY f.event_date DESC
        LIMIT ?
    """

    params = [player_id.strip(), team_id.strip(), last]

    if season is not None:
        query = query.replace(
            "AND f.status = 'FT'",
            "AND f.status = 'FT' AND f.season = ?",
        )
        params.insert(2, season)

    if competition is not None:
        query = query.replace(
            "AND f.status = 'FT'",
            "AND f.status = 'FT' AND f.competition = ?",
        )
        params.insert(2, competition)

    try:
        with sqlite3.connect(str(db)) as conn:
            rows = conn.execute(query, params).fetchall()
    except sqlite3.Error:
        return {"status": "database_error", "history": [], "matches": 0}

    history = []
    seen = set()

    for row in rows:
        (
            fixture_id, stored_player_id, player_name, stored_team_id,
            appearances, shots, sot, minutes, event_date,
            stored_season, stored_competition, status,
        ) = row

        if fixture_id in seen:
            continue
        seen.add(fixture_id)

        if stored_player_id != player_id or stored_team_id != team_id:
            continue
        if appearances != 1 or status != "FT":
            continue
        if not isinstance(minutes, int) or not 1 <= minutes <= 130:
            continue
        if not isinstance(shots, int) or shots < 0:
            continue
        if not isinstance(sot, int) or sot < 0 or sot > shots:
            continue

        history.append({
            "fixture_id": fixture_id,
            "player_id": stored_player_id,
            "player_name": player_name,
            "team_id": stored_team_id,
            "total_shots": shots,
            "shots_on_target": sot,
            "minutes_played": minutes,
            "event_date": event_date,
            "season": stored_season,
            "competition": stored_competition,
            "source": "open-matchday",
        })

    if len(history) < MINIMUM_MATCHES:
        return {
            "status": "insufficient_history",
            "history": history,
            "matches": len(history),
            "required": MINIMUM_MATCHES,
        }

    return {
        "status": "available",
        "history": history,
        "matches": len(history),
        "source": "open-matchday",
    }


def resolve_open_matchday_player_identity(
    player_name,
    team_name,
    season=2026,
    competition="MEX_1_liga-mx",
    database_path=None,
):
    """Resuelve una identidad nativa solo si jugador y equipo coinciden de forma única."""
    import re
    import sqlite3
    import unicodedata
    from pathlib import Path

    def normalize(value):
        value = unicodedata.normalize("NFKD", str(value or ""))
        value = "".join(c for c in value if not unicodedata.combining(c))
        return re.sub(r"[^a-z0-9]", "", value.casefold())

    player_key = normalize(player_name)
    team_key = normalize(team_name)

    if not player_key or not team_key:
        return {"status": "invalid_identity"}

    db_path = Path(database_path) if database_path else DATABASE
    if not db_path.exists():
        return {"status": "database_unavailable"}

    connection = None
    try:
        connection = sqlite3.connect(
            f"file:{db_path.resolve()}?mode=ro",
            uri=True,
            timeout=10,
        )
        connection.row_factory = sqlite3.Row

        rows = connection.execute(
            """
            SELECT DISTINCT
                p.player_id,
                p.team_id,
                p.player_name,
                CASE
                    WHEN p.team_id = f.home_team_id THEN f.home_team_name
                    WHEN p.team_id = f.away_team_id THEN f.away_team_name
                    ELSE NULL
                END AS matched_team_name
            FROM player_fixture_stats AS p
            JOIN fixtures AS f
                ON CAST(f.fixture_id AS TEXT) = CAST(p.fixture_id AS TEXT)
            WHERE f.season = ?
              AND f.competition = ?
              AND f.status = 'FT'
              AND p.appearances = 1
              AND p.minutes_played BETWEEN 1 AND 130
              AND p.player_name IS NOT NULL
              AND p.player_id IS NOT NULL
              AND p.team_id IS NOT NULL
              AND EXISTS (
                  SELECT 1
                  FROM data_sources AS ds
                  WHERE CAST(ds.fixture_id AS TEXT) = CAST(f.fixture_id AS TEXT)
                    AND ds.source_name = 'open-matchday'
                    AND ds.integrity_status = 'validated'
              )
            """,
            (season, competition),
        ).fetchall()

        identities = set()
        for row in rows:
            if normalize(row["player_name"]) != player_key:
                continue
            if normalize(row["matched_team_name"]) != team_key:
                continue

            native_player_id = str(row["player_id"]).strip()
            native_team_id = str(row["team_id"]).strip()

            if native_player_id and native_team_id:
                identities.add((native_player_id, native_team_id))

        if not identities:
            return {"status": "identity_not_found"}

        if len(identities) != 1:
            return {
                "status": "identity_ambiguous",
                "candidate_count": len(identities),
            }

        native_player_id, native_team_id = next(iter(identities))
        return {
            "status": "available",
            "player_id": native_player_id,
            "team_id": native_team_id,
            "source": "open-matchday",
        }

    except Exception as exc:
        return {
            "status": "database_error",
            "reason": str(exc),
        }
    finally:
        if connection is not None:
            connection.close()
