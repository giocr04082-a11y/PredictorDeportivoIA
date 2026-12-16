from app.schemas.football_markets import TeamMatchMarketStats


STAT_FIELDS = {
    "Total Shots": "total_shots",
    "Shots on Goal": "shots_on_target",
    "Corner Kicks": "corners",
    "Yellow Cards": "yellow_cards",
    "Red Cards": "red_cards",
}


def _valid_count(value):
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    if value < 0:
        return None
    return value


def extract_team_market_stats(payload):
    if not isinstance(payload, dict):
        return []

    response = payload.get("response")
    if not isinstance(response, list):
        return []

    results = []

    for item in response:
        if not isinstance(item, dict):
            continue

        team = item.get("team")
        if not isinstance(team, dict):
            continue

        team_id = team.get("id")
        if (
            isinstance(team_id, bool)
            or not isinstance(team_id, int)
            or team_id <= 0
        ):
            continue

        values = {
            field: None
            for field in STAT_FIELDS.values()
        }

        statistics = item.get("statistics")
        if isinstance(statistics, list):
            seen = set()

            for statistic in statistics:
                if not isinstance(statistic, dict):
                    continue

                stat_type = statistic.get("type")
                if stat_type not in STAT_FIELDS:
                    continue

                field = STAT_FIELDS[stat_type]

                if field in seen:
                    values[field] = None
                    continue

                seen.add(field)
                values[field] = _valid_count(
                    statistic.get("value")
                )

        # Control de coherencia: los tiros a puerta no pueden
        # superar los tiros totales. Se conserva el total y se
        # invalida únicamente la métrica contradictoria.
        total_shots = values["total_shots"]
        shots_on_target = values["shots_on_target"]

        if (
            total_shots is not None
            and shots_on_target is not None
            and shots_on_target > total_shots
        ):
            values["shots_on_target"] = None

        results.append(
            TeamMatchMarketStats(
                team_id=team_id,
                **values,
            )
        )

    return results
