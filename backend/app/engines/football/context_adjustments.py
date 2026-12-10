import math

def _factor(items):
    if not items:
        return 1.0
    total = sum(w for _, w in items)
    value = math.exp(sum(math.log(r) * w for r, w in items) / total)
    return max(0.90, min(1.10, value))

def adjust_expected_goals_with_context(expected_goals, analysis_result,
        home_attack_avg, home_defense_avg, away_attack_avg, away_defense_avg):
    h, a = [], []
    teams = analysis_result or {}
    ht, at = teams.get("home_team") or {}, teams.get("away_team") or {}

    def add(target, stats, baseline, metric, minimum):
        n = stats.get("matches_played") if isinstance(stats, dict) else None
        v = stats.get(metric) if isinstance(stats, dict) else None
        if (isinstance(n, bool) or not isinstance(n, (int, float)) or n < minimum
            or isinstance(v, bool) or not isinstance(v, (int, float))
            or not math.isfinite(v) or v < 0
            or isinstance(baseline, bool) or not isinstance(baseline, (int, float))
            or not math.isfinite(baseline) or baseline <= 0):
            return
        target.append((max(0.70, min(1.30, v / baseline)), n / (n + 5)))

    hr, ar = ht.get("recent_form") or {}, at.get("recent_form") or {}
    hv, av = ht.get("home_away_stats") or {}, at.get("home_away_stats") or {}
    add(h, hr, home_attack_avg, "goals_scored_per_match", 3)
    add(h, ar, away_defense_avg, "goals_conceded_per_match", 3)
    add(h, hv, home_attack_avg, "goals_scored_per_match", 5)
    add(h, av, away_defense_avg, "goals_conceded_per_match", 5)
    add(a, ar, away_attack_avg, "goals_scored_per_match", 3)
    add(a, hr, home_defense_avg, "goals_conceded_per_match", 3)
    add(a, av, away_attack_avg, "goals_scored_per_match", 5)
    add(a, hv, home_defense_avg, "goals_conceded_per_match", 5)

    hf, af = _factor(h), _factor(a)
    result = dict(expected_goals)
    result["home_expected_goals"] *= hf
    result["away_expected_goals"] *= af
    applied = bool(h or a) and (not math.isclose(hf, 1.0) or not math.isclose(af, 1.0))
    return {"expected_goals": result, "details": {
        "applied": applied, "home_factor": hf, "away_factor": af,
        "max_change_percent": 10, "minimum_recent_matches": 3,
        "minimum_venue_matches": 5, "home_evidence_count": len(h),
        "away_evidence_count": len(a)}}
