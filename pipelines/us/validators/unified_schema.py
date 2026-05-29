"""
Pydantic v2 validators for the US 16-city unified events + demographics schemas.

References:
  - us_16city_ingestion_plan_v2.md §2 (events schema) + Phase 0 adjustment #1
    (source_license is in the canonical schema)
  - us_16city_ingestion_plan_v2.md §3 (demographics schema)

Usage:
    from pipelines.us.validators.unified_schema import (
        validate_events_dataframe, validate_demographics_dataframe,
    )

    errors = validate_events_dataframe(events_df)
    if errors:
        raise ValueError(f"{len(errors)} schema violations: {errors[:5]}")

The validators check per-row constraints — dtype enforcement happens during
parquet write (see `BaseAdapter.write_unified_parquet`). The Pydantic models
exist primarily to make the schema unambiguous and serializable for tests
and downstream consumers.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

# ---------------------------------------------------------------------------
# Allowed enumerations
# ---------------------------------------------------------------------------

ALLOWED_CITY_IDS: frozenset[str] = frozenset({
    "NYC", "BOS", "CHI", "SFO", "PHI", "SEA", "DC",  "SAN",
    "PHX", "DEN", "DET", "ATL", "AUS", "DAL", "MIN", "CIN",
})

ALLOWED_UNIFIED_CATEGORIES: frozenset[str] = frozenset({
    "homicide",
    "sexual_assault",
    "robbery",
    "aggravated_assault",
    "simple_assault",
    "burglary",
    "larceny_theft",
    "motor_vehicle_theft",
    "arson",
    "property_destruction_vandalism",
    "drug_weapon_public_order",
})


# ---------------------------------------------------------------------------
# Events model
# ---------------------------------------------------------------------------

class UnifiedEventRow(BaseModel):
    """Single row of the unified-events parquet schema."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    incident_id: str = Field(min_length=1)
    city_id: str
    type_unified: str
    type_local: str | None = None
    occurred_at: datetime
    reported_at: datetime | None = None
    lat: Annotated[float, Field(ge=-90.0, le=90.0)]
    lng: Annotated[float, Field(ge=-180.0, le=180.0)]
    spatial_uncertainty: Annotated[float, Field(ge=0.0)]
    h3_r9: str | None = None
    h3_r8: str | None = None
    source_system: str = Field(min_length=1)
    source_license: str = Field(min_length=1)
    ingested_at: datetime

    @field_validator("city_id")
    @classmethod
    def _city_in_cohort(cls, v: str) -> str:
        if v not in ALLOWED_CITY_IDS:
            raise ValueError(f"city_id '{v}' not in cohort {sorted(ALLOWED_CITY_IDS)}")
        return v

    @field_validator("type_unified")
    @classmethod
    def _type_in_taxonomy(cls, v: str) -> str:
        if v not in ALLOWED_UNIFIED_CATEGORIES:
            raise ValueError(
                f"type_unified '{v}' not in taxonomy {sorted(ALLOWED_UNIFIED_CATEGORIES)}"
            )
        return v


# ---------------------------------------------------------------------------
# Demographics model
# ---------------------------------------------------------------------------

class UnifiedDemographicsRow(BaseModel):
    """Single row of the per-cell demographics parquet schema (v2 §3)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    h3_r9: str = Field(min_length=1)
    population: Annotated[int, Field(ge=0)]
    pct_black: Annotated[float, Field(ge=0.0, le=1.0)]
    pct_hispanic: Annotated[float, Field(ge=0.0, le=1.0)]
    pct_asian: Annotated[float, Field(ge=0.0, le=1.0)]
    pct_minority: Annotated[float, Field(ge=0.0, le=1.0)]
    adi_score: Annotated[float, Field(ge=0.0, le=100.0)]
    adi_decile: Annotated[int, Field(ge=1, le=10)]


# ---------------------------------------------------------------------------
# DataFrame-level validators
# ---------------------------------------------------------------------------

def _required_columns(model: type[BaseModel]) -> list[str]:
    return list(model.model_fields.keys())


def validate_events_dataframe(df: pd.DataFrame) -> list[ValidationError]:
    """Validate every row of an events DataFrame against UnifiedEventRow.

    Returns a list of `pydantic.ValidationError` instances (empty list if
    the DataFrame is fully valid). Also surfaces missing-column errors
    by raising a single synthetic ValidationError-equivalent.
    """
    errors: list[ValidationError] = []
    required = _required_columns(UnifiedEventRow)
    missing = [c for c in required if c not in df.columns]
    if missing:
        # Mirror Pydantic's shape so downstream consumers can format uniformly
        from pydantic_core import PydanticCustomError
        from pydantic_core import InitErrorDetails
        try:
            UnifiedEventRow.model_validate({})  # forces a ValidationError we can extend
        except ValidationError as exc:  # pragma: no cover - intentional surface
            errors.append(exc)
        return errors

    for idx, row in df.iterrows():
        record = row.to_dict()
        # pandas NaT/NaN handling
        for k, v in list(record.items()):
            if pd.isna(v) if not isinstance(v, (list, dict)) else False:
                record[k] = None
        try:
            UnifiedEventRow.model_validate(record)
        except ValidationError as exc:
            errors.append(exc)
    return errors


def validate_demographics_dataframe(df: pd.DataFrame) -> list[ValidationError]:
    """Validate every row of a demographics DataFrame against UnifiedDemographicsRow.

    Returns a list of `pydantic.ValidationError` instances (empty if valid).
    """
    errors: list[ValidationError] = []
    required = _required_columns(UnifiedDemographicsRow)
    missing = [c for c in required if c not in df.columns]
    if missing:
        try:
            UnifiedDemographicsRow.model_validate({})
        except ValidationError as exc:  # pragma: no cover
            errors.append(exc)
        return errors

    for idx, row in df.iterrows():
        record = row.to_dict()
        for k, v in list(record.items()):
            if pd.isna(v) if not isinstance(v, (list, dict)) else False:
                record[k] = None
        try:
            UnifiedDemographicsRow.model_validate(record)
        except ValidationError as exc:
            errors.append(exc)
    return errors
