import pytest
from pydantic import ValidationError

from app.schemas.football_markets import (
    MarketEvidence,
    PlayerMatchMarketStats,
    TeamMatchMarketStats,
)


def test_team_market_stats_accept_valid_data():
    stats = TeamMatchMarketStats(
        team_id=33,
        total_shots=15,
        shots_on_target=6,
        corners=7,
        yellow_cards=2,
        red_cards=0,
    )
    assert stats.total_shots == 15
    assert stats.corners == 7


def test_team_market_stats_accept_missing_data():
    stats = TeamMatchMarketStats(team_id=33)
    assert stats.total_shots is None
    assert stats.corners is None


def test_team_market_stats_reject_shots_on_target_above_total():
    with pytest.raises(ValidationError):
        TeamMatchMarketStats(
            team_id=33,
            total_shots=5,
            shots_on_target=6,
        )


def test_team_market_stats_reject_negative_values():
    with pytest.raises(ValidationError):
        TeamMatchMarketStats(team_id=33, corners=-1)


def test_player_market_stats_accept_valid_data():
    stats = PlayerMatchMarketStats(
        player_id=100,
        player_name="Jugador de prueba",
        team_id=33,
        minutes_played=90,
        total_shots=4,
        shots_on_target=2,
    )
    assert stats.total_shots == 4


def test_player_market_stats_reject_shots_on_target_above_total():
    with pytest.raises(ValidationError):
        PlayerMatchMarketStats(
            player_id=100,
            player_name="Jugador de prueba",
            team_id=33,
            total_shots=2,
            shots_on_target=3,
        )


def test_market_evidence_accepts_valid_data():
    evidence = MarketEvidence(
        source="API-Football",
        matches_available=10,
        sufficient_data=True,
    )
    assert evidence.sufficient_data is True


def test_market_evidence_rejects_sufficiency_without_matches():
    with pytest.raises(ValidationError):
        MarketEvidence(
            source="API-Football",
            matches_available=0,
            sufficient_data=True,
        )


def test_market_evidence_rejects_empty_source():
    with pytest.raises(ValidationError):
        MarketEvidence(
            source=" ",
            matches_available=5,
        )


@pytest.mark.parametrize("value", [True, False])
def test_player_market_stats_accepts_substitute_boolean(value):
    stats = PlayerMatchMarketStats(
        player_id=100,
        player_name="Jugador de prueba",
        team_id=33,
        is_substitute=value,
    )
    assert stats.is_substitute is value


def test_player_market_stats_rejects_non_boolean_substitute():
    with pytest.raises(ValidationError):
        PlayerMatchMarketStats(
            player_id=100,
            player_name="Jugador de prueba",
            team_id=33,
            is_substitute="false",
        )
