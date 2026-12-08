"""Cross-chapter alignment tests including conflicting/misleading cases."""
from harness.pipelines.alignment import AlignmentEngine


def test_no_alignment_conflicts_ok():
    chapters = {"intro": "## Objectives\nThe goal is to evaluate X.\n## Methodology\nWe used a survey.",
                "results": "## Results\nWe found X supported by data."}
    report = AlignmentEngine().build_matrix(chapters)
    assert report.ok is True or all(f["severity"] in ("Suggestion", "Minor", "Moderate") for f in report.findings)


def test_misleading_conclusion_detected(neg_cases):
    chapters = {
        "methodology": "## Methodology\nWe evaluate the system with a study.\n",
        "conclusion": "## Conclusion\nWe conclude the algorithm is production-ready, "
                      "though results were never reported beyond a demo notebook.",
    }
    report = AlignmentEngine().build_matrix(chapters)
    # 'conclude' present but no results/evidence -> unsupported conclusion.
    assert any(f["category"] == "conclusion-unsupported" for f in report.findings)


def test_feature_outside_scope():
    chapters = {"architecture": "## System\nOur system adds a voice module, a chatbot, and a plugin marketplace."}
    report = AlignmentEngine(approved_scope=["voice module"]).build_matrix(chapters)
    assert any(f["category"] == "feature-outside-scope" for f in report.findings)