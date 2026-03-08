"""Tests for covgen.llm.claude_code, prompts, and context_manager modules."""

from __future__ import annotations

import json
import subprocess

import pytest

from covgen.llm.claude_code import ClaudeCodeError, invoke_claude, invoke_claude_with_retry
from covgen.llm.context_manager import (
    build_snippet_context,
    prioritize_snippets,
    should_split_prompt,
)
from covgen.llm.prompts import build_branch_prompt, build_instruction_prompt
from covgen.source.models import SourceSnippet


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_snippet(
    fq_class_name: str = "com.example.Foo",
    file_path: str = "/src/Foo.java",
    start_line: int = 1,
    end_line: int = 10,
    target_line: int = 5,
    code: str = "int x = 0;",
    priority: int = 0,
) -> SourceSnippet:
    return SourceSnippet(
        fq_class_name=fq_class_name,
        file_path=file_path,
        start_line=start_line,
        end_line=end_line,
        target_line=target_line,
        code=code,
        priority=priority,
    )


# ---------------------------------------------------------------------------
# invoke_claude
# ---------------------------------------------------------------------------


class TestInvokeClaude:
    """Tests for invoke_claude (subprocess mocked)."""

    def test_success(self, mocker):
        """Successful invocation returns the 'result' field from JSON stdout."""
        mock_run = mocker.patch("covgen.llm.claude_code.subprocess.run")
        mock_run.return_value = mocker.Mock(
            returncode=0,
            stdout=json.dumps({"result": "hello world"}),
            stderr="",
        )
        result = invoke_claude("test prompt")
        assert result == "hello world"
        mock_run.assert_called_once()
        call_args = mock_run.call_args
        assert call_args[0][0] == ["claude", "-p", "-", "--output-format", "json"]
        assert call_args[1]["input"] == "test prompt"

    def test_non_zero_exit_raises_error(self, mocker):
        """Non-zero exit code raises ClaudeCodeError."""
        mock_run = mocker.patch("covgen.llm.claude_code.subprocess.run")
        mock_run.return_value = mocker.Mock(
            returncode=1,
            stdout="",
            stderr="something went wrong",
        )
        with pytest.raises(ClaudeCodeError, match="claude CLI failed"):
            invoke_claude("test prompt")

    def test_timeout_raises_error(self, mocker):
        """subprocess.TimeoutExpired raises ClaudeCodeError."""
        mock_run = mocker.patch("covgen.llm.claude_code.subprocess.run")
        mock_run.side_effect = subprocess.TimeoutExpired(cmd="claude", timeout=120)
        with pytest.raises(ClaudeCodeError, match="timed out"):
            invoke_claude("test prompt", timeout=120)

    def test_non_json_stdout_returns_raw(self, mocker):
        """When stdout is not valid JSON, return raw stripped stdout."""
        mock_run = mocker.patch("covgen.llm.claude_code.subprocess.run")
        mock_run.return_value = mocker.Mock(
            returncode=0,
            stdout="plain text response\n",
            stderr="",
        )
        result = invoke_claude("test prompt")
        assert result == "plain text response"

    def test_model_parameter_passed(self, mocker):
        """When model is specified, --model flag is included in command."""
        mock_run = mocker.patch("covgen.llm.claude_code.subprocess.run")
        mock_run.return_value = mocker.Mock(
            returncode=0,
            stdout=json.dumps({"result": "ok"}),
            stderr="",
        )
        invoke_claude("prompt", model="claude-sonnet-4-20250514")
        cmd = mock_run.call_args[0][0]
        assert "--model" in cmd
        assert "claude-sonnet-4-20250514" in cmd


# ---------------------------------------------------------------------------
# invoke_claude_with_retry
# ---------------------------------------------------------------------------


class TestInvokeClaudeWithRetry:
    """Tests for invoke_claude_with_retry."""

    def test_retries_on_failure(self, mocker):
        """Retries up to max_retries and eventually raises if all fail."""
        mock_invoke = mocker.patch("covgen.llm.claude_code.invoke_claude")
        mock_invoke.side_effect = ClaudeCodeError("fail")
        with pytest.raises(ClaudeCodeError, match="fail"):
            invoke_claude_with_retry("prompt", max_retries=2)
        # initial attempt + 2 retries = 3 calls
        assert mock_invoke.call_count == 3

    def test_succeeds_on_second_attempt(self, mocker):
        """Succeeds after first attempt fails."""
        mock_invoke = mocker.patch("covgen.llm.claude_code.invoke_claude")
        mock_invoke.side_effect = [ClaudeCodeError("fail"), "success"]
        result = invoke_claude_with_retry("prompt", max_retries=2)
        assert result == "success"
        assert mock_invoke.call_count == 2


# ---------------------------------------------------------------------------
# build_branch_prompt / build_instruction_prompt
# ---------------------------------------------------------------------------


