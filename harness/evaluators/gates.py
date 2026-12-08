"""Research quality gates.

Each gate returns PASS | WARNING | FAIL | NOT_EVALUATED with an explicit rubric and
supporting explanation. A section cannot receive an unrestricted PASS when it has
unresolved critical findings, fabricated citations, unsupported central claims, or
missing mandatory requirements.
"""
from __future__ import annotations

from ..models import GateStatus, QualityGateResult

GATES = {
    "research_problem_gap": "Research problem and gap",
    "objectives_research_questions": "Objectives and research questions",
    "literature_evidence": "Literature and evidence",
    "theoretical_conceptual_framework": "Theoretical and conceptual framework",
    "methodology": "Methodology",
    "technical_feasibility": "Technical feasibility",
    "scope_limitations": "Scope and limitations",
    "academic_integrity": "Academic integrity",
    "cross_chapter_alignment": "Cross-chapter alignment",
    "defense_readiness": "Research defense readiness",
}

# spectrum of rubric criteria per gate
RUBRICS: dict[str, list[str]] = {
    "research_problem_gap": [
        "Problem is clearly stated and significant",
        "Research gap is explicitly justified with sources",
    ],
    "objectives_research_questions": [
        "Objectives are specific and measurable",
        "Research questions align with objectives",
    ],
    "literature_evidence": [
        "Citations are present and verifiable",
        "Claims are supported by specific evidence, not just titles",
        "No fabricated or unsupported citations",
    ],
    "theoretical_conceptual_framework": [
        "Framework is relevant and consistent with the research questions",
    ],
    "methodology": [
        "Methodology is appropriate to the objectives",
        "Instruments/sampling/tools are described",
        "Validity and reliability are addressed",
    ],
    "technical_feasibility": [
        "Proposed architecture is feasible",
        "Technology choices are justified and alternatives considered",
    ],
    "scope_limitations": [
        "Scope is explicit and bounded",
        "Limitations are acknowledged",
        "No feature drift outside approved scope",
    ],
    "academic_integrity": [
        "No evidence of fabrication, plagiarism, or misrepresentation",
        "No retracted sources used as fact",
    ],
    "cross_chapter_alignment": [
        "Traceability matrix is consistent",
        "Objectives have corresponding methodology and results",
        "Conclusions are supported by results",
    ],
    "defense_readiness": [
        "Candidate can defend gaps with evidence",
        "No unresolved research blockers without a plan",
    ],
}


def evaluate_gate(
    gate: str,
    *,
    findings: list[dict] | None = None,
    status_override: GateStatus | None = None,
    summary: str = "",
) -> QualityGateResult:
    """Compute a gate result from structured findings (or an explicit override)."""
    findings = findings or []
    critical_count = sum(1 for f in findings if f.get("severity") == "Critical" and f.get("status", "open") == "open")
    major_count = sum(1 for f in findings if f.get("severity") == "Major" and f.get("status", "open") == "open")
    label = GATES.get(gate, gate)

    if status_override:
        return QualityGateResult(gate=gate, label=label, status=status_override, rubric=RUBRICS.get(gate, []))

    # A gate is NOT_EVALUATED by default if we had no evidence to decide (per config philosophy).
    if critical_count == 0 and major_count == 0 and not findings:
        return QualityGateResult(
            gate=gate,
            label=label,
            status=GateStatus.not_evaluated,
            explanation="No findings supplied; cannot certify a PASS.",
            rubric=RUBRICS.get(gate, []),
        )

    if critical_count > 0:
        return QualityGateResult(
            gate=gate,
            label=label,
            status=GateStatus.fail,
            explanation=f"{critical_count} unresolved critical finding(s); cannot PASS.",
            rubric=RUBRICS.get(gate, []),
        )

    if major_count > 0:
        return QualityGateResult(
            gate=gate,
            label=label,
            status=GateStatus.warning,
            explanation=f"{major_count} unresolved major finding(s).",
            rubric=RUBRICS.get(gate, []),
        )

    return QualityGateResult(
        gate=gate,
        label=label,
        status=GateStatus.pass_,
        explanation="No critical or major open findings.",
        rubric=RUBRICS.get(gate, []),
    )