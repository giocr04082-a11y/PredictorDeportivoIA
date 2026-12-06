from app.schemas.football import (
    FootballAnalysisContext,
    PlayerContext,
    TeamContext,
    TacticalContext,
)


def test_football_context_accepts_empty_data():
    context = FootballAnalysisContext()

    assert context.home_team is None
    assert context.away_team is None
    assert context.home_players == []
    assert context.away_players == []


def test_team_context_accepts_statistics():
    team = TeamContext(
        matches_played=10,
        wins=6,
        draws=2,
        losses=2,
        goals_scored=18,
        goals_conceded=9,
        clean_sheets=4,
    )

    assert team.matches_played == 10
    assert team.wins == 6


def test_player_context_accepts_optional_information():
    player = PlayerContext(
        player_name="Jugador de prueba",
        minutes_played=900,
        goals=10,
        assists=5,
    )

    assert player.player_name == "Jugador de prueba"
    assert player.minutes_played == 900
    assert player.fitness is None


def test_tactical_context_accepts_formation():
    tactics = TacticalContext(
        formation="4-3-3",
        players_per_line=[4, 3, 3],
    )

    assert tactics.formation == "4-3-3"
    assert tactics.players_per_line == [4, 3, 3]
