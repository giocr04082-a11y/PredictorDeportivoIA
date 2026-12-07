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
            if last <= 0:
                raise ValueError("La cantidad de partidos debe ser positiva.")
            params["last"] = last

        return self.client.get("fixtures", params)
    def get_fixture_statistics(self, fixture_id: int):
        if fixture_id <= 0:
            raise ValueError("El ID del partido debe ser positivo.")

        return self.client.get(
            "fixtures/statistics",
            {"fixture": fixture_id},
        )

    def get_fixture_lineups(self, fixture_id: int):
        if fixture_id <= 0:
            raise ValueError("El ID del partido debe ser positivo.")

        return self.client.get(
            "fixtures/lineups",
            {"fixture": fixture_id},
        )

    def get_fixture_players(self, fixture_id: int):
        if fixture_id <= 0:
            raise ValueError("El ID del partido debe ser positivo.")

        return self.client.get(
            "fixtures/players",
            {"fixture": fixture_id},
        )
    def get_player_injuries(
        self,
        league_id: int,
        season: int,
        team_id: int | None = None,
    ):
        if league_id <= 0:
            raise ValueError("El ID de la liga debe ser positivo.")

        if season < 2000:
            raise ValueError("La temporada no es válida.")

        params = {
            "league": league_id,
            "season": season,
        }

        if team_id is not None:
            if team_id <= 0:
                raise ValueError("El ID del equipo debe ser positivo.")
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
