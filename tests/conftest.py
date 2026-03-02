"""Pytest configuration and fixtures."""

import pytest
import pytest_asyncio
import fakeredis.aioredis

from src.services.session import SessionManager
from src.services.webhook import WebhookSender


@pytest_asyncio.fixture
async def redis_client():
    """Create a fake Redis client for testing."""
    client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    yield client
    await client.flushall()
    await client.aclose()


@pytest_asyncio.fixture
async def session_manager(redis_client):
    """Create a SessionManager with fake Redis."""
    return SessionManager(redis_client)


@pytest.fixture
def webhook_sender():
    """Create a WebhookSender for testing."""
    return WebhookSender(
        webhook_url="https://test.example.com/webhook",
        webhook_secret="test_secret"
    )
