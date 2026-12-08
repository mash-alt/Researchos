"""Multi-model review pipeline.

Pipeline (event-driven, affected-section focused):
1. Identify affected section
2. Load only relevant context/evidence
3. Run Layer A deterministic validation
4. Assign independent specialist reviewers
5. Run in parallel (no reviewers see each other's findings in round 1)
6. Validate structured output
7. Compare/aggregate findings; identify disagreements
8. Consolidate prioritized recommendations
9. (Researcher approves; apply; revalidate)

Disagreement is NOT resolved by majority; it is resolved by evidence,
institutional requirements, constraints, and human judgment.
"""
from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any, Callable

from ..config import Settings
from ..models import Finding, ReviewerOutput
from ..providers.client import ChatRequest, ProviderClient
from ..routing.routing import Router

# Reviewer role -> research task (drives model routing)
REVIEWER_TO_TASK = {
    "methodology-reviewer": "research-methodology",
    "literature-reviewer": "literature-synthesis",
    "academic-writer": "academic-writing",
    "citation-verifier": "literature-synthesis",
    "claim-verifier": "evidence-evaluation",
    "critical-reviewer": "critical-review",
    "technical-evaluator": "technical-feasibility",
    "chapter-alignment-reviewer": "cross-chapter-alignment",
    "defense-panelist": "defense-simulation",
    "lead-researcher": "primary-orchestration",
}


@dataclass
class ReviewRun:
    section: str
    mode: str
    reviewer_outputs: list[ReviewerOutput] = field(default_factory=list)
    aggregated: ReviewerOutput = None
    disagreements: list[dict] = field(default_factory=list)
    deterministic_findings: list[dict] = field(default_factory=list)
    report_path: str = ""

    @property
    def severity_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for r in self.reviewer_outputs:
            for f in r.findings:
                counts[f.severity.value] = counts.get(f.severity.value, 0) + 1
        return counts


def extract_reviewer_output(payload: dict[str, Any]) -> ReviewerOutput:
    """Validate/tolerate a model's JSON into ReviewerOutput."""
    if isinstance(payload, ReviewerOutput):
        return payload
    findings = []
    for f in payload.get("findings", []) or []:
        try:
            findings.append(Finding(**f))
        except Exception:  # noqa: BLE001
            continue
    return ReviewerOutput(
        section=payload.get("section", ""),
        findings=findings,
        quality_gates=payload.get("quality_gates", {}),
        summary=payload.get("summary", ""),
        structured_valid=False if payload.get("invalid") else True,
    )


def validate_requires_approval(decision) -> bool:
    return bool(getattr(decision, "requires_approval", False))


