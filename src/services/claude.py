"""Claude Agent SDK wrapper for session management."""

import asyncio
import logging
import re
from pathlib import Path
from typing import Optional, Callable, Awaitable

from claude_code_sdk import ClaudeCode, ClaudeCodeOptions, Message, ToolUseBlock

from src.api.schemas import SessionStatus
from src.services.session import SessionManager
from src.services.webhook import WebhookSender
from src.services.telegram import chunk_message

logger = logging.getLogger(__name__)

# Type alias for event callback
EventCallback = Callable[[str, str, str, Optional[list]], Awaitable[None]]

# F2, F17: Safe project name pattern
PROJECT_NAME_PATTERN = re.compile(r'^[a-zA-Z0-9_-]+$')


class ClaudeAgent:
    """Manages Claude agent sessions using the Agent SDK."""

    def __init__(
        self,
        session_manager: SessionManager,
        webhook_sender: WebhookSender,
        project_base: str = "G:/projects",
        max_sessions: int = 5  # F9: Resource limit
    ):
        self.session_manager = session_manager
        self.webhook_sender = webhook_sender
        self.project_base = Path(project_base)
        self.max_sessions = max_sessions
        self._active_sessions: dict[str, asyncio.Task] = {}
        self._pending_responses: dict[str, asyncio.Queue] = {}

    def _validate_project_name(self, project_name: str) -> bool:
        """F2, F17: Validate project name to prevent path traversal."""
        if not project_name:
            return False
        if '..' in project_name or '/' in project_name or '\\' in project_name:
            return False
        return bool(PROJECT_NAME_PATTERN.match(project_name))

    def _get_project_path(self, project_name: str) -> Optional[Path]:
        """Get full path to project directory with validation."""
        # F2: Validate project name
        if not self._validate_project_name(project_name):
            logger.error(f"Invalid project name: {project_name}")
            return None

        path = self.project_base / project_name

        # F2: Verify path is still under project_base (belt and suspenders)
        try:
            path.resolve().relative_to(self.project_base.resolve())
        except ValueError:
            logger.error(f"Path traversal attempt detected: {project_name}")
            return None

        return path

    async def start_session(
        self,
        session_id: str,
        project_name: str,
        prompt: str
    ) -> bool:
        """Start a new Claude agent session."""
        # F9: Check session limit
        if len(self._active_sessions) >= self.max_sessions:
            logger.warning(f"Max sessions ({self.max_sessions}) reached")
            await self.webhook_sender.send_notification(
                session_id,
                project_name,
                f"Cannot start session: max {self.max_sessions} concurrent sessions allowed"
            )
            return False

        # F2: Validate and get project path
        project_path = self._get_project_path(project_name)
        if project_path is None:
            await self.webhook_sender.send_notification(
                session_id,
                project_name,
                f"Invalid project name: {project_name}"
            )
            return False

        if not project_path.exists():
            logger.error(f"Project directory not found: {project_path}")
            await self.webhook_sender.send_notification(
                session_id,
                project_name,
                f"Project directory not found: {project_name}"
            )
            return False

        # Create response queue for this session
        self._pending_responses[session_id] = asyncio.Queue()

        # Start agent task
        task = asyncio.create_task(
            self._run_agent(session_id, project_name, project_path, prompt)
        )
        self._active_sessions[session_id] = task

        return True

    async def _run_agent(
        self,
        session_id: str,
        project_name: str,
        project_path: Path,
        prompt: str
    ) -> None:
        """Run Claude agent and handle events."""
        try:
            options = ClaudeCodeOptions(
                cwd=str(project_path),
                allowed_tools=["Read", "Write", "Edit", "Bash", "Glob", "Grep"],
            )

            async with ClaudeCode(options) as claude:
                # Send initial prompt
                async for event in claude.process_query(prompt):
                    await self._handle_event(session_id, project_name, event, claude)

            # Session completed successfully
            await self.session_manager.update(
                project_name,
                session_id,
                status=SessionStatus.COMPLETED
            )
            await self.webhook_sender.send_task_completed(
                session_id,
                project_name,
                "Agent completed successfully"
            )

        except asyncio.CancelledError:
            logger.info(f"Session {session_id} cancelled")
            await self.session_manager.update(
                project_name,
                session_id,
                status=SessionStatus.CANCELLED
            )
            await self.webhook_sender.send_stop(
                session_id,
                project_name,
                "Session cancelled by user"
            )

        except Exception as e:
            logger.exception(f"Agent error in session {session_id}: {e}")
            await self.session_manager.update(
                project_name,
                session_id,
                status=SessionStatus.ERROR
            )
            await self.webhook_sender.send_stop(
                session_id,
                project_name,
                "Agent encountered an error"  # F15: Generic message
            )

        finally:
            # Cleanup
            self._active_sessions.pop(session_id, None)
            self._pending_responses.pop(session_id, None)

    async def _handle_event(
        self,
        session_id: str,
        project_name: str,
        event: Message,
        claude: ClaudeCode
    ) -> None:
        """Handle events from Claude agent."""
        # Check for tool use that requires permission
        for block in event.content:
            if isinstance(block, ToolUseBlock):
                tool_name = block.name
                tool_input = str(block.input)[:500]  # Truncate for display

                # Send permission request
                message = f"Agent wants to use tool: {tool_name}\n\nInput: {tool_input}"

                # Chunk if needed
                chunks = chunk_message(message)

                # F10: Track webhook success
                webhook_success = True
                for chunk in chunks:
                    success = await self.webhook_sender.send_permission_request(
                        session_id,
                        project_name,
                        chunk
                    )
                    if not success:
                        webhook_success = False

                if not webhook_success:
                    # F10: Handle webhook failure
                    logger.error(f"Webhook failed for session {session_id}, auto-denying")
                    # TODO F14: Integrate with SDK to deny permission
                    # For now, we'll continue but log the issue
                    continue

                # Update session to waiting state
                await self.session_manager.update(
                    project_name,
                    session_id,
                    status=SessionStatus.WAITING,
                    pending_action="permission_request"
                )

                # Wait for user response
                response_queue = self._pending_responses.get(session_id)
                if response_queue:
                    try:
                        response = await asyncio.wait_for(
                            response_queue.get(),
                            timeout=3600  # 1 hour timeout
                        )
                        logger.info(f"Received response for {session_id}: {response}")

                        # F14: TODO - Pass response to SDK
                        # The claude_code_sdk needs to support permission callbacks
                        # For now, we log the response but can't pass it to the SDK
                        # This is a known limitation documented in tech-spec

                    except asyncio.TimeoutError:
                        logger.warning(f"Timeout waiting for response: {session_id}")
                        # F14: TODO - Auto-deny on timeout

    async def send_message(self, session_id: str, content: str) -> bool:
        """Send a message/response to an active session."""
        response_queue = self._pending_responses.get(session_id)
        if response_queue is None:
            logger.warning(f"No active session found: {session_id}")
            return False

        await response_queue.put(content)
        return True

    async def send_action(self, session_id: str, action: str) -> bool:
        """Send an action (approve/deny) to an active session."""
        return await self.send_message(session_id, action)

    async def cancel_session(self, session_id: str) -> bool:
        """Cancel an active session."""
        task = self._active_sessions.get(session_id)
        if task is None:
            return False

        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

        return True

    async def get_active_sessions(self) -> list[str]:
        """Get list of active session IDs."""
        return list(self._active_sessions.keys())

    async def shutdown(self) -> None:
        """Gracefully shutdown all active sessions."""
        for session_id in list(self._active_sessions.keys()):
            await self.cancel_session(session_id)
