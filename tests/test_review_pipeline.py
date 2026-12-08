"""Review pipeline: structured validation, aggregation, independence, disagreements."""
import asyncio

from harness.config import Settings
from harness.models import Finding, Severity
from harness.pipelines.review import ReviewPipeline, extract_reviewer_output
from harness.providers.client import ProviderClient


def test_extract_reviewer_output_invalid_entries_skipped():
    out = extract_reviewer_output({"section": "s", "findings": [{"bad": True}], "summary": ""})
    assert out.findings == []


def test_extract_reviewer_output_valid():
    out = extract_reviewer_output(
        {
            "section": "s",
            "findings": [
                {"finding_id": "1", "model": "m", "section": "s", "passage": "p", "severity": "Major", "category": "c", "explanation": "e"}
            ],
            "summary": "sum",
        }
    )
    assert len(out.findings) == 1


def test_aggregation_does_not_double_count(settings):
    pipeline = ReviewPipeline(settings, ProviderClient(settings, mock=True))
    a = Finding(finding_id="f1", model="m1", section="s", passage="same text here", severity=Severity.major, category="x", explanation="e1")
    b = Finding(finding_id="f2", model="m2", section="s", passage="same text here", severity=Severity.minor, category="x", explanation="e2")
    aggr = ReviewPipeline._aggregate(
        [__import__("harness.pipelines.review", fromlist=["ReviewerOutput"]).ReviewerOutput(section="s", findings=[a, b])],
        "s",
    )
    # same (category, passage[:80], severity) -> distinct here due to severity
    assert len(aggr.findings) == 2


def test_disagreements_detected(settings):
    pipeline = ReviewPipeline(settings, ProviderClient(settings, mock=True))
    a = Finding(finding_id="f1", model="m1", section="s", passage="The system is secure because it uses HTTPS.", severity=Severity.major, category="security", explanation="e")
    b = Finding(finding_id="f2", model="m2", section="s", passage="The system is secure because it uses HTTPS.", severity=Severity.minor, category="security", explanation="e")
    out1 = __import__("harness.pipelines.review", fromlist=["ReviewerOutput"]).ReviewerOutput(section="s", findings=[a])
    out2 = __import__("harness.pipelines.review", fromlist=["ReviewerOutput"]).ReviewerOutput(section="s", findings=[b])
    dis = ReviewPipeline._disagreements([out1, out2])
    assert len(dis) >= 1


def test_full_review_run_mocked():
    settings = Settings()
    pipeline = ReviewPipeline(settings, ProviderClient(settings, mock=True))
    run = asyncio.run(pipeline.run(section="chapter1", mode="standard", content="## Introduction\nThe proposed system intervenes.", approve_paid=True))
    assert run.mode == "standard"