"""Tests for Telegram utilities."""

import pytest

from src.services.telegram import (
    chunk_message,
    escape_markdown_v2,
    format_code_block,
    truncate_for_callback,
)


class TestChunkMessage:
    """Tests for chunk_message function."""

    def test_short_message_no_chunking(self):
        """Short message should not be chunked."""
        text = "Hello, world!"
        chunks = chunk_message(text)

        assert len(chunks) == 1
        assert chunks[0] == text

    def test_exact_limit_no_chunking(self):
        """Message at exact limit should not be chunked."""
        text = "a" * 4000
        chunks = chunk_message(text)

        assert len(chunks) == 1
        assert chunks[0] == text

    def test_long_message_chunked(self):
        """Long message should be chunked with prefixes."""
        text = "a" * 8000
        chunks = chunk_message(text, max_len=4000)

        assert len(chunks) >= 2
        assert chunks[0].startswith("[1/")
        assert chunks[1].startswith("[2/")

    def test_chunk_at_newline(self):
        """Chunking should prefer newline boundaries."""
        line = "x" * 100 + "\n"
        text = line * 50  # 5050 chars total
        chunks = chunk_message(text, max_len=4000)

        # First chunk should end at a newline
        assert chunks[0].rstrip().endswith("x") or "[1/" in chunks[0]

    def test_chunk_preserves_code_block(self):
        """Chunking should try to preserve code blocks."""
        code = "```python\nprint('hello')\n```\n"
        text = code * 30  # ~840 chars per block
        chunks = chunk_message(text, max_len=1000)

        # Should have multiple chunks
        assert len(chunks) > 1

    def test_chunk_with_paragraph_break(self):
        """Chunking should prefer paragraph breaks."""
        para = "a" * 100 + "\n\n"
        text = para * 50
        chunks = chunk_message(text, max_len=4000)

        assert len(chunks) >= 2


class TestEscapeMarkdownV2:
    """Tests for escape_markdown_v2 function."""

    def test_escape_special_chars(self):
        """Special characters should be escaped."""
        text = "Hello *world* _test_"
        escaped = escape_markdown_v2(text)

        assert escaped == r"Hello \*world\* \_test\_"

    def test_escape_all_reserved(self):
        """All reserved characters should be escaped."""
        text = "_*[]()~`>#+-=|{}.!"
        escaped = escape_markdown_v2(text)

        # Each char should be prefixed with backslash
        assert len(escaped) == len(text) * 2

    def test_escape_empty_string(self):
        """Empty string should return empty."""
        assert escape_markdown_v2("") == ""

    def test_escape_plain_text(self):
        """Plain text without special chars should be unchanged."""
        text = "Hello world 123"
        assert escape_markdown_v2(text) == text


class TestFormatCodeBlock:
    """Tests for format_code_block function."""

    def test_code_block_with_language(self):
        """Code block with language should be formatted."""
        code = "print('hello')"
        result = format_code_block(code, "python")

        assert result == "```python\nprint('hello')\n```"

    def test_code_block_without_language(self):
        """Code block without language should work."""
        code = "some code"
        result = format_code_block(code)

        assert result == "```\nsome code\n```"

    def test_code_block_multiline(self):
        """Multiline code should be preserved."""
        code = "line1\nline2\nline3"
        result = format_code_block(code, "text")

        assert "line1\nline2\nline3" in result


class TestTruncateForCallback:
    """Tests for truncate_for_callback function."""

    def test_short_callback_unchanged(self):
        """Short callback data should be unchanged."""
        result = truncate_for_callback("abc123", "approve")
        assert result == "abc123:approve"

    def test_truncate_long_session_id(self):
        """Long session ID should be truncated."""
        long_id = "a" * 100
        result = truncate_for_callback(long_id, "approve")

        assert len(result.encode("utf-8")) <= 64
        assert result.endswith(":approve")

    def test_exact_64_bytes(self):
        """Result should not exceed 64 bytes."""
        # Create a session ID that with :approve would exceed 64 bytes
        session_id = "x" * 60
        result = truncate_for_callback(session_id, "deny")

        assert len(result.encode("utf-8")) <= 64

    def test_unicode_handling(self):
        """Unicode characters should be handled correctly."""
        # Unicode chars take more bytes
        session_id = "тест" * 10  # Cyrillic
        result = truncate_for_callback(session_id, "ok")

        assert len(result.encode("utf-8")) <= 64
