"""Telegram message utilities."""

import re
from typing import Iterator


def chunk_message(text: str, max_len: int = 4000) -> list[str]:
    """
    Split long messages into chunks for Telegram.

    Telegram limit is 4096 chars. We use 4000 to leave room for [1/N] prefix.
    Preserves code blocks and splits at newlines when possible.

    Args:
        text: The message text to split
        max_len: Maximum length per chunk (default 4000)

    Returns:
        List of message chunks with [N/Total] prefix if multiple
    """
    if len(text) <= max_len:
        return [text]

    chunks = []
    remaining = text

    while remaining:
        if len(remaining) <= max_len:
            chunks.append(remaining)
            break

        # Find a good split point
        split_pos = _find_split_position(remaining, max_len)
        chunks.append(remaining[:split_pos].rstrip())
        remaining = remaining[split_pos:].lstrip()

    # Add [N/Total] prefix to each chunk
    total = len(chunks)
    if total > 1:
        # Adjust max_len for prefix (e.g., "[10/10] " = 9 chars)
        prefix_len = len(f"[{total}/{total}] ")
        adjusted_max = max_len - prefix_len

        # Re-chunk if needed with adjusted length
        if any(len(c) > adjusted_max for c in chunks):
            return chunk_message(text, adjusted_max)

        chunks = [f"[{i + 1}/{total}] {chunk}" for i, chunk in enumerate(chunks)]

    return chunks


def _find_split_position(text: str, max_len: int) -> int:
    """
    Find the best position to split text.

    Priority:
    1. End of a code block (```)
    2. Empty line (paragraph break)
    3. End of line
    4. Space
    5. Hard cut at max_len
    """
    search_text = text[:max_len]

    # Try to find end of code block
    code_block_end = search_text.rfind("```\n")
    if code_block_end > max_len // 2:
        return code_block_end + 4  # Include the closing ```\n

    # Try to find paragraph break (empty line)
    empty_line = search_text.rfind("\n\n")
    if empty_line > max_len // 2:
        return empty_line + 2

    # Try to find line break
    line_break = search_text.rfind("\n")
    if line_break > max_len // 2:
        return line_break + 1

    # Try to find space
    space = search_text.rfind(" ")
    if space > max_len // 2:
        return space + 1

    # Hard cut
    return max_len


def escape_markdown_v2(text: str) -> str:
    """
    Escape special characters for Telegram MarkdownV2.

    Reserved characters: _ * [ ] ( ) ~ ` > # + - = | { } . !
    """
    escape_chars = r"_*[]()~`>#+-=|{}.!"
    return re.sub(f"([{re.escape(escape_chars)}])", r"\\\1", text)


def format_code_block(code: str, language: str = "") -> str:
    """Format code as a Telegram code block."""
    return f"```{language}\n{code}\n```"


def truncate_for_callback(session_id: str, action: str, max_bytes: int = 64) -> str:
    """
    Create callback_data string within Telegram's 64-byte limit.

    Format: {session_id}:{action}
    """
    callback = f"{session_id}:{action}"
    if len(callback.encode("utf-8")) <= max_bytes:
        return callback

    # Truncate session_id to fit
    action_part = f":{action}"
    available = max_bytes - len(action_part.encode("utf-8"))
    truncated_id = session_id[:available]
    return f"{truncated_id}{action_part}"
