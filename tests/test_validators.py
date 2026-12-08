"""Tests for Layer A deterministic validation (no AI)."""
import pytest

from harness.validators.citations import check_citations, validate_doi
from harness.validators.manuscript import ManuscriptValidator


def test_valid_doi():
    assert validate_doi("10.1038/s41586-020-2649-2")
    assert validate_doi("10.1002/0470841559.ch1")


@pytest.mark.parametrize("bad", ["10.abc/def", "", "10.123/with space", "nope"])
def test_invalid_doi(bad):
    assert not validate_doi(bad)


def test_fabricated_citation_detected(neg_cases):
    text = neg_cases["fabricated_citation"]
    # No real bib -> in-text citations are unmatched.
    report = check_citations(text, "")
    assert not report.ok
    assert any(f["category"] == "citation-reference-mismatch" for f in report.findings)


def test_unmatched_and_unused():
    text = "Recent work (Smith, 2019) shows value."
    refs = ["Doe, J. (2018). A different paper."]
    report = check_citations(text, refs)
    assert any(f["category"] == "citation-reference-mismatch" for f in report.findings)
    assert any(f["category"] == "unused-reference" for f in report.findings)


def test_duplicate_references():
    refs = ["Smith, A. (2019). One.", "Smith, A. (2019). One again."]
    report = check_citations("See (Smith, 2019).", refs)
    assert any(f["category"] == "duplicate-reference" for f in report.findings)


def test_placeholder_ms_validator():
    text = "## Introduction\nTODO: add gap here.\n"
    report = ManuscriptValidator().validate(text)
    assert any(f["category"] == "unresolved-placeholder" for f in report.findings)


def test_missing_mandatory_section():
    report = ManuscriptValidator().validate("## Only an intro\n")
    assert any(f["category"] == "missing-section" for f in report.findings)