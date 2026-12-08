"""Evidence registry and claim-to-evidence mapping (deterministic + AI-assisted).

Distinguishes METADATA verification (a DOI/record exists) from EVIDENCE
verification (the source actually supports the manuscript's claim). A valid DOI
does NOT prove a claim is supported.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .models import ClaimStatus

SUPPORTED_STATUSES = {c.value for c in ClaimStatus}


@dataclass
class ClaimMapping:
    claim_id: str
    claim: str
    section: str
    status: ClaimStatus
    metadata_verified: bool
    evidence_verified: bool
    sources: list[str] = field(default_factory=list)
    notes: str = ""


def validate_doi_structural(doi: str) -> bool:
    """Structural DOI validity check (metadata existence requires a live lookup)."""
    if not doi or not re.match(r"^10\.\d{4,9}/[^\s]+$", doi.strip()):
        return False
    return 3 <= len(doi.strip()) <= 255


def status_guess(*, has_citation: bool, metadata_verified: bool, evidence_verified: bool, evidence_excerpts: bool) -> ClaimStatus:
    """Infer the most conservative claim status from available signals."""
    if not has_citation:
        return ClaimStatus.unverified
    if not metadata_verified:
        return ClaimStatus.unverified
    if not evidence_verified:
        # Metadata exists but the source content has not been checked against the claim.
        return ClaimStatus.partially_supported if evidence_excerpts else ClaimStatus.unverified
    if evidence_excerpts and evidence_verified:
        return ClaimStatus.supported
    return ClaimStatus.unverified


def evaluate_claim_to_evidence(
    claim: dict,
    sources: dict[str, dict],
) -> ClaimMapping:
    """Map one claim to its sources and determine verification status.

    Never marks a claim fully supported when only title/abstract was reviewed and
    the required supporting evidence is unavailable.
    """
    related = claim.get("related_source_ids", [])
    excerpts = claim.get("evidence_excerpts", [])

    metadata_verified = False
    evidence_verified = False
    for sid in related:
        src = sources.get(sid)
        if not src:
            continue
        # metadata: DOI structurally valid OR a source record was confirmed to exist
        if src.get("doi") and validate_doi_structural(src["doi"]):
            metadata_verified = True
        elif src.get("verification_status") in ("metadata-verified", "resolved"):
            metadata_verified = True
        # evidence: only when the source record explicitly notes content was checked
        if src.get("verification_status") in ("evidence-verified", "content-verified", "supported"):
            evidence_verified = True

    has_citation = bool(related and excerpts)
    status = status_guess(
        has_citation=has_citation,
        metadata_verified=metadata_verified,
        evidence_verified=evidence_verified,
        evidence_excerpts=bool(excerpts),
    )

    notes = []
    if metadata_verified and not evidence_verified:
        notes.append("Metadata exists (DOI/record valid) but source content has NOT been "
                     "checked against the claim; do not treat as fully supported.")
    if not excerpts and related:
        notes.append("No supporting excerpt captured for the cited source.")

    return ClaimMapping(
        claim_id=claim["claim_id"],
        claim=claim.get("manuscript_claim", ""),
        section=claim.get("section", ""),
        status=status,
        metadata_verified=metadata_verified,
        evidence_verified=evidence_verified,
        sources=related,
        notes="; ".join(notes),
    )