class ReviewPipeline:
    def __init__(self, settings: Settings, client: ProviderClient):
        self.settings = settings
        self.client = client
        self.router = Router(settings)

    def _reviewer_models(self, role: str) -> str:
        task = REVIEWER_TO_TASK.get(role, "preliminary-review")
        decision = self.router.route(task)
        return decision.model

    async def run(
        self,
        *,
        section: str,
        mode: str,
        content: str,
        context: str = "",
        reviewer_roles: list[str] | None = None,
        approve_paid: bool = False,
        run_callback: Callable[[ChatRequest], Any] | None = None,
    ) -> ReviewRun:
        """Run the review for one affected section."""
        mode_cfg = self.settings.evaluation.get("profiles", {}).get(mode, {})
        roles = reviewer_roles or mode_cfg.get("reviewers", [])
        run = ReviewRun(section=section, mode=mode)

        # Parallel independent reviews. Do NOT share other reviewers' findings in round 1.
        async def run_one(role: str, content_, context_):
            prompt = self._build_reviewer_prompt(role, section, content_, context_)
            req = ChatRequest(
                model=self._reviewer_models(role),
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
                response_json_schema={"type": "object", "properties": {"section": {"type": "string"}, "findings": {"type": "array"}, "summary": {"type": "string"}}},
                max_tokens=6000,
                task=f"review-{role}",
            )
            # Reroute: allow a free preliminary reviewer or use paid reviewer
            decision = self.router.route(REVIEWER_TO_TASK.get(role, "preliminary-review"))
            if decision.requires_approval and not approve_paid:
                # skip paid reviewer -> mark as NOT_EVALUATED
                return ReviewerOutput(section=section, findings=[], summary="skipped-paid")
            final_model = decision.model
            req.model = final_model
            if run_callback:
                run_callback(req)
            try:
                raw = await self.client.chat(req)
            except Exception as e:  # noqa: BLE001
                return ReviewerOutput(section=section, findings=[], summary=f"error:{e}")
            try:
                payload = json.loads(raw.content)
            except json.JSONDecodeError:
                return ReviewerOutput(section=section, findings=[], summary="invalid-json", structured_valid=False)
            return extract_reviewer_output(payload)

        results = await asyncio.gather(*[run_one(r, content, context) for r in roles])
        run.reviewer_outputs = [r for r in results]

        # Consolidation
        run.aggregated = self._aggregate(run.reviewer_outputs, section)
        run.disagreements = self._disagreements(run.reviewer_outputs)
        return run

    def _build_reviewer_prompt(self, role: str, section: str, content: str, context: str) -> str:
        return (
            f"You are the {role.replace('-', ' ')} for this academic manuscript section.\n"
            f"Section under review: {section}\n\n"
            f"Relevant approved context (do not contradict without evidence):\n{context[:40000]}\n\n"
            f"Section content:\n{content[:6000]}\n\n"
            "Produce JSON with keys: section, findings[], quality_gates, summary.\n"
            "Each finding must have: finding_id, model, section, passage, severity "
            "(Critical|Major|Moderate|Minor|Suggestion), category, explanation, evidence, "
            "confidence (0-1), uncertainty, recommended_correction, defense_impact, status.\n"
            "Do NOT fabricate evidence. If evidence is unavailable, set evidence to '' and "
            "flag the finding as requiring verification. Never rewrite; report findings only."
        )

    @staticmethod
    def _aggregate(outputs: list[ReviewerOutput], section: str) -> ReviewerOutput:
        merged: dict[str, Finding] = {}
        gate_counts: dict[str, dict[str, int]] = {}
        for out in outputs:
            for f in out.findings:
                key = (f.category, f.passage[:80], f.severity.value)
                if key in merged:
                    # keep the higher-severity / higher-confidence version
                    existing = merged[key]
                    if (f.severity.value, f.confidence) > (existing.severity.value, existing.confidence):
                        merged[key] = f
                else:
                    merged[key] = f
            for g, st in out.quality_gates.items():
                gate_counts.setdefault(g, {})[str(st)] = gate_counts[g].get(str(st), 0) + 1
        # A finding is NOT auto-accepted merely because most models agree.
        summary = "; ".join(o.summary for o in outputs if o.summary)
        return ReviewerOutput(section=section, findings=list(merged.values()), quality_gates={}, summary=summary)

    @staticmethod
    def _disagreements(outputs: list[ReviewerOutput]) -> list[dict]:
        """Identify obvious disagreements (contradictory claims about same passage)."""
        dis: list[dict] = []
        seen: dict[str, list[tuple[str, str]]] = {}
        for out in outputs:
            for f in out.findings:
                this_model = f.model or out.section
                for g, sev in seen.items():
                    for other_model, other_sev in sev:
                        if other_model != this_model and other_sev != f.severity.value:
                            if abs(len(g) - len(f.passage)) < 20:
                                dis.append(
                                    {"category": f.category, "passage": f.passage[:80], "models": [other_model, this_model], "severities": [other_sev, f.severity.value]}
                                )
                seen.setdefault(f.passage[:80], []).append((this_model, f.severity.value))
        return dis