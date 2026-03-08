"""Claude CLI subprocess wrapper for invoking the claude command-line tool."""

from __future__ import annotations

import json
import logging
import subprocess

logger = logging.getLogger(__name__)


class ClaudeCodeError(Exception):
    """Raised when claude CLI invocation fails."""


def invoke_claude(
    prompt: str, model: str | None = None, timeout: int = 120
) -> str:
    """Invoke claude CLI and return the response text.

    Args:
        prompt: The prompt to send
        model: Optional model ID (e.g., "claude-sonnet-4-20250514")
        timeout: Timeout in seconds

    Returns:
        The text response from Claude

    Raises:
        ClaudeCodeError: If the CLI fails or times out
    """
    cmd = ["claude", "-p", "-", "--output-format", "json"]
    if model:
        cmd.extend(["--model", model])

    try:
        result = subprocess.run(
            cmd, input=prompt, capture_output=True, text=True, timeout=timeout
        )
        if result.returncode != 0:
            raise ClaudeCodeError(
                f"claude CLI failed (exit {result.returncode}): {result.stderr}"
            )
        response = json.loads(result.stdout)
        return response.get("result", result.stdout)
    except subprocess.TimeoutExpired:
        raise ClaudeCodeError(f"claude CLI timed out after {timeout}s")
    except json.JSONDecodeError:
        # If JSON parsing fails, return raw stdout
        return result.stdout.strip()


def invoke_claude_with_retry(
    prompt: str,
    model: str | None = None,
    timeout: int = 120,
    max_retries: int = 2,
) -> str:
    """Invoke claude with retry on failure.

    Args:
        prompt: The prompt to send
        model: Optional model ID
        timeout: Timeout in seconds per attempt
        max_retries: Maximum number of retries after initial attempt

    Returns:
        The text response from Claude

    Raises:
        ClaudeCodeError: If all attempts fail
    """
    last_error: ClaudeCodeError | None = None
    for attempt in range(max_retries + 1):
        try:
            return invoke_claude(prompt, model=model, timeout=timeout)
        except ClaudeCodeError as e:
            last_error = e
            logger.warning("Claude CLI attempt %d failed: %s", attempt + 1, e)
    raise last_error  # type: ignore[misc]
