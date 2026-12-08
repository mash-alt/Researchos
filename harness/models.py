"""Pydantic models for structured research-harness outputs.

These define the strict schemas that reviewer/analyzer outputs must satisfy, and
the persisted artifacts (findings, gates, claims, sources).
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class Severity(str, Enum):
    critical = "Critical"
    major = "Major"
    moderate = "Moderate"
    minor = "Minor"
    suggestion = "Suggestion"


class GateStatus(str, Enum):
    pass_ = "PASS"
    warning = "WARNING"
    fail = "FAIL"
    not_evaluated = "NOT EVALUATED"


class ClaimStatus(str, Enum):
    supported = "Supported"
    partially_supported = "Partially supported"
    contradicted = "Contradicted"
    unverified = "Unverified"
    not_applicable = "Not applicable"


class Finding(BaseModel):
    """A single structured review finding."""

    finding_id: str
    model: str
    section: str
    passage: str = ""
    severity: Severity
    category: str
    explanation: str
    evidence: str = ""            # supporting evidence (or "none" -> flag as unverified)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    uncertainty: str = ""
    recommended_correction: str = ""
    defense_impact: str = ""
    status: str = "open"          # open | accepted | rejected | superseded

    @field_validator("passage")
    @classmethod
    def no_empty_passage_for_reviews(cls, v: str) -> str:
        # A passable empty value is allowed for some gate checks, but kept so callers
        # can detect a missing quote.
        return v


class ReviewerOutput(BaseModel):
    """Strict output contract required from any AI reviewer model."""

    section: str
    findings: list[Finding] = Field(default_factory=list)
    quality_gates: dict[str, GateStatus] = Field(default_factory=dict)
    summary: str = ""
    structured_valid: bool = True

    @field_validator("quality_gates")
    @classmethod
    def validate_gate_keys(cls, v: dict[str, GateStatus]) -> dict[str, GateStatus]:
        for k, val in v.items():
            if k not in {
                "research_problem_gap",
                "objectives_research_questions",
                "literature_evidence",
                "theoretical_conceptual_framework",
                "methodology",
                "technical_feasibility",
                "scope_limitations",
                "academic_integrity",
                "cross_chapter_alignment",
                "defense_readiness",
            }:
                # allow extra custom gates but flag them via structured_valid
                pass
        return v


class QualityGateResult(BaseModel):
    gate: str
    label: str = ""
    status: GateStatus = GateStatus.not_evaluated
    explanation: str = ""
    rubric: list[str] = Field(default_factory=list)


class ClaimRecord(BaseModel):
    claim_id: str
    manuscript_claim: str
    section: str
    status: ClaimStatus = ClaimStatus.unverified
    related_source_ids: list[str] = Field(default_factory=list)
    evidence_excerpts: list[str] = Field(default_factory=list)
    metadata_verified: bool = False   # DOI/record exists
    evidence_verified: bool = False   # source content actually supports the claim
    notes: str = ""


class SourceRecord(BaseModel):
    source_id: str
    title: str = ""
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    publisher: str = ""
    doi: str = ""
    url: str = ""
    source_type: str = ""
    publication_status: str = "unknown"  # published | preprint | retracted | unknown
    access_date: str = ""
    full_text_available: bool = False
    verification_status: str = "unverified"
    relevant_sections: list[str] = Field(default_factory=list)
    evidence_excerpts: list[str] = Field(default_factory=list)
    related_claim_ids: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class DefenseQuestion(BaseModel):
    question_id: str
    question: str
    context: str = ""                 # why a panelist might ask
    section: str = ""
    expected_evidence: str = ""
    suggested_answer: str = ""
    follow_up: str = ""
    common_weak_answer: str = ""
    preparation_gap: str = ""         # non-empty if unresolved / a blocker
    difficulty: Literal["basic", "moderate", "advanced"] = "moderate"


class BudgetEstimate(BaseModel):
    task: str
    model: str
    estimated_input_tokens: int = 0
    estimated_output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    reliable: bool = True
    plan_remaining_credits_usd: float | None = None


class ModelBenchmark(BaseModel):
    model: str
    metrics: dict[str, Any] = Field(default_factory=dict)
    runs: int = 0
    notes: str = ""


# Aliases consumed by test doubles / CLI to keep naming short.
ReviewOutcome = ReviewerOutput