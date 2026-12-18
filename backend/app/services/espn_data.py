"""Cliente público de ESPN para calendario, resúmenes e historial de fútbol.

ESPN no publica un contrato comercial estable para estos endpoints. Por eso el
cliente valida las estructuras y conserva los datos ausentes como None.
"""

from datetime import date as date_type, datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
import httpx

ESPN_BASE_URL = "https://site.api.espn.com/apis/site/v2/sports/soccer"

# Competiciones con identificadores públicos de ESPN. La lista es extensible;
# una competición sin respuesta válida se omite sin bloquear las demás.
ESPN_LEAGUES = {
    "mex.1": {"name": "Liga MX", "country": "México"},
    "eng.1": {"name": "Premier League", "country": "Inglaterra"},
    "esp.1": {"name": "LaLiga", "country": "España"},
    "ita.1": {"name": "Serie A", "country": "Italia"},
    "ger.1": {"name": "Bundesliga", "country": "Alemania"},
    "fra.1": {"name": "Ligue 1", "country": "Francia"},
    "ned.1": {"name": "Eredivisie", "country": "Países Bajos"},
    "por.1": {"name": "Primeira Liga", "country": "Portugal"},
    "usa.1": {"name": "MLS", "country": "Estados Unidos"},
    "uefa.champions": {"name": "UEFA Champions League", "country": "Europa"},
    "uefa.europa": {"name": "UEFA Europa League", "country": "Europa"},
    "uefa.europa.conf": {"name": "UEFA Conference League", "country": "Europa"},
    "fifa.world": {"name": "Copa Mundial FIFA", "country": "Internacional"},
}
COMPLETED_STATES = {"post"}


class ESPNDataError(RuntimeError):
    pass


