"""Redis session manager for Claude agent sessions."""

import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import redis.asyncio as redis

from src.api.schemas import SessionState, SessionStatus


class SessionManager:
    """Manages Claude agent sessions in Redis."""

    SESSION_TTL = timedelta(hours=24)
    KEY_PREFIX = "claude_ctrl:session"  # F18: Unique prefix to avoid collision
    PROJECT_NAME_PATTERN = re.compile(r'^[a-zA-Z0-9_-]+$')  # F17: Safe chars only

    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client

    def _session_key(self, project_name: str, session_id: str) -> str:
        """Generate Redis key for session."""
        return f"{self.KEY_PREFIX}:{project_name}:{session_id}"

    def _generate_session_id(self) -> str:
        """Generate unique session ID (16 chars for better collision resistance)."""
        return uuid.uuid4().hex[:16]  # F1: 64 bits entropy instead of 32

    def validate_project_name(self, project_name: str) -> bool:
        """Validate project name contains only safe characters (F2, F17)."""
        if not project_name:
            return False
        if '..' in project_name or '/' in project_name or '\\' in project_name:
            return False
        return bool(self.PROJECT_NAME_PATTERN.match(project_name))

    async def create(
        self,
        project_name: str,
        user_id: str,
        prompt: str
    ) -> SessionState:
        """Create a new session."""
        session_id = self._generate_session_id()
        now = datetime.now(timezone.utc)

        session = SessionState(
            session_id=session_id,
            project_name=project_name,
            user_id=user_id,
            status=SessionStatus.ACTIVE,
            prompt=prompt,
            created_at=now,
            updated_at=now
        )

        key = self._session_key(project_name, session_id)
        await self.redis.setex(
            key,
            int(self.SESSION_TTL.total_seconds()),
            session.model_dump_json()
        )

        return session

    async def get(self, project_name: str, session_id: str) -> Optional[SessionState]:
        """Get session by project and ID."""
        key = self._session_key(project_name, session_id)
        data = await self.redis.get(key)

        if data is None:
            return None

        return SessionState.model_validate_json(data)

    async def get_by_id(self, session_id: str) -> Optional[SessionState]:
        """Get session by ID only (scans all projects)."""
        pattern = f"{self.KEY_PREFIX}:*:{session_id}"
        async for key in self.redis.scan_iter(match=pattern):
            data = await self.redis.get(key)
            if data:
                return SessionState.model_validate_json(data)
        return None

    async def update(
        self,
        project_name: str,
        session_id: str,
        status: Optional[SessionStatus] = None,
        last_message: Optional[str] = None,
        pending_action: Optional[str] = None
    ) -> Optional[SessionState]:
        """Update session state."""
        session = await self.get(project_name, session_id)
        if session is None:
            return None

        if status is not None:
            session.status = status
        if last_message is not None:
            session.last_message = last_message
        if pending_action is not None:
            session.pending_action = pending_action

        session.updated_at = datetime.now(timezone.utc)

        key = self._session_key(project_name, session_id)
        ttl = await self.redis.ttl(key)
        if ttl > 0:
            await self.redis.setex(key, ttl, session.model_dump_json())
        else:
            await self.redis.setex(
                key,
                int(self.SESSION_TTL.total_seconds()),
                session.model_dump_json()
            )

        return session

    async def delete(self, project_name: str, session_id: str) -> bool:
        """Delete a session."""
        key = self._session_key(project_name, session_id)
        result = await self.redis.delete(key)
        return result > 0

    async def list_by_user(self, user_id: str) -> list[SessionState]:
        """List all sessions for a user."""
        sessions = []
        pattern = f"{self.KEY_PREFIX}:*:*"

        async for key in self.redis.scan_iter(match=pattern):
            data = await self.redis.get(key)
            if data:
                session = SessionState.model_validate_json(data)
                if session.user_id == user_id:
                    sessions.append(session)

        return sessions

    async def list_active(self) -> list[SessionState]:
        """List all active sessions."""
        sessions = []
        pattern = f"{self.KEY_PREFIX}:*:*"

        async for key in self.redis.scan_iter(match=pattern):
            data = await self.redis.get(key)
            if data:
                session = SessionState.model_validate_json(data)
                if session.status in (SessionStatus.ACTIVE, SessionStatus.WAITING):
                    sessions.append(session)

        return sessions
