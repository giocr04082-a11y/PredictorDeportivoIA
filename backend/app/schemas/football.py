from typing import Optional

from pydantic import BaseModel, Field


class DataEvidence(BaseModel):
    source: Optional[str] = None
    updated_at: Optional[str] = None
    confirmed: Optional[bool] = None


class TeamContext(BaseModel):
    matches_played: Optional[int] = Field(default=None, ge=0)
    wins: Optional[int] = Field(default=None, ge=0)
    draws: Optional[int] = Field(default=None, ge=0)
    losses: Optional[int] = Field(default=None, ge=0)
    goals_scored: Optional[int] = Field(default=None, ge=0)
    goals_conceded: Optional[int] = Field(default=None, ge=0)
    clean_sheets: Optional[int] = Field(default=None, ge=0)


class PlayerContext(BaseModel):
    player_name: str

    minutes_played: Optional[int] = Field(default=None, ge=0)
    goals: Optional[int] = Field(default=None, ge=0)
    assists: Optional[int] = Field(default=None, ge=0)

    fitness: Optional[dict] = None
    fatigue: Optional[dict] = None
    availability: Optional[dict] = None
    prime: Optional[dict] = None
    evidence: Optional[DataEvidence] = None


class TacticalContext(BaseModel):
    formation: Optional[str] = None
    players_per_line: Optional[list[int]] = None
    heatmap_positions: Optional[list[tuple[float, float]]] = None


class FootballAnalysisContext(BaseModel):
    home_team: Optional[TeamContext] = None
    away_team: Optional[TeamContext] = None

    home_players: list[PlayerContext] = Field(default_factory=list)
    away_players: list[PlayerContext] = Field(default_factory=list)

    home_tactics: Optional[TacticalContext] = None
    away_tactics: Optional[TacticalContext] = None
