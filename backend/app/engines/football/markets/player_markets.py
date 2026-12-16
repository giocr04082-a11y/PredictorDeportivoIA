from app.schemas.football_markets import PlayerMatchMarketStats


STAT_FIELDS = {
    "Total Shots": "total_shots",
    "Shots on Target": "shots_on_target",
}


def _valid_count(value):
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    if value < 0:
        return None
    return value


def _extract_minutes(value):
    if isinstance(value, bool):
        return None

    if isinstance(value, int) and value >= 0:
        return value

    if isinstance(value, str):
        text = value.strip()
        if text.isdigit():
            return int(text)

        if text.endswith("'") and text[:-1].isdigit():
            return int(text[:-1])

    return None


def extract_player_market_stats(payload):
    if not isinstance(payload, dict):
        return []

    response = payload.get("response")
    if not isinstance(response, list):
        return []

    results = []

    for team_item in response:
        if not isinstance(team_item, dict):
            continue

        team = team_item.get("team")
        if not isinstance(team, dict):
            continue

        team_id = team.get("id")
        if (
            isinstance(team_id, bool)
            or not isinstance(team_id, int)
            or team_id <= 0
        ):
            continue

        players = team_item.get("players")
        if not isinstance(players, list):
            continue

        for player_item in players:
            if not isinstance(player_item, dict):
                continue

            player = player_item.get("player")
            if not isinstance(player, dict):
                continue

            player_id = player.get("id")
            player_name = player.get("name")

            if (
                isinstance(player_id, bool)
                or not isinstance(player_id, int)
                or player_id <= 0
                or not isinstance(player_name, str)
                or not player_name.strip()
            ):
                continue

            values = {
                "total_shots": None,
                "shots_on_target": None,
            }
            seen = set()

            statistics = player_item.get("statistics")
            if isinstance(statistics, list):
                for stat_group in statistics:
                    if not isinstance(stat_group, dict):
                        continue

                    shots = stat_group.get("shots")
                    if not isinstance(shots, dict):
                        continue

                    for source_key, target_key in (
                        ("total", "total_shots"),
                        ("on", "shots_on_target"),
                    ):
                        if source_key not in shots:
                            continue

                        if target_key in seen:
                            values[target_key] = None
                            continue

                        seen.add(target_key)
                        values[target_key] = _valid_count(
                            shots.get(source_key)
                        )

            minutes_played = None
            if isinstance(statistics, list):
                for stat_group in statistics:
                    if not isinstance(stat_group, dict):
                        continue
                    games = stat_group.get("games")
                    if not isinstance(games, dict):
                        continue
                    minutes_played = _extract_minutes(games.get("minutes"))
                    if minutes_played is not None:
                        break

            is_substitute = None
            if isinstance(statistics, list):
                for stat_group in statistics:
                    if not isinstance(stat_group, dict):
                        continue
                    games = stat_group.get("games")
                    if not isinstance(games, dict):
                        continue
                    substitute_value = games.get("substitute")
                    if isinstance(substitute_value, bool):
                        is_substitute = substitute_value
                        break

            # Control de coherencia: los tiros a puerta no pueden
            # superar los tiros totales. Se conserva el dato total
            # y se invalida únicamente la métrica contradictoria.
            total_shots = values["total_shots"]
            shots_on_target = values["shots_on_target"]

            if (
                total_shots is not None
                and shots_on_target is not None
                and shots_on_target > total_shots
            ):
                values["shots_on_target"] = None

            results.append(
                PlayerMatchMarketStats(
                    player_id=player_id,
                    player_name=player_name.strip(),
                    team_id=team_id,
                    minutes_played=minutes_played,
                    is_substitute=is_substitute,
                    **values,
                )
            )

    return results