class ESPNDataService:
    def __init__(self, timeout=20, client=None):
        self.timeout = timeout
        self.client = client or httpx
        self._summary_cache = {}

    @staticmethod
    def _int(value):
        if value in (None, "") or isinstance(value, bool):
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _score_int(value):
        """Extrae marcadores ESPN escalares o estructuras value/displayValue."""
        if isinstance(value, dict):
            raw = value.get("value")
            if raw is None:
                raw = value.get("displayValue")
            value = raw
        if value in (None, "") or isinstance(value, bool):
            return None
        try:
            number = float(value)
            return int(number) if number.is_integer() else None
        except (TypeError, ValueError, OverflowError):
            return None
    @staticmethod
    def _count_int(value):
        """Acepta únicamente conteos enteros, finitos y no negativos."""
        if value is None or isinstance(value, bool):
            return None
        try:
            number = float(str(value).strip())
        except (TypeError, ValueError, OverflowError):
            return None
        if not number.is_integer() or number < 0:
            return None
        return int(number)

    @staticmethod
    def _status(event, competition=None):
        event_status = event.get("status") or {}
        competition_status = (competition or {}).get("status") or {}
        status = (
            event_status.get("type")
            or competition_status.get("type")
            or {}
        )
        state = str(status.get("state") or "").lower()
        completed = bool(status.get("completed"))
        code = str(status.get("shortDetail") or status.get("detail") or "")
        if completed or state == "post":
            short = "PEN" if "pen" in code.lower() else "FT"
            return {"long": "Match Finished", "short": short, "elapsed": None}
        if state == "in":
            return {"long": "Match in Progress", "short": "LIVE", "elapsed": None}
        return {"long": "Not Started", "short": "NS", "elapsed": None}

    def _get_json(self, path, params=None):
        url = f"{ESPN_BASE_URL}/{path.lstrip('/')}"
        try:
            response = self.client.get(
                url,
                params=params,
                timeout=self.timeout,
                headers={"User-Agent": "PredictorDeportivoIA/1.0"},
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPError as error:
            raise ESPNDataError(f"ESPN no respondió correctamente: {error}") from error
        except (ValueError, TypeError) as error:
            raise ESPNDataError("ESPN devolvió una respuesta JSON inválida.") from error
        if not isinstance(payload, dict):
            raise ESPNDataError("ESPN devolvió una estructura inesperada.")
        return payload

    @staticmethod
    def _normalise_event(event, league_slug, league_meta=None):
        if not isinstance(event, dict):
            return None
        competitions = event.get("competitions") or []
        if not competitions or not isinstance(competitions[0], dict):
            return None
        competition = competitions[0]
        competitors = competition.get("competitors") or []
        home = next((x for x in competitors if x.get("homeAway") == "home"), None)
        away = next((x for x in competitors if x.get("homeAway") == "away"), None)
        if not isinstance(home, dict) or not isinstance(away, dict):
            return None
        ht, at = home.get("team") or {}, away.get("team") or {}
        if not isinstance(ht, dict) or not isinstance(at, dict):
            return None
        season_data = event.get("season") or {}
        meta = league_meta or ESPN_LEAGUES.get(league_slug, {})
        competition_data = competitions[0]
        competition_name = (
            meta.get("name")
            or competition_data.get("name")
            or season_data.get("displayName")
            or season_data.get("name")
            or league_slug
        )
        season_slug = season_data.get("slug")
        normal_slug = season_slug if season_slug in ESPN_LEAGUES else league_slug
        event_date = event.get("date") or competition.get("date")
        try:
            timestamp = int(datetime.fromisoformat(event_date.replace("Z", "+00:00")).timestamp())
        except (AttributeError, TypeError, ValueError, OverflowError):
            timestamp = None
        venue = competition.get("venue") or {}
        status = ESPNDataService._status(event, competition)
        stats = {}
        for side, competitor in (("home", home), ("away", away)):
            rows = competitor.get("statistics") or []
            if isinstance(rows, list):
                stats[side] = {
                    str(row.get("name")): row.get("displayValue")
                    for row in rows if isinstance(row, dict) and row.get("name")
                }
        details = competition.get("details") or event.get("details") or []
        for side, competitor in (("home", home), ("away", away)):
            team_id = str((competitor.get("team") or {}).get("id"))
            yellow = 0
            red = 0
            found_card = False
            for detail in details if isinstance(details, list) else []:
                if not isinstance(detail, dict):
                    continue
                detail_team = str((detail.get("team") or {}).get("id"))
                if detail_team != team_id:
                    continue
                if detail.get("yellowCard") or detail.get("redCard"):
                    found_card = True
                    yellow += int(bool(detail.get("yellowCard")))
                    red += int(bool(detail.get("redCard")))
            if found_card:
                stats.setdefault(side, {})["yellowCards"] = str(yellow)
                stats.setdefault(side, {})["redCards"] = str(red)
        return {
            "provider": "ESPN",
            "fixture": {
                "id": ESPNDataService._int(event.get("id")),
                "referee": None,
                "timezone": "UTC",
                "date": event_date,
                "timestamp": timestamp,
                "venue": {"id": ESPNDataService._int(venue.get("id")), "name": venue.get("fullName") or venue.get("name"), "city": (venue.get("address") or {}).get("city")},
                "status": status,
            },
            "league": {
                "id": ESPNDataService._int(season_data.get("id")),
                "slug": normal_slug,
                "name": competition_name,
                "country": meta.get("country"),
                "logo": None,
                "flag": None,
                "season": ESPNDataService._int(season_data.get("year")),
                "round": event.get("name"),
            },
            "teams": {
                "home": {"id": ESPNDataService._int(ht.get("id")), "name": ht.get("displayName") or ht.get("name"), "logo": ht.get("logo"), "winner": home.get("winner")},
                "away": {"id": ESPNDataService._int(at.get("id")), "name": at.get("displayName") or at.get("name"), "logo": at.get("logo"), "winner": away.get("winner")},
            },
            "goals": {"home": ESPNDataService._score_int(home.get("score")), "away": ESPNDataService._score_int(away.get("score"))},
            "statistics": stats,
            "score": {},
        }

    def get_leagues(self):
        return [{"slug": slug, **meta} for slug, meta in ESPN_LEAGUES.items()]

    def _enrich_match_competition(self, match):
        """Obtiene la competición desde el resumen real de ESPN."""
        fixture_id = match.get("fixture", {}).get("id")
        if fixture_id is None:
            return match

        try:
            summary = self.get_match_summary("all", fixture_id)
        except ESPNDataError:
            return match

        header = summary.get("header") or {}
        season = header.get("season") or {}
        name = season.get("name")

        if isinstance(name, str) and name.strip():
            match["league"]["name"] = name.strip()

        uid = header.get("uid")
        if not uid:
            competitions = header.get("competitions") or []
            if competitions and isinstance(competitions[0], dict):
                uid = competitions[0].get("uid")

        if isinstance(uid, str):
            for part in uid.split("~"):
                if part.startswith("l:"):
                    league_id = self._int(part[2:])
                    if league_id is not None:
                        match["league"]["id"] = league_id
                    break

        year = self._int(season.get("year"))
        if year is not None:
            match["league"]["season"] = year

        return match

    def get_matches(self, date, league_slug=None, status=None, team_id=None):
        try:
            parsed = datetime.strptime(date, "%Y-%m-%d")
        except (TypeError, ValueError):
            raise ValueError("La fecha debe tener formato YYYY-MM-DD.")

        if league_slug not in (None, "", "all") and league_slug not in ESPN_LEAGUES:
            raise ValueError(f"Competición ESPN no reconocida: {league_slug}")

        # El endpoint general incluye las competiciones disponibles en ESPN.
        # Se conserva el filtro por liga para las solicitudes que lo necesiten.
        selected_slug = league_slug or "all"
        path = "all" if selected_slug == "all" else selected_slug

        payload = self._get_json(
            f"{path}/scoreboard",
            {"dates": parsed.strftime("%Y%m%d"), "limit": 500},
        )
        events = payload.get("events")
        if not isinstance(events, list):
            raise ESPNDataError("ESPN no proporcionó una lista válida de partidos.")

        matches = []
        for event in events:
            if not isinstance(event, dict):
                continue
            season = event.get("season") or {}
            if not isinstance(season, dict):
                season = {}
            event_slug = season.get("slug")
            normal_slug = (
                event_slug
                if event_slug in ESPN_LEAGUES
                else selected_slug
            )
            meta = ESPN_LEAGUES.get(normal_slug, {})
            match = self._normalise_event(event, normal_slug, meta)
            if match is None:
                continue

            code = match["fixture"]["status"]["short"]
            if status and status.upper() != code:
                continue

            if team_id is not None and team_id not in (
                match["teams"]["home"]["id"],
                match["teams"]["away"]["id"],
            ):
                continue

            matches.append(match)

        # El endpoint general puede repetir un evento en algunos calendarios.
        unique = {}
        for match in matches:
            fixture_id = match["fixture"]["id"]
            if fixture_id is not None:
                unique[fixture_id] = match

        matches = list(unique.values())
        matches.sort(key=lambda item: item["fixture"].get("date") or "")

        if selected_slug == "all" and matches:
            with ThreadPoolExecutor(max_workers=min(8, len(matches))) as executor:
                futures = [
                    executor.submit(self._enrich_match_competition, match)
                    for match in matches
                ]
                for future in as_completed(futures):
                    try:
                        future.result()
                    except ESPNDataError:
                        pass

        return {
            "get": "fixtures",
            "parameters": {
                "date": date,
                "source": "espn",
                "league": selected_slug,
            },
            "errors": [],
            "results": len(matches),
            "paging": {"current": 1, "total": 1},
            "response": matches,
        }

    def get_match_summary(self, league_slug, event_id):
        if league_slug not in (None, "", "all") and league_slug not in ESPN_LEAGUES:
            raise ValueError("Competición ESPN no reconocida.")

        event_id = str(event_id).strip()
        if not event_id.isdigit():
            raise ValueError("El identificador del partido ESPN no es válido.")

        key = ("all", event_id)
        if key in self._summary_cache:
            return self._summary_cache[key]

        payload = self._get_json("all/summary", {"event": event_id})
        self._summary_cache[key] = payload
        return payload

    @staticmethod
    @staticmethod
    def _stat_map(rows):
        result = {}
        aliases = {
            "total shots": "total_shots",
            "shots": "total_shots",
            "shots on target": "shots_on_target",
            "shots on goal": "shots_on_target",
            "shotsontarget": "shots_on_target",
            "woncorners": "corners",
            "corner kicks": "corners",
            "yellow cards": "yellow_cards",
            "yellowcards": "yellow_cards",
            "red cards": "red_cards",
            "redcards": "red_cards",
            "totalshots": "total_shots",
        }
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict):
                continue
            name = str(row.get("name") or row.get("label") or "").strip().lower()
            value = row.get("displayValue")
            if value is None or value == "":
                value = row.get("value")
            number = ESPNDataService._count_int(value)
            key = aliases.get(name)
            if key is not None and number is not None:
                result[key] = number
        if "yellow_cards" in result and "red_cards" in result:
            result["total_cards"] = result["yellow_cards"] + result["red_cards"]
        return result

    def get_event_competitors(self, league_slug, event_id):
        payload = self.get_match_summary(league_slug, event_id)
        header = payload.get("header") or {}
        competitions = header.get("competitions") or []
        if not competitions or not isinstance(competitions[0], dict):
            raise ESPNDataError("ESPN no proporcionó los equipos del partido.")
        competitors = competitions[0].get("competitors") or []
        result = {}
        for row in competitors:
            if not isinstance(row, dict):
                continue
            side = row.get("homeAway")
            team = row.get("team") or {}
            if not isinstance(team, dict):
                continue
            team_id = self._int(team.get("id") or row.get("id"))
            if side in {"home", "away"} and team_id is not None:
                result[side] = {"id": team_id, "name": team.get("displayName") or team.get("name")}
        if set(result) != {"home", "away"}:
            raise ESPNDataError("No se pudieron verificar los dos equipos del partido.")
        return result

    def get_team_history(self, league_slug, team_id, before_date, limit=10):
        if league_slug not in (None, "", "all") and league_slug not in ESPN_LEAGUES:
            raise ValueError("Competición ESPN no reconocida.")
        if isinstance(team_id, bool) or not isinstance(team_id, int) or team_id <= 0:
            raise ValueError("El ID del equipo ESPN no es válido.")
        try:
            cutoff = date_type.fromisoformat(before_date)
        except (TypeError, ValueError):
            raise ValueError("La fecha debe tener formato YYYY-MM-DD.") from None
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 30:
            raise ValueError("El límite de historial debe estar entre 1 y 30.")
        payload = self._get_json(f"all/teams/{team_id}/schedule")
        events = payload.get("events") or []
        candidates = []
        for event in events:
            if not isinstance(event, dict):
                continue
            season = event.get("season") or {}
            if not isinstance(season, dict):
                season = {}
            event_slug = season.get("slug")
            normal_slug = event_slug if event_slug in ESPN_LEAGUES else "all"
            normal = self._normalise_event(
                event, normal_slug, ESPN_LEAGUES.get(normal_slug, {})
            )
            if not normal or normal["fixture"]["status"]["short"] not in {"FT", "PEN"}:
                continue
            event_date = normal["fixture"].get("date")
            try:
                played_date = date_type.fromisoformat(event_date[:10])
            except (TypeError, ValueError):
                continue
            if played_date >= cutoff:
                continue
            if team_id not in (normal["teams"]["home"]["id"], normal["teams"]["away"]["id"]):
                continue
            candidates.append(normal)
        candidates.sort(key=lambda item: item["fixture"].get("date") or "", reverse=True)
        candidates = candidates[:limit]
        matches, failures = [], 0
        for event in candidates:
            fixture_id = event["fixture"].get("id")
            if fixture_id is None:
                failures += 1
                continue
            try:
                summary = self.get_match_summary("all", fixture_id)
                boxscore = summary.get("boxscore") or {}
                team_rows = boxscore.get("teams") or []
                own = []
                opponent = []
                for row in team_rows:
                    if not isinstance(row, dict):
                        continue
                    team = row.get("team") or {}
                    if not isinstance(team, dict):
                        continue
                    stats = self._stat_map(row.get("statistics"))
                    item = {"team_id": self._int(team.get("id")), **stats}
                    (own if item["team_id"] == team_id else opponent).append(item)
                if len(own) != 1:
                    # Scoreboard competitor statistics are accepted only if complete
                    # for the metric; no inferred zero values are introduced.
                    comps = (event.get("statistics") or {})
                    side = "home" if event["teams"]["home"]["id"] == team_id else "away"
                    stats = {}
                    aliases = {"totalShots":"total_shots", "shotsOnTarget":"shots_on_target", "wonCorners":"corners", "yellowCards":"yellow_cards", "redCards":"red_cards"}
                    for key, value in (comps.get(side) or {}).items():
                        if key in aliases:
                            number = self._count_int(value)
                            if number is not None:
                                stats[aliases[key]] = number
                    own = [{"team_id": team_id, **stats}]
                    opponent = []
                own = own[0]
                other = opponent[0] if len(opponent) == 1 else {}

                # El total del rival solo existe si conocemos amarillas y rojas.
                if (
                    other.get("yellow_cards") is not None
                    and other.get("red_cards") is not None
                ):
                    other["total_cards"] = (
                        other["yellow_cards"] + other["red_cards"]
                    )

                home = event["teams"]["home"]["id"] == team_id
                score_side = "home" if home else "away"
                opponent_side = "away" if home else "home"
                score_stats = event.get("statistics") or {}
                aliases = {"totalShots": "total_shots", "shotsOnTarget": "shots_on_target", "wonCorners": "corners"}
                for raw_key, raw_value in (score_stats.get(score_side) or {}).items():
                    metric = aliases.get(raw_key)
                    if metric and own.get(metric) is None:
                        number = self._count_int(raw_value)
                        if number is not None:
                            own[metric] = number
                for raw_key, raw_value in (score_stats.get(opponent_side) or {}).items():
                    metric = aliases.get(raw_key)
                    if metric and other.get(metric) is None:
                        number = self._count_int(raw_value)
                        if number is not None:
                            other[metric] = number
                own_goals = event["goals"]["home" if home else "away"]
                opp_goals = event["goals"]["away" if home else "home"]
                if own_goals is None or opp_goals is None:
                    failures += 1
                    continue
                match = {
                    "fixture_id": fixture_id,
                    "date": event["fixture"]["date"],
                    "venue": "home" if home else "away",
                    "team_goals": own_goals,
                    "opponent_goals": opp_goals,
                    "total_shots": own.get("total_shots"),
                    "shots_on_target": own.get("shots_on_target"),
                    "corners": own.get("corners"),
                    "yellow_cards": own.get("yellow_cards"),
                    "red_cards": own.get("red_cards"),
                }
                if match["yellow_cards"] is not None and match["red_cards"] is not None:
                    match["total_cards"] = match["yellow_cards"] + match["red_cards"]
                match["match_totals"] = {
                    metric: (match.get(metric) + other.get(metric) if match.get(metric) is not None and other.get(metric) is not None else None)
                    for metric in ("total_shots", "shots_on_target", "corners", "yellow_cards", "red_cards", "total_cards")
                }
                matches.append(match)
            except ESPNDataError:
                failures += 1
        return {
            "team_id": team_id,
            "matches": matches,
            "collection_complete": failures == 0 and len(matches) == len(candidates) and len(candidates) >= limit,
            "evidence": {metric: {"matches_available": sum(m.get(metric) is not None for m in matches), "minimum_matches": 10, "sufficient_data": sum(m.get(metric) is not None for m in matches) >= 10} for metric in ("total_shots", "shots_on_target", "corners", "yellow_cards", "red_cards", "total_cards")},
            "collection": {"fixtures_received": len(candidates), "fixtures_processed": len(matches), "failed_fixtures": failures},
        }
