"""Tests for claim-to-evidence mapping — metadata vs evidence verification."""
from harness.evidence import evaluate_claim_to_evidence
from harness.models import ClaimStatus


def test_metadata_does_not_imply_supported():
    """A valid DOI (metadata) must NOT make a claim fully supported without evidence."""
    claim = {"claim_id": "c1", "manuscript_claim": "X works", "section": "s", "related_source_ids": ["src1"], "evidence_excerpts": []}
    sources = {"src1": {"source_id": "src1", "doi": "10.1000/valid.1", "verification_status": "metadata-verified"}}
    mapping = evaluate_claim_to_evidence(claim, sources)
    assert mapping.metadata_verified is True
    assert mapping.evidence_verified is False
    assert mapping.status in (ClaimStatus.unverified, ClaimStatus.partially_supported)


def test_unsupported_claim_respect_conservative():
    claim = {"claim_id": "c2", "manuscript_claim": "50% improvement", "section": "s2", "related_source_ids": [], "evidence_excerpts": []}
    mapping = evaluate_claim_to_evidence(claim, {})
    assert mapping.status == ClaimStatus.unverified


def test_fully_supported_requires_evidence():
    claim = {"claim_id": "c3", "manuscript_claim": "Y reduces latency", "section": "s3", "related_source_ids": ["s2"], "evidence_excerpts": ["..."]}
    sources = {"s2": {"source_id": "s2", "doi": "10.1000/valid.2", "verification_status": "evidence-verified"}}
    mapping = evaluate_claim_to_evidence(claim, sources)
    assert mapping.status == ClaimStatus.supported


def test_invalid_doi_structural_fails():
    from harness.evidence import validate_doi_structural

    assert not validate_doi_structural("10.abc/invalid")
    assert not validate_doi_structural("")