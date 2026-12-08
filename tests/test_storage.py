"""SQLite storage: sources, claims, findings, decisions, usage."""
from harness.models import ClaimStatus
from harness.storage.db import ResearchDB


def test_upsert_and_read_source(tmp_db):
    tmp_db.upsert_source({"source_id": "src1", "title": "A", "authors": ["Jane Doe"], "doi": "10.1/x"})
    sources = tmp_db.list_sources()
    assert any(s["source_id"] == "src1" for s in sources)


def test_claim_roundtrip(tmp_db):
    tmp_db.upsert_claim({"claim_id": "c1", "manuscript_claim": "X", "section": "s", "status": ClaimStatus.unverified.value})
    assert len(tmp_db.list_claims()) == 1


def test_finding_status_filter(tmp_db):
    tmp_db.upsert_finding({"finding_id": "f1", "model": "m", "section": "intro", "passage": "p", "severity": "Critical", "category": "x", "explanation": "e", "confidence": 0.9})
    open_f = tmp_db.list_findings(status="open")
    assert any(x["finding_id"] == "f1" for x in open_f)


def test_decision_and_usage(tmp_db):
    tmp_db.add_decision({"decision_id": "d1", "title": "A", "body": "b", "status": "researcher-approved", "decided_by": "researcher"})
    assert len(tmp_db.list_decisions()) == 1
    tmp_db.add_usage({"timestamp": "2026-01-01T00:00:00Z", "task": "t", "model": "m", "input_tokens": 10, "output_tokens": 5, "est_cost_usd": 0.0, "cached": 0, "ok": 1})
    summary = tmp_db.usage_summary()
    assert summary["n"] == 1


def test_empty_db_start(tmp_path):
    db = ResearchDB(tmp_path / "new.db")
    assert db.list_sources() == []
    db.close()