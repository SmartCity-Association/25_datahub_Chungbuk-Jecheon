from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class LlmQualityType(StrEnum):
    ANSWER_FAILURE = "answer_failure"
    UNGROUNDED = "ungrounded"


class QualityPopulation(BaseModel):
    eligible_terminal_answers: int
    groundedness_evaluated_answers: int
    blocked_answers: int
    legacy_excluded_answers: int
    judge_coverage: float


class QualityCard(BaseModel):
    count: int
    rate: float
    denominator: int
    previous_count: int
    delta_count: int


class UngroundedCard(QualityCard):
    threshold: float | None = None
    threshold_mixed: bool = False


class QualityRecommendation(BaseModel):
    code: str
    title: str
    description: str
    actions: list[str]


class QualityDataQuality(BaseModel):
    metadata_inconsistent_count: int
    missing_request_link_count: int


class LlmQualitySummaryResponse(BaseModel):
    month: str
    timezone: str
    population: QualityPopulation
    answer_failure: QualityCard
    ungrounded: UngroundedCard
    recommendations: dict[LlmQualityType, QualityRecommendation | None]
    data_quality: QualityDataQuality


class LlmQualityEntry(BaseModel):
    id: str
    question_excerpt: str
    final_score: float | None = None
    occurred_at: datetime


class LlmQualityEntriesResponse(BaseModel):
    type: LlmQualityType
    items: list[LlmQualityEntry]
    total: int
    page: int = Field(ge=1)
    size: int = Field(ge=1, le=20)
    has_next: bool
    recommendation: QualityRecommendation | None = None
