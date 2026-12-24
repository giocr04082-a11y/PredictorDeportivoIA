from app.services.entity_identity import canonical_team_key
from app.services.apisports_client import APISportsClient


class FootballDataService:
    def __init__(self, client=None):
        self.client = client or APISportsClient()

    def get_fixtures(
        self,
        league_id: int,
        season: int,
        date: str | None = None,
        team_id: int | None = None,
        last: int | None = None,
        status: str | None = None,
        page: int | None = None,
    ):
        if league_id <= 0:
            raise ValueError("El ID de la liga debe ser positivo.")

        if season < 2000:
            raise ValueError("La temporada no es válida.")

        params = {
            "league": league_id,
            "season": season,
        }

        if date is not None:
            params["date"] = date

        if team_id is not None:
            if team_id <= 0:
                raise ValueError("El ID del equipo debe ser positivo.")
            params["team"] = team_id

        if last is not None:
            if (
                isinstance(last, bool)
                or not isinstance(last, int)
                or last <= 0
                or last > 99
            ):
                raise ValueError(
                    "La cantidad de partidos debe ser un entero entre 1 y 99."
                )
            params["last"] = last

        if status is not None:
            if not isinstance(status, str) or not status.strip():
                raise ValueError("El estado de los partidos no es válido.")
            params["status"] = status.strip()

        if page is not None:
            if isinstance(page, bool) or not isinstance(page, int) or page <= 0:
                raise ValueError("La página debe ser un entero positivo.")
            params["page"] = page

        return self.client.get("fixtures", params)

    def get_referee_fixture_ids(
        self,
        league_id: int,
        season: int,
        referee: str,
        before_date: str,
        max_matches: int = 20,
    ):
        from datetime import date as date_type

        self._validate_positive_id(league_id, "liga")
        self._validate_season(season)

        if not isinstance(referee, str) or not referee.strip():
            raise ValueError("El nombre del árbitro no puede estar vacío.")

        if not isinstance(before_date, str):
            raise ValueError("La fecha límite debe tener formato YYYY-MM-DD.")

        try:
            cutoff_date = date_type.fromisoformat(before_date)
        except ValueError:
            raise ValueError(
                "La fecha límite debe tener formato YYYY-MM-DD."
            ) from None

        if (
            isinstance(max_matches, bool)
            or not isinstance(max_matches, int)
            or max_matches <= 0
            or max_matches > 99
        ):
            raise ValueError(
                "La cantidad de partidos debe estar entre 1 y 99."
            )

        target_referee = " ".join(referee.split()).casefold()

        # Verificar la integridad de todas las páginas antes de usar el historial.
        all_items = []
        expected_total_pages = None
        page = 1

        while True:
            result = self.get_fixtures(
                league_id=league_id,
                season=season,
                page=page,
            )

            if not isinstance(result, dict):
                return None

            response = result.get("response")
            paging = result.get("paging")
            results_count = result.get("results")

            if not isinstance(response, list) or not isinstance(paging, dict):
                return None

            current = paging.get("current")
            total = paging.get("total")

            if (
                isinstance(current, bool)
                or not isinstance(current, int)
                or current != page
                or isinstance(total, bool)
                or not isinstance(total, int)
                or total < 1
                or total > 20
                or isinstance(results_count, bool)
                or not isinstance(results_count, int)
                or results_count != len(response)
            ):
                return None

            if expected_total_pages is None:
                expected_total_pages = total
            elif total != expected_total_pages:
                return None

            all_items.extend(response)

            if page == expected_total_pages:
                break

            page += 1

        response = all_items
        completed_statuses = {"FT", "AET", "PEN"}
        fixtures = []
        seen_ids = set()

        for item in response:
            if not isinstance(item, dict):
                continue

            fixture = item.get("fixture")
            if not isinstance(fixture, dict):
                continue

            fixture_id = fixture.get("id")
            status = fixture.get("status")
            fixture_date = fixture.get("date")
            fixture_referee = fixture.get("referee")

            if (
                isinstance(fixture_id, bool)
                or not isinstance(fixture_id, int)
                or fixture_id <= 0
                or fixture_id in seen_ids
                or not isinstance(status, dict)
                or status.get("short") not in completed_statuses
                or not isinstance(fixture_date, str)
                or not isinstance(fixture_referee, str)
                or not fixture_referee.strip()
            ):
                continue

            try:
                match_date = date_type.fromisoformat(fixture_date[:10])
            except ValueError:
                continue

            normalized_referee = " ".join(
                fixture_referee.split()
            ).casefold()

            if (
                normalized_referee != target_referee
                or match_date >= cutoff_date
            ):
                continue

            seen_ids.add(fixture_id)
            fixtures.append({
                "fixture_id": fixture_id,
                "date": fixture_date,
                "referee": fixture_referee.strip(),
            })

        fixtures.sort(
            key=lambda item: item["date"],
            reverse=True,
        )

        return fixtures[:max_matches]


    def get_recent_team_form(
        self,
        league_id: int,
        season: int,
        team_id: int,
        last: int = 5,
    ) -> list[dict]:
        from datetime import datetime, timezone, timedelta
        import re
        import sqlite3
        import unicodedata
        from pathlib import Path

        if isinstance(team_id, bool) or not isinstance(team_id, int) or team_id <= 0:
            raise ValueError("team_id must be a positive integer")
        if isinstance(last, bool) or not isinstance(last, int) or not 1 <= last <= 99:
            raise ValueError("last must be an integer between 1 and 99")

        def parse_date(value):
            if not isinstance(value, str) or not value.strip():
                return None
            try:
                parsed = datetime.fromisoformat(
                    value.strip().replace("Z", "+00:00")
                )
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)
                return parsed.astimezone(timezone.utc)
            except ValueError:
                return None

        def normalize_name(value):
            if not isinstance(value, str):
                return ""
            value = unicodedata.normalize("NFKD", value)
            value = "".join(
                char for char in value
                if not unicodedata.combining(char)
            )
            return re.sub(r"[^a-z0-9]+", "", value.casefold())

        accepted = []
        seen_ids = set()
        seen_fallback = set()

        # 1. Fuente principal: API-Football.
        try:
            response = self.get_fixtures(
                league_id=league_id,
                season=season,
                team_id=team_id,
                last=last,
                status="FT-AET-PEN",
            )
        except Exception:
            response = []

        if isinstance(response, dict):
            response = response.get("response", [])
        if not isinstance(response, list):
            response = []

        for index, item in enumerate(response):
            if not isinstance(item, dict):
                continue

            fixture = item.get("fixture")
            teams = item.get("teams")
            goals = item.get("goals")

            if not isinstance(fixture, dict):
                continue
            if not isinstance(teams, dict) or not isinstance(goals, dict):
                continue

            status_data = fixture.get("status")
            status = (
                status_data.get("short")
                if isinstance(status_data, dict)
                else None
            )
            if status not in ("FT", "AET", "PEN"):
                continue

            home = teams.get("home")
            away = teams.get("away")
            if not isinstance(home, dict) or not isinstance(away, dict):
                continue

            home_id = home.get("id")
            away_id = away.get("id")
            home_goals = goals.get("home")
            away_goals = goals.get("away")

            if any(
                isinstance(value, bool)
                or not isinstance(value, int)
                or value <= 0
                for value in (home_id, away_id)
            ):
                continue
            if home_id == away_id or team_id not in (home_id, away_id):
                continue
            if any(
                isinstance(value, bool)
                or not isinstance(value, int)
                or value < 0
                for value in (home_goals, away_goals)
            ):
                continue

            fixture_id = fixture.get("id")
            valid_id = (
                isinstance(fixture_id, int)
                and not isinstance(fixture_id, bool)
                and fixture_id > 0
            )

            date_key = parse_date(fixture.get("date"))
            fallback_key = (
                (date_key, home_id, away_id)
                if date_key is not None
                else None
            )

            if valid_id and fixture_id in seen_ids:
                continue
            if (
                not valid_id
                and fallback_key is not None
                and fallback_key in seen_fallback
            ):
                continue

            if valid_id:
                seen_ids.add(fixture_id)
            elif fallback_key is not None:
                seen_fallback.add(fallback_key)

            if team_id == home_id:
                team_goals, opponent_goals = home_goals, away_goals
                team_name = home.get("name")
                opponent_name = away.get("name")
            else:
                team_goals, opponent_goals = away_goals, home_goals
                team_name = away.get("name")
                opponent_name = home.get("name")

            accepted.append({
                "team_goals": team_goals,
                "opponent_goals": opponent_goals,
                "_date": date_key,
                "_index": index,
                "_team_name": team_name,
                "_opponent_name": opponent_name,
                "_source": "api-football",
            })

        # 2. Fuente complementaria: OpenFootball.
        # Solo Liga MX y solo registros con procedencia validada.
        if league_id == 262:
            try:
                catalog = self.get_teams(league_id, season)
                if isinstance(catalog, dict):
                    catalog = catalog.get("response", [])
                if not isinstance(catalog, list):
                    catalog = []

                official_team_name = None

                for item in catalog:
                    if not isinstance(item, dict):
                        continue
                    team = item.get("team", item)
                    if not isinstance(team, dict):
                        continue

                    if team.get("id") == team_id:
                        official_team_name = team.get("name")
                        break

                if official_team_name:
                    target_name = canonical_team_key(official_team_name, "api-football")
                    database = (
                        Path(__file__).resolve().parents[2]
                        / "data"
                        / "espn_history.sqlite3"
                    )

                    if database.exists():
                        with sqlite3.connect(database) as connection:
                            connection.row_factory = sqlite3.Row
                            rows = connection.execute("""
                                SELECT
                                    f.fixture_id,
                                    f.event_date,
                                    f.home_team_name,
                                    f.away_team_name,
                                    f.home_score,
                                    f.away_score,
                                    f.season
                                FROM fixtures f
                                INNER JOIN data_sources d
                                    ON d.fixture_id = f.fixture_id
                                WHERE d.source_name = 'openfootball'
                                  AND d.integrity_status = 'validated'
                                  AND f.competition = 'Liga MX'
                                  AND f.home_score IS NOT NULL
                                  AND f.away_score IS NOT NULL
                                ORDER BY f.event_date ASC
                            """).fetchall()

                        # No incorporar temporadas antiguas sin límite:
                        # se usa una ventana móvil de 365 días respecto
                        # al último partido válido de API-Football.
                        api_dates = [
                            match["_date"]
                            for match in accepted
                            if match.get("_source") == "api-football"
                            and match.get("_date") is not None
                        ]
                        reference_date = (
                            max(api_dates)
                            if api_dates
                            else datetime.now(timezone.utc)
                        )
                        cutoff_date = (
                            reference_date - timedelta(days=365)
                        ).date()

                        rows = [
                            row for row in rows
                            if (
                                parse_date(row["event_date"]) is not None
                                and cutoff_date
                                <= parse_date(row["event_date"]).date()
                                <= reference_date.date()
                            )
                        ]

                        existing_keys = set()
                        for match in accepted:
                            match_date = match["_date"]
                            if match_date is None:
                                continue
                            existing_keys.add((
                                match_date.date().isoformat(),
                                canonical_team_key(
                                    match["_team_name"], "api-football"
                                ),
                                canonical_team_key(
                                    match["_opponent_name"], "api-football"
                                ),
                            ))

                        for index, row in enumerate(rows):
                            home_name = row["home_team_name"]
                            away_name = row["away_team_name"]
                            home_key = canonical_team_key(home_name, "openfootball")
                            away_key = canonical_team_key(away_name, "openfootball")

                            if target_name == home_key:
                                team_goals = row["home_score"]
                                opponent_goals = row["away_score"]
                                opponent_name = away_name
                            elif target_name == away_key:
                                team_goals = row["away_score"]
                                opponent_goals = row["home_score"]
                                opponent_name = home_name
                            else:
                                continue

                            if any(
                                isinstance(value, bool)
                                or not isinstance(value, int)
                                or value < 0
                                for value in (team_goals, opponent_goals)
                            ):
                                continue

                            date_key = parse_date(row["event_date"])
                            if date_key is None:
                                continue

                            duplicate_key = (
                                date_key.date().isoformat(),
                                target_name,
                                canonical_team_key(
                                    opponent_name, "openfootball"
                                ),
                            )
                            if duplicate_key in existing_keys:
                                continue

                            existing_keys.add(duplicate_key)
                            accepted.append({
                                "team_goals": team_goals,
                                "opponent_goals": opponent_goals,
                                "_date": date_key,
                                "_index": index,
                                "_team_name": official_team_name,
                                "_opponent_name": opponent_name,
                                "_source": "openfootball",
                            })

            except Exception:
                # Un fallo de la fuente complementaria no invalida
                # los resultados ya recuperados de API-Football.
                pass

        # 3. Orden cronológico y eliminación de metadatos internos.
        dated = [
            match for match in accepted
            if match["_date"] is not None
        ]

        if dated:
            accepted = sorted(
                dated,
                key=lambda match: (match["_date"], match["_index"]),
            )
        else:
            accepted.sort(key=lambda match: match["_index"])

        return [
            {
                "team_goals": match["team_goals"],
                "opponent_goals": match["opponent_goals"],
            }
            for match in accepted[-last:]
        ]

    def get_fixture_details(self, fixture_id: int):
        if (
            isinstance(fixture_id, bool)
            or not isinstance(fixture_id, int)
            or fixture_id <= 0
        ):
            raise ValueError("El ID del partido debe ser positivo.")

        return self.client.get(
            "fixtures",
            {"id": fixture_id},
        )

    def get_fixture_statistics(self, fixture_id: int):
        if (
            isinstance(fixture_id, bool)
            or not isinstance(fixture_id, int)
            or fixture_id <= 0
        ):
            raise ValueError("El ID del partido debe ser positivo.")

        return self.client.get(
            "fixtures/statistics",
            {"fixture": fixture_id},
        )

    def get_fixture_lineups(self, fixture_id: int):
        if (
            isinstance(fixture_id, bool)
            or not isinstance(fixture_id, int)
            or fixture_id <= 0
        ):
            raise ValueError("El ID del partido debe ser positivo.")

        return self.client.get(
            "fixtures/lineups",
            {"fixture": fixture_id},
        )

    def get_fixture_players(self, fixture_id: int):
        if (
            isinstance(fixture_id, bool)
            or not isinstance(fixture_id, int)
            or fixture_id <= 0
        ):
            raise ValueError("El ID del partido debe ser positivo.")

        return self.client.get(
            "fixtures/players",
            {"fixture": fixture_id},
        )

    def get_player_injuries(
        self,
        league_id: int | None = None,
        season: int | None = None,
        team_id: int | None = None,
        fixture_id: int | None = None,
    ):
        if fixture_id is not None:
            if isinstance(fixture_id, bool) or not isinstance(fixture_id, int) or fixture_id <= 0:
                raise ValueError("El ID del partido debe ser positivo.")

        if league_id is not None:
            if isinstance(league_id, bool) or not isinstance(league_id, int) or league_id <= 0:
                raise ValueError("El ID de la liga debe ser positivo.")

        if season is not None:
            if isinstance(season, bool) or not isinstance(season, int) or season < 2000:
                raise ValueError("La temporada no es válida.")

        if (league_id is None) != (season is None):
            raise ValueError("Liga y temporada deben proporcionarse juntas.")

        if team_id is not None:
            if isinstance(team_id, bool) or not isinstance(team_id, int) or team_id <= 0:
                raise ValueError("El ID del equipo debe ser positivo.")
            if league_id is None or season is None:
                raise ValueError("Para consultar por equipo se requieren liga y temporada.")

        if fixture_id is None and league_id is None:
            raise ValueError("Se requiere fixture_id o liga y temporada.")

        params = {}

        if fixture_id is not None:
            params["fixture"] = fixture_id

        if league_id is not None:
            params["league"] = league_id
            params["season"] = season

        if team_id is not None:
            params["team"] = team_id

        return self.client.get("injuries", params)

    def get_team_statistics(
        self,
        league_id: int,
        season: int,
        team_id: int,
        venue: str | None = None,
    ):
        if league_id <= 0:
            raise ValueError("El ID de la liga debe ser positivo.")

        if season < 2000:
            raise ValueError("La temporada no es válida.")

        if team_id <= 0:
            raise ValueError("El ID del equipo debe ser positivo.")

        if venue is not None and not venue.strip():
            raise ValueError("El estadio no puede estar vacío.")

        params = {
            "league": league_id,
            "season": season,
            "team": team_id,
        }

        if venue is not None:
            params["venue"] = venue

        return self.client.get("teams/statistics", params)

    def get_completed_fixture_ids(
        self,
        league_id: int,
        season: int,
        team_id: int,
        last: int = 10,
    ):
        if isinstance(league_id, bool) or not isinstance(league_id, int) or league_id <= 0:
            raise ValueError("El ID de la liga debe ser positivo.")

        if isinstance(season, bool) or not isinstance(season, int) or season < 2000:
            raise ValueError("La temporada no es válida.")

        if isinstance(team_id, bool) or not isinstance(team_id, int) or team_id <= 0:
            raise ValueError("El ID del equipo debe ser positivo.")

        if (
            isinstance(last, bool)
            or not isinstance(last, int)
            or last <= 0
            or last > 99
        ):
            raise ValueError("La cantidad de partidos debe estar entre 1 y 99.")

        result = self.get_fixtures(
            league_id=league_id,
            season=season,
            team_id=team_id,
            last=last,
            status="FT-AET-PEN",
        )

        response = result.get("response", []) if isinstance(result, dict) else []
        if not isinstance(response, list):
            return []

        completed_statuses = {"FT", "AET", "PEN"}
        fixtures = []
        seen_ids = set()

        for item in response:
            if not isinstance(item, dict):
                continue

            fixture = item.get("fixture")
            if not isinstance(fixture, dict):
                continue

            fixture_id = fixture.get("id")
            status = fixture.get("status")

            if (
                isinstance(fixture_id, bool)
                or not isinstance(fixture_id, int)
                or fixture_id <= 0
                or fixture_id in seen_ids
                or not isinstance(status, dict)
                or status.get("short") not in completed_statuses
            ):
                continue

            teams = item.get("teams")
            if not isinstance(teams, dict):
                continue

            home = teams.get("home")
            away = teams.get("away")
            home_id = home.get("id") if isinstance(home, dict) else None
            away_id = away.get("id") if isinstance(away, dict) else None

            valid_home_id = (
                isinstance(home_id, int)
                and not isinstance(home_id, bool)
                and home_id > 0
            )
            valid_away_id = (
                isinstance(away_id, int)
                and not isinstance(away_id, bool)
                and away_id > 0
            )

            if (
                not valid_home_id
                or not valid_away_id
                or home_id == away_id
                or team_id not in (home_id, away_id)
            ):
                continue

            seen_ids.add(fixture_id)
            referee = fixture.get("referee")
            fixtures.append({
                "fixture_id": fixture_id,
                "date": fixture.get("date"),
                "home_team_id": home_id,
                "away_team_id": away_id,
                "referee": (
                    referee.strip()
                    if isinstance(referee, str) and referee.strip()
                    else None
                ),
            })

        fixtures.sort(
            key=lambda item: item["date"] if isinstance(item["date"], str) else "",
            reverse=True,
        )

        return fixtures[:last]

    @staticmethod
    def _validate_positive_id(value, field):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"El ID de {field} debe ser positivo.")

    @staticmethod
    def _validate_season(season):
        if isinstance(season, bool) or not isinstance(season, int) or season < 2000:
            raise ValueError("La temporada no es válida.")

    def get_countries(self, name=None):
        params = {}
        if name is not None:
            if not isinstance(name, str) or not name.strip():
                raise ValueError("El nombre del país no puede estar vacío.")
            params["name"] = name.strip()
        return self.client.get("countries", params)

    def get_leagues(self, country=None, season=None, league_id=None):
        params = {}

        if country is not None:
            if not isinstance(country, str) or not country.strip():
                raise ValueError("El país no puede estar vacío.")
            params["country"] = country.strip()

        if season is not None:
            self._validate_season(season)
            params["season"] = season

        if league_id is not None:
            self._validate_positive_id(league_id, "liga")
            params["id"] = league_id

        return self.client.get("leagues", params)

    def get_available_seasons(self):
        return self.client.get("leagues/seasons", {})

    def get_teams(self, league_id, season):
        self._validate_positive_id(league_id, "liga")
        self._validate_season(season)

        return self.client.get(
            "teams",
            {"league": league_id, "season": season},
        )

    def get_standings(self, league_id, season):
        self._validate_positive_id(league_id, "liga")
        self._validate_season(season)

        return self.client.get(
            "standings",
            {"league": league_id, "season": season},
        )

    def get_matches(
        self,
        date=None,
        league_id=None,
        season=None,
        team_id=None,
        status=None,
    ):
        from datetime import date as date_type

        if date is not None:
            if not isinstance(date, str):
                raise ValueError("La fecha debe tener formato YYYY-MM-DD.")
            try:
                date_type.fromisoformat(date)
            except ValueError:
                raise ValueError(
                    "La fecha debe tener formato YYYY-MM-DD."
                ) from None

        if (league_id is None) != (season is None):
            raise ValueError("Liga y temporada deben proporcionarse juntas.")

        if league_id is not None:
            self._validate_positive_id(league_id, "liga")
            self._validate_season(season)

        if team_id is not None:
            self._validate_positive_id(team_id, "equipo")

        if date is None and league_id is None and team_id is None:
            raise ValueError(
                "Se requiere fecha, liga con temporada o equipo."
            )

        params = {}

        if date is not None:
            params["date"] = date
        if league_id is not None:
            params["league"] = league_id
            params["season"] = season
        if team_id is not None:
            params["team"] = team_id
        if status is not None:
            if not isinstance(status, str) or not status.strip():
                raise ValueError("El estado del partido no es válido.")
            params["status"] = status.strip()

        return self.client.get("fixtures", params)
