import math


def _factor(items):
    if not items:
        return 1.0

    total = sum(weight for _, weight in items)
    value = math.exp(
        sum(math.log(ratio) * weight for ratio, weight in items) / total
    )
    return max(0.90, min(1.10, value))


def adjust_expected_goals_with_context(
    expected_goals,
    analysis_result,
    home_attack_avg,
    home_defense_avg,
    away_attack_avg,
    away_defense_avg,
):
    home_evidence = []
    away_evidence = []
    home_sources = []
    away_sources = []

    teams = analysis_result or {}
    home_team = teams.get("home_team") or {}
    away_team = teams.get("away_team") or {}

    def add(target, sources, recent, venue, baseline, metric):
        def valid_item(stats, minimum):
            if not isinstance(stats, dict):
                return None

            matches = stats.get("matches_played")
            value = stats.get(metric)

            if (
                isinstance(matches, bool)
                or not isinstance(matches, (int, float))
                or not math.isfinite(matches)
                or matches < minimum
                or isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value < 0
                or isinstance(baseline, bool)
                or not isinstance(baseline, (int, float))
                or not math.isfinite(baseline)
                or baseline <= 0
            ):
                return None

            return (
                max(0.70, min(1.30, value / baseline)),
                matches / (matches + 5),
            )

        # La forma reciente tiene prioridad.
        item = valid_item(recent, 3)
        source = "recent_form"

        # Las estadísticas por condición son respaldo, no evidencia adicional.
        if item is None:
            item = valid_item(venue, 5)
            source = "home_away_stats"

        if item is not None:
            target.append(item)
            sources.append(source)

    home_recent = home_team.get("recent_form") or {}
    away_recent = away_team.get("recent_form") or {}
    home_venue = home_team.get("home_away_stats") or {}
    away_venue = away_team.get("home_away_stats") or {}

    # Goles esperados del equipo local.
    add(
        home_evidence, home_sources,
        home_recent, home_venue,
        home_attack_avg, "goals_scored_per_match",
    )
    add(
        home_evidence, home_sources,
        away_recent, away_venue,
        away_defense_avg, "goals_conceded_per_match",
    )

    # Goles esperados del equipo visitante.
    add(
        away_evidence, away_sources,
        away_recent, away_venue,
        away_attack_avg, "goals_scored_per_match",
    )
    add(
        away_evidence, away_sources,
        home_recent, home_venue,
        home_defense_avg, "goals_conceded_per_match",
    )

    home_factor = _factor(home_evidence)
    away_factor = _factor(away_evidence)

    result = dict(expected_goals)
    result["home_expected_goals"] *= home_factor
    result["away_expected_goals"] *= away_factor

    applied = bool(home_evidence or away_evidence) and (
        not math.isclose(home_factor, 1.0)
        or not math.isclose(away_factor, 1.0)
    )

    return {
        "expected_goals": result,
        "details": {
            "applied": applied,
            "home_factor": home_factor,
            "away_factor": away_factor,
            "max_change_percent": 10,
            "minimum_recent_matches": 3,
            "minimum_venue_matches": 5,
            "home_evidence_count": len(home_evidence),
            "away_evidence_count": len(away_evidence),
            "home_evidence_sources": home_sources,
            "away_evidence_sources": away_sources,
        },
    }
