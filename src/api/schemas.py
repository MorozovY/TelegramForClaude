"""Pydantic models for API requests and responses."""

import re
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class EventType(str, Enum):
    """Types of events sent to n8n webhook."""
    PERMISSION_REQUEST = "permission_request"
    NOTIFICATION = "notification"
    STOP = "stop"
    TASK_COMPLETED = "task_completed"


class SessionStatus(str, Enum):
    """Session lifecycle states."""
    ACTIVE = "active"
    WAITING = "waiting"  # Waiting for user response
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    ERROR = "error"


# --- Request Models ---

class SessionStartRequest(BaseModel):
    """Request to start a new Claude agent session."""
    project_name: str = Field(..., min_length=1, max_length=100)
    prompt: str = Field(..., min_length=1)
    user_id: str = Field(..., description="Telegram user ID")

    @field_validator('project_name')
    @classmethod
    def validate_project_name(cls, v: str) -> str:
        """F2, F17: Validate project name to prevent path traversal."""
        if '..' in v or '/' in v or '\\' in v:
            raise ValueError('Invalid characters in project name')
        if not re.match(r'^[a-zA-Z0-9_-]+$', v):
            raise ValueError('Project name must contain only alphanumeric, underscore, or hyphen')
        return v


class SessionMessageRequest(BaseModel):
    """Request to send a message to an active session."""
    session_id: str = Field(..., min_length=1)
    content: str = Field(..., min_length=1)
    user_id: str = Field(..., description="Telegram user ID")


class SessionActionRequest(BaseModel):
    """Request to perform an action (approve/deny) on a session."""
    session_id: str = Field(..., min_length=1)
    action: str = Field(..., pattern="^(approve|deny)$")
    user_id: str = Field(..., description="Telegram user ID")


class SessionCancelRequest(BaseModel):
    """Request to cancel an active session."""
    session_id: str = Field(..., min_length=1)
    user_id: str = Field(..., description="Telegram user ID")


# --- Response Models ---

class SessionResponse(BaseModel):
    """Response with session details."""
    session_id: str
    project_name: str
    status: SessionStatus
    created_at: datetime
    updated_at: datetime


class SessionStartResponse(BaseModel):
    """Response after starting a new session."""
    session_id: str
    project_name: str
    status: SessionStatus
    message: str = "Session started successfully"


class SessionListResponse(BaseModel):
    """Response with list of active sessions."""
    sessions: list[SessionResponse]
    total: int


class MessageResponse(BaseModel):
    """Generic message response."""
    success: bool
    message: str


class ErrorResponse(BaseModel):
    """Error response model."""
    error: str
    detail: Optional[str] = None


# --- Webhook Event Models ---

class WebhookButton(BaseModel):
    """Button for inline keyboard in Telegram."""
    id: str
    label: str


class WebhookPayload(BaseModel):
    """Payload sent to n8n webhook."""
    message: str
    buttons: Optional[list[WebhookButton]] = None


def _utc_now() -> datetime:
    """Get current UTC time (timezone-aware)."""
    return datetime.now(timezone.utc)


class WebhookEvent(BaseModel):
    """Event sent from FastAPI to n8n."""
    event_type: EventType
    session_id: str
    project_name: str
    timestamp: datetime = Field(default_factory=_utc_now)
    payload: WebhookPayload
    # Note: F4 - secret moved to HTTP header in WebhookSender


# --- Session State Model (stored in Redis) ---

class SessionState(BaseModel):
    """Session state stored in Redis."""
    session_id: str
    project_name: str
    user_id: str
    status: SessionStatus
    prompt: str
    created_at: datetime
    updated_at: datetime
    last_message: Optional[str] = None
    pending_action: Optional[str] = None  # e.g., "permission_request"
