"""Typed tournament warehouse, bounce evidence and changeover operations."""
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

Code = Annotated[str, Field(min_length=2, max_length=55, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]+$")]


class Surface(StrEnum):
    HARD = "hard"
    CLAY = "clay"


class Category(StrEnum):
    STOCK = "match_stock"
    LAB = "lab_sample"


class IncidentReason(StrEnum):
    BOUNCE = "irregular_bounce"
    WATER = "water_damage"
    LOST = "ball_missing"


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class LotInput(Input):
    code: Code
    surface: Surface
    source_ref: Code


class CanInput(Input):
    code: Code
    lot: Code
    factory_seal: Code
    category: Category


class CertificateInput(Input):
    witness_ref: Code
    observed_seal: Code
    witnessed_at: AwareDatetime
    intact: bool


class BounceInput(Input):
    sample_can: Code
    open_minutes: int = Field(ge=0, le=240)
    humidity_pct: int = Field(ge=0, le=100)
    rebound_cm: float = Field(ge=50, le=250)
    drop_height_cm: Literal[254]
    test_ref: Code


class MatchInput(Input):
    code: Code
    court: Code
    warmup_at: AwareDatetime
    closes_at: AwareDatetime
    planned_open_minutes: int = Field(ge=15, le=160)
    humidity_pct: int = Field(ge=20, le=95)
    sets: int = Field(ge=3, le=5)

    @model_validator(mode="after")
    def time_range(self):
        seconds = (self.closes_at - self.warmup_at).total_seconds()
        if not 900 <= seconds <= 21600 or self.planned_open_minutes * 60 > seconds or self.sets not in {3, 5}:
            raise ValueError("Match duration must cover the planned opened-ball time and use a three- or five-set format")
        return self


class AnalysisInput(Input):
    lot: Code


class RecheckInput(Input):
    lot: Code
    match: Code | None = None
    target_open_minutes: int | None = Field(default=None, ge=15, le=160)
    target_humidity_pct: int | None = Field(default=None, ge=20, le=95)

    @model_validator(mode="after")
    def standalone_needs_targets(self):
        if self.match is None and (self.target_open_minutes is None or self.target_humidity_pct is None):
            raise ValueError("A standalone recheck requires target opening minutes and humidity")
        return self


class AllocationInput(Input):
    can_code: Code
    prediction_job: int = Field(gt=0)


class OpeningInput(Input):
    umpire_ref: Code
    opened_at: AwareDatetime
    observed_seal: Code


class IncidentInput(Input):
    incident_ref: Code
    reason: IncidentReason
