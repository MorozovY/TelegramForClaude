"""Tests for API routes."""

import pytest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from src.api.schemas import SessionStatus


@pytest.fixture
def mock_services():
    """Mock all services for API testing."""
    with patch("src.api.routes._session_manager") as mock_session, \
         patch("src.api.routes._claude_agent") as mock_agent, \
         patch("src.api.routes._allowed_user_id", "123456"):

        # Configure session manager mock
        mock_session.create = AsyncMock()
        mock_session.get = AsyncMock()
        mock_session.get_by_id = AsyncMock()
        mock_session.update = AsyncMock()
        mock_session.delete = AsyncMock()
        mock_session.list_by_user = AsyncMock(return_value=[])

        # Configure agent mock
        mock_agent.start_session = AsyncMock(return_value=True)
        mock_agent.send_message = AsyncMock(return_value=True)
        mock_agent.send_action = AsyncMock(return_value=True)
        mock_agent.cancel_session = AsyncMock(return_value=True)

        yield {
            "session_manager": mock_session,
            "claude_agent": mock_agent
        }


@pytest.fixture
def client(mock_services):
    """Create test client with mocked services."""
    from src.main import app
    return TestClient(app, raise_server_exceptions=False)


class TestHealthEndpoint:
    """Tests for health check endpoint."""

    def test_health_check(self, client):
        """Health endpoint should return healthy status."""
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"


class TestAuthorization:
    """Tests for authorization."""

    def test_missing_user_id_header(self, client):
        """Request without X-User-ID should fail."""
        response = client.post(
            "/api/session/start",
            json={
                "project_name": "Test",
                "prompt": "Test prompt",
                "user_id": "123456"
            }
        )
        assert response.status_code == 422  # Missing header

    def test_unauthorized_user(self, client):
        """Request with wrong user ID should fail with 403."""
        response = client.post(
            "/api/session/start",
            json={
                "project_name": "Test",
                "prompt": "Test prompt",
                "user_id": "wrong_user"
            },
            headers={"X-User-ID": "wrong_user"}
        )
        assert response.status_code == 403


class TestSessionEndpoints:
    """Tests for session endpoints."""

    def test_start_session_success(self, client, mock_services):
        """Starting a session should work with valid request."""
        from datetime import datetime
        from src.api.schemas import SessionState

        mock_session = SessionState(
            session_id="abc12345",
            project_name="TestProject",
            user_id="123456",
            status=SessionStatus.ACTIVE,
            prompt="Test prompt",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        mock_services["session_manager"].create.return_value = mock_session

        response = client.post(
            "/api/session/start",
            json={
                "project_name": "TestProject",
                "prompt": "Test prompt",
                "user_id": "123456"
            },
            headers={"X-User-ID": "123456"}
        )

        assert response.status_code == 200
        data = response.json()
        assert data["session_id"] == "abc12345"
        assert data["project_name"] == "TestProject"
        assert data["status"] == "active"

    def test_list_sessions(self, client, mock_services):
        """Listing sessions should return user's sessions."""
        response = client.get(
            "/api/sessions",
            headers={"X-User-ID": "123456"}
        )

        assert response.status_code == 200
        data = response.json()
        assert "sessions" in data
        assert "total" in data

    def test_send_message_session_not_found(self, client, mock_services):
        """Sending message to non-existent session should fail."""
        mock_services["session_manager"].get_by_id.return_value = None

        response = client.post(
            "/api/session/message",
            json={
                "session_id": "nonexistent",
                "content": "Test message",
                "user_id": "123456"
            },
            headers={"X-User-ID": "123456"}
        )

        assert response.status_code == 404

    def test_cancel_session_success(self, client, mock_services):
        """Cancelling a session should work."""
        from datetime import datetime
        from src.api.schemas import SessionState

        mock_session = SessionState(
            session_id="abc12345",
            project_name="TestProject",
            user_id="123456",
            status=SessionStatus.ACTIVE,
            prompt="Test",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        mock_services["session_manager"].get_by_id.return_value = mock_session

        response = client.post(
            "/api/session/cancel",
            json={
                "session_id": "abc12345",
                "user_id": "123456"
            },
            headers={"X-User-ID": "123456"}
        )

        assert response.status_code == 200
        assert response.json()["success"] is True
