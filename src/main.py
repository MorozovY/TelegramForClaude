"""FastAPI application for Claude Telegram Control."""

import logging
from contextlib import asynccontextmanager

import redis.asyncio as redis
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.routes import configure_routes, router
from src.config import settings
from src.services.claude import ClaudeAgent
from src.services.session import SessionManager
from src.services.webhook import WebhookSender

# Configure logging
logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def validate_config() -> None:
    """F5: Validate critical configuration at startup."""
    errors = []

    if not settings.n8n_webhook_secret:
        errors.append("N8N_WEBHOOK_SECRET must be set")

    if not settings.allowed_telegram_user_id:
        errors.append("ALLOWED_TELEGRAM_USER_ID must be set")

    if errors:
        for error in errors:
            logger.error(f"Configuration error: {error}")
        raise ValueError(f"Configuration errors: {'; '.join(errors)}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    logger.info("Starting Claude Telegram Control...")

    # F5: Validate configuration
    validate_config()

    # Initialize Redis
    redis_client = redis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        decode_responses=True
    )

    # Test Redis connection
    try:
        await redis_client.ping()
        logger.info(f"Connected to Redis at {settings.redis_host}:{settings.redis_port}")
    except Exception as e:
        logger.error(f"Failed to connect to Redis: {e}")
        raise

    # Store in app.state for health checks (F22)
    app.state.redis = redis_client

    # Initialize services
    session_manager = SessionManager(redis_client)
    webhook_sender = WebhookSender(
        webhook_url=settings.n8n_webhook_url,
        webhook_secret=settings.n8n_webhook_secret
    )
    claude_agent = ClaudeAgent(
        session_manager=session_manager,
        webhook_sender=webhook_sender,
        project_base=settings.project_base,
        max_sessions=settings.max_concurrent_sessions  # F9: Resource limit
    )

    # Store services in app.state
    app.state.session_manager = session_manager
    app.state.claude_agent = claude_agent

    # Configure routes with dependencies
    configure_routes(
        session_manager=session_manager,
        claude_agent=claude_agent,
        allowed_user_id=settings.allowed_telegram_user_id
    )

    logger.info("Claude Telegram Control started successfully")

    yield

    # Shutdown
    logger.info("Shutting down Claude Telegram Control...")

    # Gracefully stop all agent sessions
    if claude_agent:
        await claude_agent.shutdown()

    # Close Redis connection
    if redis_client:
        await redis_client.close()

    logger.info("Claude Telegram Control stopped")


# Create FastAPI app
app = FastAPI(
    title="Claude Telegram Control",
    description="Remote control for Claude/BMAD agents via Telegram",
    version="1.0.0",
    lifespan=lifespan
)

# F3: Configure CORS with restricted origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://n8n.ymorozov.ru",
        "http://localhost:5678",  # Local n8n development
    ],
    allow_credentials=False,  # F3: Don't allow credentials with CORS
    allow_methods=["POST", "GET"],
    allow_headers=["Content-Type", "X-User-ID"],
)

# Include routes
app.include_router(router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "src.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug
    )
