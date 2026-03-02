"""Webhook sender for n8n integration."""

import logging
from datetime import datetime, timezone
from typing import Optional

import httpx

from src.api.schemas import EventType, WebhookButton, WebhookEvent, WebhookPayload

logger = logging.getLogger(__name__)


class WebhookSender:
    """Sends events to n8n webhook endpoint."""

    def __init__(
        self,
        webhook_url: str,
        webhook_secret: str,
        timeout: float = 10.0,
        max_retries: int = 3
    ):
        # F5: Validate webhook secret is not empty
        if not webhook_secret:
            raise ValueError("Webhook secret must not be empty")

        self.webhook_url = webhook_url
        self.webhook_secret = webhook_secret
        self.timeout = timeout
        self.max_retries = max_retries

    async def send_event(
        self,
        event_type: EventType,
        session_id: str,
        project_name: str,
        message: str,
        buttons: Optional[list[WebhookButton]] = None
    ) -> bool:
        """Send event to n8n webhook."""
        event = WebhookEvent(
            event_type=event_type,
            session_id=session_id,
            project_name=project_name,
            timestamp=datetime.now(timezone.utc),  # F20: timezone-aware
            payload=WebhookPayload(
                message=message,
                buttons=buttons
            )
        )

        # F4: Send secret in header, not body
        headers = {
            "Content-Type": "application/json",
            "X-Webhook-Secret": self.webhook_secret
        }

        for attempt in range(self.max_retries):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.post(
                        self.webhook_url,
                        json=event.model_dump(mode="json"),
                        headers=headers
                    )
                    response.raise_for_status()
                    logger.info(
                        f"Webhook sent successfully: {event_type.value} "
                        f"for session {session_id}"
                    )
                    return True

            except httpx.TimeoutException:
                logger.warning(
                    f"Webhook timeout (attempt {attempt + 1}/{self.max_retries})"
                )
            except httpx.HTTPStatusError as e:
                logger.error(
                    f"Webhook HTTP error {e.response.status_code}: {e.response.text}"
                )
                if e.response.status_code < 500:
                    # Client error, don't retry
                    return False
            except Exception as e:
                logger.error(f"Webhook error: {e}")

        logger.error(
            f"Webhook failed after {self.max_retries} attempts: "
            f"{event_type.value} for session {session_id}"
        )
        return False

    async def send_permission_request(
        self,
        session_id: str,
        project_name: str,
        message: str
    ) -> bool:
        """Send permission request with approve/deny buttons."""
        buttons = [
            WebhookButton(id="approve", label="Approve"),
            WebhookButton(id="deny", label="Deny")
        ]
        return await self.send_event(
            EventType.PERMISSION_REQUEST,
            session_id,
            project_name,
            message,
            buttons
        )

    async def send_notification(
        self,
        session_id: str,
        project_name: str,
        message: str
    ) -> bool:
        """Send notification message."""
        return await self.send_event(
            EventType.NOTIFICATION,
            session_id,
            project_name,
            message
        )

    async def send_stop(
        self,
        session_id: str,
        project_name: str,
        message: str
    ) -> bool:
        """Send agent stop event."""
        return await self.send_event(
            EventType.STOP,
            session_id,
            project_name,
            message
        )

    async def send_task_completed(
        self,
        session_id: str,
        project_name: str,
        message: str
    ) -> bool:
        """Send task completed event."""
        return await self.send_event(
            EventType.TASK_COMPLETED,
            session_id,
            project_name,
            message
        )
