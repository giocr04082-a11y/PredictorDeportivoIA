"""Consulta y normaliza el calendario de Liga MX desde ESPN."""

from datetime import datetime, timezone
import httpx


ESPN_SCOREBOARD_URL = (
    "https://site.api.espn.com/apis/site/v2/sports/soccer/mex.1/scoreboard"
)


class ESPNDataError(RuntimeError):
    pass


class ESPNDataService:
    def __init__(self, timeout=20):
        self.timeout = timeout

    @staticmethod
    def _status(event):
        status = (event.get("status") or {}).get("type") or {}
        state = str(status.get("state") or "").lower()
        completed = bool(status.get("completed"))

        if completed or state == "post":
            return {"long": "Match Finished", "short": "FT", "elapsed": None}
        if state == "in":
            return {"long": "Match in Progress", "short": "LIVE", "elapsed": None}
        return {"long": "Not Started", "short": "NS", "elapsed": None}

    @staticmethod
    def _score(value):
        try:
            return int(value) if value not in (None, "") else None
        except (TypeError, ValueError):
            return None

    def get_matches(self, date):
        try:
            parsed_date = datetime.strptime(date, "%Y-%m-%d")
        except (TypeError, ValueError):
            raise ValueError("La fecha debe tener formato YYYY-MM-DD.")

        params = {"dates": parsed_date.strftime("%Y%m%d")}

        try:
            response = httpx.get(
                ESPN_SCOREBOARD_URL,
                params=params,
                timeout=self.timeout,
                headers={"User-Agent": "PredictorDeportivoIA/1.0"},
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPError as error:
            raise ESPNDataError(f"ESPN no respondió correctamente: {error}") from error
        except ValueError as error:
            raise ESPNDataError("ESPN devolvió una respuesta JSON inválida.") from error

        if not isinstance(payload, dict):
            raise ESPNDataError("La respuesta de ESPN no tiene el formato esperado.")

        events = payload.get("events")
        if not isinstance(events, list):
            raise ESPNDataError("ESPN no proporcionó una lista válida de partidos.")

        season_data = payload.get("season") or {}
        season_year = season_data.get("year")
        if not isinstance(season_year, int):
            season_year = parsed_date.year

        matches = []

        for event in events:
            if not isinstance(event, dict):
                continue

            competitions = event.get("competitions") or []
            if not competitions:
                continue

            competition = competitions[0] or {}
            competitors = competition.get("competitors") or []
            home = next(
                (item for item in competitors if item.get("homeAway") == "home"),
                None,
            )
            away = next(
                (item for item in competitors if item.get("homeAway") == "away"),
                None,
            )

            if not home or not away:
                continue

            home_team = home.get("team") or {}
            away_team = away.get("team") or {}

            event_date = event.get("date")
            try:
                timestamp = int(
                    datetime.fromisoformat(
                        event_date.replace("Z", "+00:00")
                    ).timestamp()
                )
            except (AttributeError, TypeError, ValueError, OverflowError):
                timestamp = None

            venue = competition.get("venue") or {}
            status = self._status(event)

            matches.append({
                "provider": "ESPN",
                "fixture": {
                    "id": self._score(event.get("id")),
                    "referee": None,
                    "timezone": "UTC",
                    "date": event_date,
                    "timestamp": timestamp,
                    "venue": {
                        "id": None,
                        "name": venue.get("fullName") or venue.get("name"),
                        "city": (venue.get("address") or {}).get("city"),
                    },
                    "status": status,
                },
                "league": {
                    "id": None,
                    "name": "Liga MX",
                    "country": "Mexico",
                    "logo": None,
                    "flag": None,
                    "season": season_year,
                    "round": event.get("name"),
                },
                "teams": {
                    "home": {
                        "id": self._score(home_team.get("id")),
                        "name": home_team.get("displayName") or home_team.get("name"),
                        "logo": home_team.get("logo"),
                        "winner": None,
                    },
                    "away": {
                        "id": self._score(away_team.get("id")),
                        "name": away_team.get("displayName") or away_team.get("name"),
                        "logo": away_team.get("logo"),
                        "winner": None,
                    },
                },
                "goals": {
                    "home": self._score(home.get("score")),
                    "away": self._score(away.get("score")),
                },
                "score": {},
            })

        return {
            "get": "fixtures",
            "parameters": {"date": date, "source": "espn"},
            "errors": [],
            "results": len(matches),
            "paging": {"current": 1, "total": 1},
            "response": matches,
        }
