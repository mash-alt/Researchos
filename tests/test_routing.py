"""Router tests: free-first, paid-approval, fallback."""
from harness.routing.routing import Router


def test_free_model_first(settings):
    router = Router(settings)
    d = router.route("summarization")  # free task
    assert d.classification == "free"
    assert d.requires_approval is False


def test_paid_review_requires_approval(settings):
    router = Router(settings)
    d = router.route("defense-simulation")
    # Free-first policy forces approval for paid unless explicitly approved.
    assert d.requires_approval is True


def test_orchestration_uses_deepseek(settings):
    router = Router(settings)
    d = router.route("primary-orchestration")
    assert d.model == "deepseek/deepseek-v4.1-flash"


def test_no_silent_paid_upgrade(settings):
    # Routing must never silently pick a more expensive model than the pool head.
    router = Router(settings)
    d = router.route("academic-writing")
    assert d.model == "inclusionai/ling-3.1-flash"