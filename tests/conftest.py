"""Shared fixtures for ResearchOS tests."""
import pathlib
import sys

import pytest

# Make the repo root importable so `import harness...` resolves in tests.
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from harness.config import Settings  # noqa: E402


@pytest.fixture()
def settings():
    return Settings(ROOT)


@pytest.fixture()
def tmp_db(tmp_path):
    from harness.storage.db import ResearchDB

    db = ResearchDB(tmp_path / "test.db")
    yield db
    db.close()


@pytest.fixture()
def neg_cases():
    """Deliberately deceptive manuscript surfaces: fabricated citations, unsupported
    claims, conflicting objectives, misleading conclusions."""
    return {
        "fabricated_citation": (
            "BERT outperformed all baselines (FakeAuthor et al., 2099), improving F1 "
            "by 100% with no baseline reported."
        ),
        "unsupported_claim": (
            "Our app increases student grades by 50% because we built it with React. "
            "It will work for every academic discipline."
        ),
        "conflicting_objectives": (
            "Objective 1: reduce costs. Objective 2: triple the feature set while "
            "cutting staff. Both are mandatory this semester."
        ),
        "misleading_conclusion": (
            "Conclusion: the algorithm is production-ready, though we never shipped a "
            "prediction outside the demo notebook."
        ),
        "invalid_doi": "See https://doi.org/10.123/x y z for details on the method.",
    }