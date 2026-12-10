from datetime import datetime
from typing import Literal, Optional

from pydantic import (
    BaseModel,
    Field,
    StrictBool,
    StrictInt,
    model_validator,
)


class DataEvidence(BaseModel):
    source: Optional[str] = None
    updated_at: Optional[datetime] = None
    confirmed: Optional[bool] = None


class PlayerAvailabilityContext(BaseModel):
    status: str
    source: str = Field(min_length=1)
    updated_at: datetime
    confirmed: StrictBool
    reason: Optional[str] = None
    reported_at: Optional[datetime] = None

    @model_validator(mode="after")
    def validate_availability(self):
        self.status = self.status.strip().lower()

        valid_statuses = {
            "available",
            "probable",
            "doubtful",
            "injured",
            "suspended",
            "unavailable",
        }

        if self.status not in valid_statuses:
            raise ValueError("Estado de disponibilidad no válido.")

        if not self.source.strip():
            raise ValueError("La fuente es obligatoria.")

        if (
            self.updated_at.tzinfo is None
            or self.updated_at.utcoffset() is None
        ):
            raise ValueError("La fecha debe incluir zona horaria.")

        if (
            self.reported_at is not None
            and (
                self.reported_at.tzinfo is None
                or self.reported_at.utcoffset() is None
            )
        ):
            raise ValueError(
                "La fecha del reporte debe incluir zona horaria."
            )

        if (
            self.status in {"injured", "suspended", "unavailable"}
            and not self.confirmed
        ):
            raise ValueError(
                "Lesiones, sanciones y ausencias deben estar confirmadas."
            )

        return self


class RecentMatchContext(BaseModel):
    team_goals: StrictInt = Field(ge=0)
    opponent_goals: StrictInt = Field(ge=0)


class HomeAwayStatsContext(BaseModel):
    venue: str
    matches_played: StrictInt = Field(gt=0)
    wins: StrictInt = Field(ge=0)
    draws: StrictInt = Field(ge=0)
    losses: StrictInt = Field(ge=0)
    goals_scored: StrictInt = Field(ge=0)
    goals_conceded: StrictInt = Field(ge=0)
    clean_sheets: StrictInt = Field(ge=0)

    @model_validator(mode="after")
    def validate_venue_stats(self):
        if self.venue not in {"home", "away"}:
            raise ValueError("La condición debe ser home o away.")

        if self.wins + self.draws + self.losses != self.matches_played:
            raise ValueError(
                "Victorias, empates y derrotas deben sumar los partidos."
            )

        if self.clean_sheets > self.matches_played:
            raise ValueError(
                "Las porterías a cero no pueden superar los partidos."
            )

        return self


class TeamContext(BaseModel):
    matches_played: Optional[int] = Field(default=None, ge=0)
    wins: Optional[int] = Field(default=None, ge=0)
    draws: Optional[int] = Field(default=None, ge=0)
    losses: Optional[int] = Field(default=None, ge=0)
    goals_scored: Optional[int] = Field(default=None, ge=0)
    goals_conceded: Optional[int] = Field(default=None, ge=0)
    clean_sheets: Optional[int] = Field(default=None, ge=0)

    recent_matches: Optional[list[RecentMatchContext]] = None
    home_away_stats: Optional[HomeAwayStatsContext] = None

    @model_validator(mode="after")
    def validate_team_stats(self):
        results = (self.wins, self.draws, self.losses)

        if self.matches_played is not None:
            if all(value is not None for value in results):
                if sum(results) != self.matches_played:
                    raise ValueError(
                        "Wins, draws and losses must equal matches played"
                    )

        if (
            self.clean_sheets is not None
            and self.matches_played is not None
            and self.clean_sheets > self.matches_played
        ):
            raise ValueError(
                "Clean sheets cannot exceed matches played"
            )

        return self


class PlayerContext(BaseModel):
    player_name: str = Field(min_length=1)
    player_id: Optional[int] = Field(default=None, gt=0, strict=True)
    lineup_role: Optional[Literal["starter", "substitute"]] = None
    expected_minutes: Optional[int] = Field(default=None, ge=1, le=130, strict=True)
    minutes_played: Optional[int] = Field(default=None, ge=0)
    goals: Optional[int] = Field(default=None, ge=0)
    assists: Optional[int] = Field(default=None, ge=0)
    fitness: Optional[dict] = None
    fatigue: Optional[dict] = None
    availability: Optional[PlayerAvailabilityContext] = None
    prime: Optional[dict] = None
    evidence: Optional[DataEvidence] = None


class TacticalContext(BaseModel):
    formation: Optional[str] = None
    players_per_line: Optional[list[int]] = None
    heatmap_positions: Optional[list[tuple[float, float]]] = None

    @model_validator(mode="after")
    def validate_tactics(self):
        if self.players_per_line is not None:
            if any(value < 0 for value in self.players_per_line):
                raise ValueError(
                    "Players per line cannot contain negative values"
                )

            if not 2 <= len(self.players_per_line) <= 4:
                raise ValueError(
                    "Formation must contain between 2 and 4 outfield lines"
                )

            if sum(self.players_per_line) != 10:
                raise ValueError(
                    "Formation must account for 10 outfield players"
                )

        if self.heatmap_positions is not None:
            for x, y in self.heatmap_positions:
                if not (0 <= x <= 100 and 0 <= y <= 100):
                    raise ValueError(
                        "Heatmap coordinates must be between 0 and 100"
                    )

        return self


class FootballAnalysisContext(BaseModel):
    home_team: Optional[TeamContext] = None
    away_team: Optional[TeamContext] = None
    home_players: list[PlayerContext] = Field(default_factory=list)
    away_players: list[PlayerContext] = Field(default_factory=list)
    home_tactics: Optional[TacticalContext] = None
    away_tactics: Optional[TacticalContext] = None
