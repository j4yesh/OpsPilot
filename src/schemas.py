"""Structured output models."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


def _not_blank(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("must not be blank")
    return value


# A validator, because some providers reject `minLength` in structured output schemas.
NonEmptyStr = Annotated[str, AfterValidator(_not_blank)]


class Service(StrEnum):
    CHECKOUT = "checkout"
    AUTH = "auth"
    PAYMENTS = "payments"
    REDIS = "redis"
    DB = "db"


class Severity(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class IncidentReport(BaseModel):
    """Validated result of an incident investigation."""

    model_config = ConfigDict(extra="forbid")

    root_cause: NonEmptyStr = Field(
        description="Underlying cause of the incident, not just the symptom."
    )
    affected_service: Service = Field(description="Service where the fault was found.")
    severity: Severity = Field(description="Impact level, following the matching runbook.")
    recommended_fix: NonEmptyStr = Field(
        description="Concrete remediation steps based on the matching runbook."
    )
    evidence_log_lines: list[NonEmptyStr] = Field(
        min_length=1,
        description="Redacted log lines, copied verbatim, that support the root cause.",
    )
