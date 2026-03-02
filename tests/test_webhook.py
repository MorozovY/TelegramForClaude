"""Tests for WebhookSender."""

import pytest
from unittest.mock import AsyncMock, patch

import httpx

from src.api.schemas import EventType, WebhookButton
from src.services.webhook import WebhookSender


@pytest.fixture
def webhook_sender():
    """Create a WebhookSender for testing."""
    return WebhookSender(
        webhook_url="https://test.example.com/webhook",
        webhook_secret="test_secret",
        max_retries=2
    )


@pytest.mark.asyncio
async def test_send_event_success(webhook_sender: WebhookSender):
    """Test successful event sending."""
    with patch("httpx.AsyncClient.post") as mock_post:
        mock_response = AsyncMock()
        mock_response.raise_for_status = AsyncMock()
        mock_post.return_value = mock_response

        result = await webhook_sender.send_event(
            event_type=EventType.NOTIFICATION,
            session_id="abc12345",
            project_name="TestProject",
            message="Test message"
        )

        assert result is True
        mock_post.assert_called_once()


@pytest.mark.asyncio
async def test_send_event_with_buttons(webhook_sender: WebhookSender):
    """Test sending event with buttons."""
    with patch("httpx.AsyncClient.post") as mock_post:
        mock_response = AsyncMock()
        mock_response.raise_for_status = AsyncMock()
        mock_post.return_value = mock_response

        buttons = [
            WebhookButton(id="approve", label="Approve"),
            WebhookButton(id="deny", label="Deny")
        ]

        result = await webhook_sender.send_event(
            event_type=EventType.PERMISSION_REQUEST,
            session_id="abc12345",
            project_name="TestProject",
            message="Approve this?",
            buttons=buttons
        )

        assert result is True
        call_args = mock_post.call_args
        json_data = call_args.kwargs.get("json") or call_args.args[1]
        assert json_data["payload"]["buttons"] is not None
        assert len(json_data["payload"]["buttons"]) == 2


@pytest.mark.asyncio
async def test_send_event_timeout_retry(webhook_sender: WebhookSender):
    """Test retry on timeout."""
    call_count = 0

    async def mock_post(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count < 2:
            raise httpx.TimeoutException("Timeout")
        mock_response = AsyncMock()
        mock_response.raise_for_status = AsyncMock()
        return mock_response

    with patch("httpx.AsyncClient.post", side_effect=mock_post):
        result = await webhook_sender.send_event(
            event_type=EventType.NOTIFICATION,
            session_id="abc12345",
            project_name="TestProject",
            message="Test"
        )

        assert result is True
        assert call_count == 2


@pytest.mark.asyncio
async def test_send_event_client_error_no_retry(webhook_sender: WebhookSender):
    """Test no retry on client error (4xx)."""
    call_count = 0

    async def mock_post(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        response = AsyncMock()
        response.status_code = 400
        response.text = "Bad Request"
        raise httpx.HTTPStatusError("Error", request=None, response=response)

    with patch("httpx.AsyncClient.post", side_effect=mock_post):
        result = await webhook_sender.send_event(
            event_type=EventType.NOTIFICATION,
            session_id="abc12345",
            project_name="TestProject",
            message="Test"
        )

        assert result is False
        assert call_count == 1  # No retry on 4xx


@pytest.mark.asyncio
async def test_send_permission_request(webhook_sender: WebhookSender):
    """Test send_permission_request helper."""
    with patch.object(webhook_sender, "send_event", return_value=True) as mock:
        result = await webhook_sender.send_permission_request(
            session_id="abc12345",
            project_name="TestProject",
            message="Allow this?"
        )

        assert result is True
        mock.assert_called_once()
        call_args = mock.call_args
        assert call_args.kwargs["event_type"] == EventType.PERMISSION_REQUEST
        assert len(call_args.kwargs["buttons"]) == 2


@pytest.mark.asyncio
async def test_send_notification(webhook_sender: WebhookSender):
    """Test send_notification helper."""
    with patch.object(webhook_sender, "send_event", return_value=True) as mock:
        result = await webhook_sender.send_notification(
            session_id="abc12345",
            project_name="TestProject",
            message="Info message"
        )

        assert result is True
        mock.assert_called_once()
        assert mock.call_args.kwargs["event_type"] == EventType.NOTIFICATION


@pytest.mark.asyncio
async def test_send_stop(webhook_sender: WebhookSender):
    """Test send_stop helper."""
    with patch.object(webhook_sender, "send_event", return_value=True) as mock:
        result = await webhook_sender.send_stop(
            session_id="abc12345",
            project_name="TestProject",
            message="Agent stopped"
        )

        assert result is True
        mock.assert_called_once()
        assert mock.call_args.kwargs["event_type"] == EventType.STOP


@pytest.mark.asyncio
async def test_send_task_completed(webhook_sender: WebhookSender):
    """Test send_task_completed helper."""
    with patch.object(webhook_sender, "send_event", return_value=True) as mock:
        result = await webhook_sender.send_task_completed(
            session_id="abc12345",
            project_name="TestProject",
            message="Task done"
        )

        assert result is True
        mock.assert_called_once()
        assert mock.call_args.kwargs["event_type"] == EventType.TASK_COMPLETED
