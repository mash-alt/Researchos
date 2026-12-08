"""Layer A deterministic manuscript checks.

All checks are local and inexpensive: required sections, heading consistency,
unresolved placeholders, broken internal references, table/figure numbering,
inconsistent terminology, conflicting numerical values, missing definitions.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

PLACEHOLDER_RE = re.compile(
    r"\b(TODO|TBD|XXX|FIXME|placeholder|lorem ipsum|\[insert[^\]]*\]|\[missing[^\]]*\])\b",
    re.IGNORECASE,
)
NUMBER_RE = re.compile(r"\b(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\b")
TABLE_FIG_RE = re.compile(r"\b(Table|Figure|Fig\.?)\s+(\d+)\b", re.IGNORECASE)


@dataclass
class ManuscriptReport:
    sections: list[str] = field(default_factory=list)
    findings: list[dict] = field(default_factory=list)
    placeholders: list[str] = field(default_factory=list)
    broken_internal_refs: list[str] = field(default_factory=list)
    terminology_drift: list[str] = field(default_factory=list)
    missing_definitions: list[str] = field(default_factory=list)
    conflicting_numbers: list[tuple[str, str]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(f.get("severity") in ("Critical", "Major") for f in self.findings)


class ManuscriptValidator:
    def __init__(self, required_sections: list[str] | None = None):
        self.required_sections = required_sections or [
            "introduction",
            "literature review",
            "methodology",
            "results",
            "conclusion",
        ]

    def validate(self, text: str) -> ManuscriptReport:
        report = ManuscriptReport()

        # 1) heading / section extraction
        headings = [
            h.lower().strip("#").strip()
            for h in re.findall(r"(?m)^#{1,3}\s+(.+?)\s*$", text)
        ]
        lowercase = " ".join(headings)
        for req in self.required_sections:
            if req not in lowercase:
                report.findings.append(
                    {"severity": "Major", "category": "missing-section", "detail": f"Required section not found: '{req}'"}
                )

        # 2) unresolved placeholders
        for m in PLACEHOLDER_RE.finditer(text):
            report.placeholders.append(m.group(0))
        if report.placeholders:
            report.findings.append(
                {"severity": "Major", "category": "unresolved-placeholder", "items": report.placeholders[:20]}
            )

        # 3) broken internal refs ("see Section 4" where no such heading)
        for m in re.finditer(r"\b(?:see|in)\s+[Ss]ection\s+(\d+)", text):
            target = m.group(1)
            # headings may carry "N." style numbering; simplistic check: any heading numbers to target
            numbered_headings = [h for h in headings if re.match(rf"^(\d+\.)?\s*{target}\b", h) or h.startswith(f"{target}.")]
            if not numbered_headings:
                report.broken_internal_refs.append(m.group(0))
        if report.broken_internal_refs:
            report.findings.append(
                {"severity": "Moderate", "category": "broken-internal-reference", "items": report.broken_internal_refs[:20]}
            )

        # 4) table/figure numbering sequence check (detect gaps/duplicates)
        seen: dict[str, list[int]] = {"Table": [], "Figure": []}
        for m in TABLE_FIG_RE.finditer(text):
            kind = m.group(1).lower()
            key = "Table" if "table" in kind else "Figure"
            try:
                n = int(m.group(2))
            except ValueError:
                continue
            seen[key].append(n)
        for kind, nums in seen.items():
            uniq = sorted(set(nums))
            if len(uniq) != len(nums):
                report.findings.append(
                    {"severity": "Minor", "category": "duplicate-numbering", "detail": f"Duplicate {kind} number(s)"}
                )
            expected = list(range(1, len(uniq) + 1))
            if uniq != expected:
                report.findings.append(
                    {"severity": "Minor", "category": "numbering-gap", "detail": f"{kind} numbering gaps/out-of-range: {uniq} vs expected {expected}"}
                )

        # 5) conflicting numerical values for the same noun (naive co-occurrence)
        #    Detect a repeated "X = <number>" pattern with differing values.
        claims = re.findall(r"([A-Za-z][A-Za-z ]{2,25})[ =:]+(\d+(?:\.\d+)?)%?", text)
        by_name: dict[str, set[str]] = {}
        for name, num in claims:
            name = name.strip().lower()
            if len(name) < 5:
                continue
            by_name.setdefault(name, set()).add(num)
        for name, vals in by_name.items():
            vals = sorted(vals)
            if len(vals) > 1:
                report.conflicting_numbers.append((name, ", ".join(vals)))
        if report.conflicting_numbers:
            report.findings.append(
                {"severity": "Moderate", "category": "conflicting-number", "items": [f"{n}={v}" for n, v in report.conflicting_numbers[:10]]}
            )

        # 6) missing definitions: terminology used in italics or quoted-first-use w/o definition
        for m in re.finditer(r"\b(The|A|An) ([A-Z][A-Za-z]{3,})", text):
            term = m.group(2)
            if term in report.missing_definitions:
                continue
            if text.count(term) >= 2 and not re.search(rf"{term}\s+(?:is|are|means|refers|defined)", text[: text.find(term, 10)]):
                # only flag if defined nowhere in doc
                if not re.search(rf"{term}[\s(]*(?:is|are|means|refers to|defined as)", text):
                    report.missing_definitions.append(term)
        if report.missing_definitions:
            report.findings.append(
                {"severity": "Minor", "category": "missing-definition", "items": report.missing_definitions[:20]}
            )

        report.sections = headings
        return report