class TestPrompts:
    """Tests for prompt builders."""

    SEED_JSON = '{"amount": 100}'
    SNIPPETS = [
        {
            "class_name": "com.example.Calculator",
            "file_path": "/src/Calculator.java",
            "start_line": 10,
            "end_line": 20,
            "target_line": 15,
            "code": "if (amount > 0) {\n    return amount;\n}",
        }
    ]

    def test_build_branch_prompt_produces_valid_string(self):
        """build_branch_prompt returns a non-empty string containing key fragments."""
        prompt = build_branch_prompt(self.SEED_JSON, self.SNIPPETS, max_variations=5)
        assert isinstance(prompt, str)
        assert len(prompt) > 0
        assert "branch coverage" in prompt.lower()
        assert self.SEED_JSON in prompt
        assert "MISSED BRANCH" in prompt
        assert "Calculator" in prompt
        assert "5" in prompt  # max_variations

    def test_build_instruction_prompt_produces_valid_string(self):
        """build_instruction_prompt returns a non-empty string containing key fragments."""
        prompt = build_instruction_prompt(self.SEED_JSON, self.SNIPPETS, max_variations=3)
        assert isinstance(prompt, str)
        assert len(prompt) > 0
        assert "instruction coverage" in prompt.lower()
        assert self.SEED_JSON in prompt
        assert "MISSED" in prompt
        assert "Calculator" in prompt


# ---------------------------------------------------------------------------
# prioritize_snippets
# ---------------------------------------------------------------------------


class TestPrioritizeSnippets:
    """Tests for prioritize_snippets."""

    def test_limits_count(self):
        """Returns at most max_snippets results."""
        snippets = [_make_snippet(priority=i) for i in range(20)]
        result = prioritize_snippets(snippets, max_snippets=5)
        assert len(result) == 5

    def test_sorts_by_priority(self):
        """Snippets are sorted by priority (lower = higher priority)."""
        snippets = [
            _make_snippet(priority=3, fq_class_name="Low"),
            _make_snippet(priority=1, fq_class_name="High"),
            _make_snippet(priority=2, fq_class_name="Mid"),
        ]
        result = prioritize_snippets(snippets, max_snippets=10)
        assert [s.fq_class_name for s in result] == ["High", "Mid", "Low"]

    def test_trims_long_snippets(self):
        """Snippets exceeding max_lines_per_snippet are trimmed."""
        long_code = "\n".join(f"line {i}" for i in range(100))
        snippet = _make_snippet(
            code=long_code, start_line=1, end_line=100, target_line=50
        )
        result = prioritize_snippets([snippet], max_snippets=10, max_lines_per_snippet=20)
        assert len(result) == 1
        trimmed_lines = result[0].code.splitlines()
        assert len(trimmed_lines) == 20


# ---------------------------------------------------------------------------
# build_snippet_context
# ---------------------------------------------------------------------------


class TestBuildSnippetContext:
    """Tests for build_snippet_context."""

    def test_returns_correct_dict_format(self):
        """Each snippet is converted to a dict with the expected keys."""
        snippets = [
            _make_snippet(fq_class_name="com.Foo", file_path="/Foo.java",
                          start_line=1, end_line=10, target_line=5,
                          code="int x;"),
        ]
        result = build_snippet_context(snippets)
        assert len(result) == 1
        d = result[0]
        assert d["class_name"] == "com.Foo"
        assert d["file_path"] == "/Foo.java"
        assert d["start_line"] == 1
        assert d["end_line"] == 10
        assert d["target_line"] == 5
        assert d["code"] == "int x;"

    def test_multiple_snippets(self):
        """Multiple snippets each produce a dict."""
        snippets = [_make_snippet(priority=i) for i in range(3)]
        result = build_snippet_context(snippets)
        assert len(result) == 3


# ---------------------------------------------------------------------------
# should_split_prompt
# ---------------------------------------------------------------------------


class TestShouldSplitPrompt:
    """Tests for should_split_prompt."""

    def test_single_batch_when_under_limit(self):
        """All gaps fit in one batch when total_gaps <= max_gaps_per_prompt."""
        result = should_split_prompt(5, max_gaps_per_prompt=10)
        assert result == [[0, 5]]

    def test_single_batch_at_exact_limit(self):
        """Exactly max_gaps_per_prompt gaps yields one batch."""
        result = should_split_prompt(10, max_gaps_per_prompt=10)
        assert result == [[0, 10]]

    def test_multiple_batches(self):
        """Gaps exceeding max_gaps_per_prompt are split into multiple batches."""
        result = should_split_prompt(25, max_gaps_per_prompt=10)
        assert result == [[0, 10], [10, 20], [20, 25]]

    def test_single_gap(self):
        """A single gap produces one batch."""
        result = should_split_prompt(1, max_gaps_per_prompt=10)
        assert result == [[0, 1]]
