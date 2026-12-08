"""Provider/usage tests using mocked HTTP, enabled by default."""
import asyncio

from harness.config import Settings
from harness.providers.client import (
    AuthenticationError,
    BudgetExceededError,
    ChatRequest,
    ProviderClient,
    RateLimitError,
)


def _client(settings, mock=False):
    return ProviderClient(settings, mock=mock)


def test_discovery_mocked_uses_registry(settings):
    client = _client(settings, mock=True)
    models = asyncio.run(client.discover_models())
    assert any("deepseek" in m["id"] for m in models)


def test_mock_chat_returns_text(settings):
    client = _client(settings, mock=True)
    res = asyncio.run(client.chat(ChatRequest(model="deepseek/deepseek-v4.1-flash", messages=[{"role": "user", "content": "hi"}])))
    assert res.content.startswith("mock:")


def test_estimate_cost_free_is_zero(settings):
    client = _client(settings)
    assert client.estimate_cost("recursive/flint-v1.1:free", 100, 100) == 0.0


def test_duplicate_request_dedup(settings):
    client = _client(settings, mock=True)
    req = ChatRequest(model="z-ai/glm-5.3-flash", messages=[{"role": "user", "content": "q"}])
    a = asyncio.run(client.chat(req))
    b = asyncio.run(client.chat(req))  # same content/dedup
    assert a.content == b.content
    assert a.cached or b.cached  # second likely cache hit


def test_budget_exceeded_exception_importable():
    # A sentinel error type for budget enforcement; ensure it exists.
    assert issubclass(BudgetExceededError, Exception)


def test_rate_limit_type():
    e = RateLimitError()
    assert e.code == "rate_limit"
    assert isinstance(e, Exception)


def test_auth_error_repr():
    e = AuthenticationError()
    assert e.code == "auth_error"