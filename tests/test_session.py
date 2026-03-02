"""Tests for SessionManager."""

import pytest
from datetime import datetime

from src.api.schemas import SessionStatus
from src.services.session import SessionManager


@pytest.mark.asyncio
async def test_create_session(session_manager: SessionManager):
    """Test creating a new session."""
    session = await session_manager.create(
        project_name="TestProject",
        user_id="123456",
        prompt="Test prompt"
    )

    assert session.session_id is not None
    assert len(session.session_id) == 8
    assert session.project_name == "TestProject"
    assert session.user_id == "123456"
    assert session.status == SessionStatus.ACTIVE
    assert session.prompt == "Test prompt"
    assert isinstance(session.created_at, datetime)


@pytest.mark.asyncio
async def test_get_session(session_manager: SessionManager):
    """Test retrieving a session."""
    created = await session_manager.create(
        project_name="TestProject",
        user_id="123456",
        prompt="Test prompt"
    )

    session = await session_manager.get("TestProject", created.session_id)

    assert session is not None
    assert session.session_id == created.session_id
    assert session.project_name == "TestProject"


@pytest.mark.asyncio
async def test_get_session_not_found(session_manager: SessionManager):
    """Test retrieving a non-existent session."""
    session = await session_manager.get("TestProject", "nonexistent")
    assert session is None


@pytest.mark.asyncio
async def test_get_by_id(session_manager: SessionManager):
    """Test retrieving a session by ID only."""
    created = await session_manager.create(
        project_name="TestProject",
        user_id="123456",
        prompt="Test prompt"
    )

    session = await session_manager.get_by_id(created.session_id)

    assert session is not None
    assert session.session_id == created.session_id


@pytest.mark.asyncio
async def test_update_session(session_manager: SessionManager):
    """Test updating a session."""
    created = await session_manager.create(
        project_name="TestProject",
        user_id="123456",
        prompt="Test prompt"
    )

    updated = await session_manager.update(
        project_name="TestProject",
        session_id=created.session_id,
        status=SessionStatus.WAITING,
        last_message="Updated message",
        pending_action="permission_request"
    )

    assert updated is not None
    assert updated.status == SessionStatus.WAITING
    assert updated.last_message == "Updated message"
    assert updated.pending_action == "permission_request"
    assert updated.updated_at > created.updated_at


@pytest.mark.asyncio
async def test_delete_session(session_manager: SessionManager):
    """Test deleting a session."""
    created = await session_manager.create(
        project_name="TestProject",
        user_id="123456",
        prompt="Test prompt"
    )

    result = await session_manager.delete("TestProject", created.session_id)
    assert result is True

    session = await session_manager.get("TestProject", created.session_id)
    assert session is None


@pytest.mark.asyncio
async def test_delete_nonexistent_session(session_manager: SessionManager):
    """Test deleting a non-existent session."""
    result = await session_manager.delete("TestProject", "nonexistent")
    assert result is False


@pytest.mark.asyncio
async def test_list_by_user(session_manager: SessionManager):
    """Test listing sessions by user."""
    # Create sessions for different users
    await session_manager.create("Project1", "user1", "Prompt 1")
    await session_manager.create("Project2", "user1", "Prompt 2")
    await session_manager.create("Project3", "user2", "Prompt 3")

    sessions = await session_manager.list_by_user("user1")

    assert len(sessions) == 2
    assert all(s.user_id == "user1" for s in sessions)


@pytest.mark.asyncio
async def test_list_active(session_manager: SessionManager):
    """Test listing active sessions."""
    # Create sessions with different statuses
    s1 = await session_manager.create("Project1", "user1", "Prompt 1")
    s2 = await session_manager.create("Project2", "user1", "Prompt 2")
    await session_manager.update("Project2", s2.session_id, status=SessionStatus.COMPLETED)

    sessions = await session_manager.list_active()

    assert len(sessions) == 1
    assert sessions[0].session_id == s1.session_id
