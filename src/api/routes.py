"""FastAPI routes for Claude Telegram Control."""

import logging

from fastapi import APIRouter, Depends, HTTPException, Header, Request, status

from src.api.schemas import (
    ErrorResponse,
    MessageResponse,
    SessionActionRequest,
    SessionCancelRequest,
    SessionListResponse,
    SessionMessageRequest,
    SessionResponse,
    SessionStartRequest,
    SessionStartResponse,
    SessionStatus,
)
from src.services.claude import ClaudeAgent
from src.services.session import SessionManager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["sessions"])


# Dependency injection placeholders (set in main.py)
_session_manager: SessionManager = None
_claude_agent: ClaudeAgent = None
_allowed_user_id: str = None


def configure_routes(
    session_manager: SessionManager,
    claude_agent: ClaudeAgent,
    allowed_user_id: str
) -> None:
    """Configure routes with dependencies."""
    global _session_manager, _claude_agent, _allowed_user_id
    _session_manager = session_manager
    _claude_agent = claude_agent
    _allowed_user_id = allowed_user_id


def get_session_manager() -> SessionManager:
    """Get session manager dependency."""
    if _session_manager is None:
        raise RuntimeError("Session manager not configured")
    return _session_manager


def get_claude_agent() -> ClaudeAgent:
    """Get Claude agent dependency."""
    if _claude_agent is None:
        raise RuntimeError("Claude agent not configured")
    return _claude_agent


async def verify_user(x_user_id: str = Header(..., alias="X-User-ID")) -> str:
    """Verify Telegram user ID authorization."""
    if _allowed_user_id is None:
        raise RuntimeError("Allowed user ID not configured")

    if x_user_id != _allowed_user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Unauthorized user"
        )
    return x_user_id


@router.post(
    "/session/start",
    response_model=SessionStartResponse,
    responses={403: {"model": ErrorResponse}, 503: {"model": ErrorResponse}}
)
async def start_session(
    request: SessionStartRequest,
    user_id: str = Depends(verify_user),
    session_mgr: SessionManager = Depends(get_session_manager),
    agent: ClaudeAgent = Depends(get_claude_agent)
) -> SessionStartResponse:
    """Start a new Claude agent session."""
    try:
        # Create session in Redis
        session = await session_mgr.create(
            project_name=request.project_name,
            user_id=user_id,
            prompt=request.prompt
        )

        # Start agent
        success = await agent.start_session(
            session_id=session.session_id,
            project_name=request.project_name,
            prompt=request.prompt
        )

        if not success:
            await session_mgr.delete(request.project_name, session.session_id)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to start agent"
            )

        return SessionStartResponse(
            session_id=session.session_id,
            project_name=session.project_name,
            status=session.status
        )

    except HTTPException:
        raise
    except Exception as e:
        # F15: Log full error server-side, return generic message to client
        logger.exception(f"Error starting session: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service temporarily unavailable"
        )


@router.post(
    "/session/message",
    response_model=MessageResponse,
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}}
)
async def send_message(
    request: SessionMessageRequest,
    user_id: str = Depends(verify_user),
    session_mgr: SessionManager = Depends(get_session_manager),
    agent: ClaudeAgent = Depends(get_claude_agent)
) -> MessageResponse:
    """Send a message to an active session."""
    # Find session
    session = await session_mgr.get_by_id(request.session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found"
        )

    # Verify ownership
    if session.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not your session"
        )

    # Send message to agent
    success = await agent.send_message(request.session_id, request.content)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Session not accepting messages"
        )

    # Update session state
    await session_mgr.update(
        session.project_name,
        request.session_id,
        status=SessionStatus.ACTIVE,
        last_message=request.content
    )

    return MessageResponse(success=True, message="Message sent")


@router.post(
    "/session/action",
    response_model=MessageResponse,
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}}
)
async def send_action(
    request: SessionActionRequest,
    user_id: str = Depends(verify_user),
    session_mgr: SessionManager = Depends(get_session_manager),
    agent: ClaudeAgent = Depends(get_claude_agent)
) -> MessageResponse:
    """Send an action (approve/deny) to an active session."""
    # Find session
    session = await session_mgr.get_by_id(request.session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found"
        )

    # Verify ownership
    if session.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not your session"
        )

    # Send action to agent
    success = await agent.send_action(request.session_id, request.action)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Session not waiting for action"
        )

    # Update session state
    await session_mgr.update(
        session.project_name,
        request.session_id,
        status=SessionStatus.ACTIVE,
        pending_action=None
    )

    return MessageResponse(
        success=True,
        message=f"Action '{request.action}' sent"
    )


@router.post(
    "/session/cancel",
    response_model=MessageResponse,
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}}
)
async def cancel_session(
    request: SessionCancelRequest,
    user_id: str = Depends(verify_user),
    session_mgr: SessionManager = Depends(get_session_manager),
    agent: ClaudeAgent = Depends(get_claude_agent)
) -> MessageResponse:
    """Cancel an active session."""
    # Find session
    session = await session_mgr.get_by_id(request.session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found"
        )

    # Verify ownership
    if session.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not your session"
        )

    # Cancel agent
    success = await agent.cancel_session(request.session_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Session already completed"
        )

    return MessageResponse(success=True, message="Session cancelled")


@router.get(
    "/sessions",
    response_model=SessionListResponse,
    responses={403: {"model": ErrorResponse}}
)
async def list_sessions(
    user_id: str = Depends(verify_user),
    session_mgr: SessionManager = Depends(get_session_manager)
) -> SessionListResponse:
    """List all sessions for the authenticated user."""
    sessions = await session_mgr.list_by_user(user_id)

    return SessionListResponse(
        sessions=[
            SessionResponse(
                session_id=s.session_id,
                project_name=s.project_name,
                status=s.status,
                created_at=s.created_at,
                updated_at=s.updated_at
            )
            for s in sessions
        ],
        total=len(sessions)
    )


@router.get("/health")
async def health_check(request: Request) -> dict:
    """F22: Health check endpoint with dependency verification."""
    health = {"status": "healthy", "checks": {}}

    # Check Redis connectivity
    try:
        redis = request.app.state.redis
        await redis.ping()
        health["checks"]["redis"] = "ok"
    except Exception as e:
        logger.error(f"Health check failed - Redis: {e}")
        health["status"] = "unhealthy"
        health["checks"]["redis"] = "error"

    # Return appropriate status code
    if health["status"] == "unhealthy":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=health
        )

    return health
