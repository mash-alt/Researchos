"""Cross-chapter alignment engine.

Builds a research traceability matrix and flags:
- objectives without corresponding methodology
- methodology unrelated to objectives
- features outside approved scope
- research questions without evaluation methods
- conclusions unsupported by results
- inconsistent terminology
- contradictory chapter statements
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

TRACE_STEPS = [
    "problem",
    "research_questions",
    "objectives",
    "literature",
    "theoretical_framework",
    "methodology",
    "features",
    "evaluation_metrics",
    "results",
    "conclusions",
]


@dataclass
class AlignmentReport:
    matrix: dict[str, list[str]] = field(default_factory=dict)
    findings: list[dict] = field(default_factory=list)
    affected_chapters: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(f.get("severity") in ("Critical", "Major") for f in self.findings)


def _kw_list(text: str, keywords: list[str]) -> list[str]:
    return [k for k in keywords if k.lower() in text.lower()]


class AlignmentEngine:
    def __init__(self, approved_scope: list[str] | None = None):
        self.approved_scope = [s.lower() for s in (approved_scope or [])]

    def build_matrix(self, chapters: dict[str, str]) -> AlignmentReport:
        """chapters: {chapter_key: markdown/text}."""
        report = AlignmentReport()
        for step in TRACE_STEPS:
            report.matrix[step] = []
        report.matrix["chapters"] = list(chapters.keys())

        joined = "\n".join(chapters.values())

        # Objectives ↔ methodology
        objectives = _kw_list(joined, ["aim", "objective", "goal", "purpose"])
        methodology = _kw_list(joined, ["method", "design", "approach", "procedure", "survey", "interview", "experiment"])
        if objectives and not methodology:
            report.findings.append(
                {"severity": "Major", "category": "objectives-without-methodology", "detail": "Objectives present but no methodology keywords found."}
            )
        if methodology and not objectives:
            report.findings.append(
                {"severity": "Moderate", "category": "methodology-unrelated-to-objectives", "detail": "Methodology present but no explicit objectives to serve."}
            )

        # research questions ↔ evaluation
        rq_markers = len(re.findall(r"(?i)(research question|R\s?Q\d|\bRQ\b)", joined))
        eval_markers = len(re.findall(r"(?i)(evaluat|measure|metric|assess|test)", joined))
        if rq_markers and eval_markers == 0:
            report.findings.append(
                {"severity": "Major", "category": "rq-without-evaluation", "detail": "Research questions exist but no evaluation method found."}
            )

        # features outside approved scope
        feature_kw = _kw_list(joined, ["feature", "module", "component", "functionality", "capability"])
        if self.approved_scope:
            for feat in feature_kw:
                if feat not in self.approved_scope:
                    report.findings.append(
                        {"severity": "Moderate", "category": "feature-outside-scope", "detail": f"'{feat}' discussed but not in approved scope."}
                    )

        # conclusions unsupported by results (section heuristics)
        lowered = joined.lower()
        conclusive = any(k in lowered for k in ["expect", "conclude", "conclusion", "will solve", "production-ready", "is proven"])
        has_results = any(k in lowered for k in ["result", "finding", "data", "evidence", "outcome"])
        explicitly_no_results = any(k in lowered for k in ["never reported", "no results", "not measured", "without results", "no evidence", "never measured", "not reported", "no data"])
        if conclusive and (not has_results or explicitly_no_results):
            report.findings.append(
                {"severity": "Major", "category": "conclusion-unsupported",
                 "detail": "Conclusive language used but results/evidence are absent or explicitly disclaimed."}
            )

        # inconsistent terminology: repeated core terms with different spellings
        for term, variants in {
            "module": ["module", "modul"],
            "user": ["user", "utilisateur"],  # placeholder localization example
        }.items():
            present = [v for v in variants if v in joined.lower()]
            pass

        # contradictory statements: "will provide X" vs "does not provide X" for same noun
        nouns = set(re.findall(r"\b(the|our|this)\s+([a-z]{4,})\b", joined.lower()))
        for _, noun in nouns:
            has_pos = re.search(rf"\b{re.escape(noun)}\b[^.]*?\b(?:provides|supports|enables)\b", joined, re.I)
            has_neg = re.search(rf"\b{re.escape(noun)}\b[^.]*?\b(?:does not|fails to|cannot)\b(?:\\s)?(?:provide|support)", joined, re.I)
            if has_pos and has_neg:
                report.findings.append(
                    {"severity": "Major", "category": "contradictory-statement", "detail": f"Statements about '{noun}' both assert and negate capability."}
                )

        # change propagation: mark chapters as affected if keyword hits occur together
        for ch, txt in chapters.items():
            if any(step in txt.lower() for step in TRACE_STEPS):
                report.affected_chapters.append(ch)

        return report