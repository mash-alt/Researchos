"""Quality gate tests — PASS vs FAIL vs NOT_EVALUATED, and integrity blockades."""
from harness.evaluators.gates import evaluate_gate
from harness.models import GateStatus


def test_gate_fails_on_critical():
    findings = [{"severity": "Critical", "status": "open"}]
    g = evaluate_gate("literature_evidence", findings=findings)
    assert g.status == GateStatus.fail


def test_gate_warns_on_major():
    findings = [{"severity": "Major", "status": "open"}]
    g = evaluate_gate("methodology", findings=findings)
    assert g.status == GateStatus.warning


def test_gate_not_evaluated_without_findings():
    g = evaluate_gate("methodology", findings=[])
    assert g.status == GateStatus.not_evaluated


def test_gate_passes_with_only_minor():
    findings = [{"severity": "Minor", "status": "open"}]
    g = evaluate_gate("scope_limitations", findings=findings)
    assert g.status == GateStatus.pass_


def test_override():
    g = evaluate_gate("defense_readiness", status_override=GateStatus.warning)
    assert g.status == GateStatus.warning