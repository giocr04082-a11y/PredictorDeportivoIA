from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, StrictBool, StrictInt, StrictStr, model_validator


class MarketEvidence(BaseModel):
    source: StrictStr = Field(min_length=1)
    matches_available: StrictInt = Field(ge=0)
    updated_at: Optional[datetime] = None
    sufficient_data: bool = False

    @model_validator(mode="after")
    def validate_evidence(self):
        if not self.source.strip():
            raise ValueError("La fuente es obligatoria.")

        if self.sufficient_data and self.matches_available == 0:
            raise ValueError(
                "No puede existir suficiencia de datos sin partidos disponibles."
            )

        return self


class TeamMatchMarketStats(BaseModel):
    team_id: StrictInt = Field(gt=0)
    total_shots: Optional[StrictInt] = Field(default=None, ge=0)
    shots_on_target: Optional[StrictInt] = Field(default=None, ge=0)
    corners: Optional[StrictInt] = Field(default=None, ge=0)
    yellow_cards: Optional[StrictInt] = Field(default=None, ge=0)
    red_cards: Optional[StrictInt] = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_shots(self):
        if (
            self.total_shots is not None
            and self.shots_on_target is not None
            and self.shots_on_target > self.total_shots
        ):
            raise ValueError(
                "Los tiros a puerta no pueden superar los tiros totales."
            )

        return self


class PlayerMatchMarketStats(BaseModel):
    player_id: StrictInt = Field(gt=0)
    player_name: StrictStr = Field(min_length=1)
    team_id: StrictInt = Field(gt=0)
    minutes_played: Optional[StrictInt] = Field(default=None, ge=0)
    is_substitute: Optional[StrictBool] = None
    total_shots: Optional[StrictInt] = Field(default=None, ge=0)
    shots_on_target: Optional[StrictInt] = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_player_stats(self):
        if not self.player_name.strip():
            raise ValueError("El nombre del jugador es obligatorio.")

        if (
            self.total_shots is not None
            and self.shots_on_target is not None
            and self.shots_on_target > self.total_shots
        ):
            raise ValueError(
                "Los tiros a puerta no pueden superar los tiros totales."
            )

        return self
