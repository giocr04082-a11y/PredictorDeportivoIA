from app.engines.football.physical.fitness import (
    calculate_player_fitness,
)
from app.engines.football.physical.fatigue import (
    calculate_player_fatigue,
)
from app.engines.football.player_analysis.availability import (
    register_player_availability,
)
from app.engines.football.player_analysis.prime import (
    calculate_player_prime,
)
from app.engines.football.statistics.home_away import (
    calculate_home_away_stats,
)
from app.engines.football.statistics.recent_form import (
    calculate_recent_form,
)
from app.engines.football.statistics.team_stats import (
    calculate_team_stats,
)
from app.engines.football.tactical.heatmaps import (
    calculate_player_heatmap,
)


def _analyze_team(team):
    if team is None:
        return None

    recent_form = {
        "data_available": False,
        "reason": "No recent matches available",
    }

    if team.recent_matches is not None:
        recent_form = calculate_recent_form(
            [match.model_dump() for match in team.recent_matches]
        )

    home_away_stats = None
    if team.home_away_stats is not None:
        home_away_stats = calculate_home_away_stats(
            **team.home_away_stats.model_dump()
        )

    fields = (
        "matches_played",
        "wins",
        "draws",
        "losses",
        "goals_scored",
        "goals_conceded",
        "clean_sheets",
    )

    result = {
        "recent_form": recent_form,
        "home_away_stats": home_away_stats,
    }

    if not all(
        getattr(team, field) is not None
        for field in fields
    ):
        result.update({
            "data_available": False,
            "reason": "Incomplete team statistics",
        })
        return result

    result.update({
        "data_available": True,
        "statistics": calculate_team_stats(
            **{
                field: getattr(team, field)
                for field in fields
            }
        ),
    })
    return result


def _analyze_player(player):
    result = {
        "player_name": player.player_name,
        "fitness": None,
        "fatigue": None,
        "availability": None,
        "prime": None,
    }

    if player.fitness:
        required = (
            "minutes_played",
            "distance_km",
            "sprint_count",
            "accelerations",
            "decelerations",
            "top_speed_kmh",
        )

        if all(key in player.fitness for key in required):
            result["fitness"] = calculate_player_fitness(
                **{
                    key: player.fitness[key]
                    for key in required
                }
            )
        else:
            result["fitness"] = {
                "data_available": False,
                "reason": "Incomplete fitness data",
            }

    if player.fatigue:
        required = (
            "minutes_last_7_days",
            "matches_last_7_days",
            "rest_days",
        )

        if all(key in player.fatigue for key in required):
            result["fatigue"] = calculate_player_fatigue(
                **{
                    key: player.fatigue[key]
                    for key in required
                }
            )
        else:
            result["fatigue"] = {
                "data_available": False,
                "reason": "Incomplete fatigue data",
            }

    if player.availability:
        availability_data = (
            player.availability.model_dump()
            if hasattr(player.availability, "model_dump")
            else player.availability
        )

        updated_at = availability_data["updated_at"]

        if hasattr(updated_at, "isoformat"):
            updated_at = updated_at.isoformat()

        result["availability"] = register_player_availability(
            player_name=player.player_name,
            status=availability_data["status"],
            source=availability_data["source"],
            updated_at=updated_at,
            confirmed=availability_data["confirmed"],
        )

    if player.prime:
        required = (
            "recent_performance",
            "historical_peak_performance",
            "matches_sample",
        )

        if all(key in player.prime for key in required):
            result["prime"] = calculate_player_prime(
                **{
                    key: player.prime[key]
                    for key in required
                }
            )
        else:
            result["prime"] = {
                "data_available": False,
                "reason": "Incomplete prime data",
            }

    return result


def analyze_football_context(context):
    if context is None:
        return {
            "context_received": False,
            "probabilities_adjusted": False,
            "data": None,
        }

    home_heatmap = None
    away_heatmap = None

    if (
        context.home_tactics
        and context.home_tactics.heatmap_positions
    ):
        home_heatmap = calculate_player_heatmap(
            list(context.home_tactics.heatmap_positions)
        )

    if (
        context.away_tactics
        and context.away_tactics.heatmap_positions
    ):
        away_heatmap = calculate_player_heatmap(
            list(context.away_tactics.heatmap_positions)
        )

    return {
        "context_received": True,
        "data": context.model_dump(exclude_none=True),
        "probabilities_adjusted": False,
        "home_team": _analyze_team(context.home_team),
        "away_team": _analyze_team(context.away_team),
        "home_players": [
            _analyze_player(player)
            for player in context.home_players
        ],
        "away_players": [
            _analyze_player(player)
            for player in context.away_players
        ],
        "tactics": {
            "home_formation": (
                context.home_tactics.formation
                if context.home_tactics else None
            ),
            "away_formation": (
                context.away_tactics.formation
                if context.away_tactics else None
            ),
            "home_heatmap": home_heatmap,
            "away_heatmap": away_heatmap,
        },
    }
