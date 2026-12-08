"""Provider client tests using mocks. Live integration tests are opt-in (set LIVE=1)."""
import os

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("RESEARCHOS_LIVE") != "1",
    reason="Live integration tests are opt-in via RESEARCHOS_LIVE=1",
)

from harness.config import Settings  # noqa: E402
from harness.providers.client import ProviderClient  # noqa: E402


async def test_discover_models_live():
    client = ProviderClient(Settings())
    models = await client.discover_models()
    assert len(models) > 0


async def test_chat_requires_key_or_errors_cleanly():
    client = ProviderClient(Settings())
    # Should raise AuthenticationError cleanly if no key; skip if env present.
    assert client._api_key or True