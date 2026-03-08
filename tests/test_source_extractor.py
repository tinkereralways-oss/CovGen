"""Tests for source/extractor.py."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from covgen.source.extractor import extract_snippet, _merge_overlapping, extract_snippets_for_gaps
from covgen.source.models import SourceSnippet

FIXTURES_DIR = Path(__file__).parent / "fixtures"
SAMPLE_SOURCE = FIXTURES_DIR / "sample_source"
ORDER_CONTROLLER = SAMPLE_SOURCE / "com" / "example" / "orders" / "OrderController.java"


# ---------------------------------------------------------------------------
# extract_snippet
# ---------------------------------------------------------------------------


class TestExtractSnippet:
    def test_returns_snippet_with_correct_line_range(self):
        snippet = extract_snippet(ORDER_CONTROLLER, target_line=20, context_lines=3)
        assert snippet is not None
        assert snippet.start_line == 17
        assert snippet.end_line == 23
        assert snippet.target_line == 20
        # Code should contain the target line content
        assert "badRequest" in snippet.code or "null" in snippet.code

    def test_returns_none_for_nonexistent_file(self):
        result = extract_snippet(Path("/nonexistent/file.java"), target_line=1)
        assert result is None

    def test_returns_none_for_out_of_range_line_zero(self):
        result = extract_snippet(ORDER_CONTROLLER, target_line=0)
        assert result is None

    def test_returns_none_for_out_of_range_line_too_large(self):
        result = extract_snippet(ORDER_CONTROLLER, target_line=9999)
        assert result is None

    def test_accepts_fq_class_name_parameter(self):
        snippet = extract_snippet(
            ORDER_CONTROLLER,
            target_line=20,
            fq_class_name="com.example.orders.OrderController",
        )
        assert snippet is not None
        assert snippet.fq_class_name == "com.example.orders.OrderController"

    def test_defaults_fq_class_name_to_empty_string(self):
        snippet = extract_snippet(ORDER_CONTROLLER, target_line=20)
        assert snippet is not None
        assert snippet.fq_class_name == ""

    def test_snippet_near_file_start_clamps_start_line(self):
        snippet = extract_snippet(ORDER_CONTROLLER, target_line=1, context_lines=5)
        assert snippet is not None
        assert snippet.start_line == 1

    def test_snippet_near_file_end_clamps_end_line(self):
        # OrderController.java has 52 lines
        snippet = extract_snippet(ORDER_CONTROLLER, target_line=52, context_lines=5)
        assert snippet is not None
        assert snippet.end_line == 52

    def test_file_path_stored_as_string(self):
        snippet = extract_snippet(ORDER_CONTROLLER, target_line=20)
        assert snippet is not None
        assert isinstance(snippet.file_path, str)
        assert snippet.file_path == str(ORDER_CONTROLLER)


# ---------------------------------------------------------------------------
# _merge_overlapping
# ---------------------------------------------------------------------------


class TestMergeOverlapping:
    def test_empty_list_returns_empty(self):
        assert _merge_overlapping([], context_lines=10) == []

    def test_merges_overlapping_snippets_same_file(self, tmp_path: Path):
        # Create a temp file with enough lines
        java_file = tmp_path / "Test.java"
        java_file.write_text("\n".join(f"line {i}" for i in range(1, 31)))

        s1 = SourceSnippet(
            fq_class_name="com.example.Test",
            file_path=str(java_file),
            start_line=1,
            end_line=10,
            target_line=5,
            code="code1",
            priority=-3,
        )
        s2 = SourceSnippet(
            fq_class_name="com.example.Test",
            file_path=str(java_file),
            start_line=12,
            end_line=20,
            target_line=15,
            code="code2",
            priority=-5,
        )
        # context_lines=2: s1.end_line(10) + 2 + 1 = 13 >= s2.start_line(12) -> merge
        merged = _merge_overlapping([s1, s2], context_lines=2)
        assert len(merged) == 1
        assert merged[0].start_line == 1
        assert merged[0].end_line == 20

    def test_uses_context_lines_in_proximity_check(self, tmp_path: Path):
        java_file = tmp_path / "Test.java"
        java_file.write_text("\n".join(f"line {i}" for i in range(1, 31)))

        s1 = SourceSnippet(
            fq_class_name="com.example.Test",
            file_path=str(java_file),
            start_line=1,
            end_line=5,
            target_line=3,
            code="code1",
        )
        s2 = SourceSnippet(
            fq_class_name="com.example.Test",
            file_path=str(java_file),
            start_line=20,
            end_line=25,
            target_line=22,
            code="code2",
        )
        # context_lines=0: 5 + 0 + 1 = 6 < 20 -> no merge
        merged = _merge_overlapping([s1, s2], context_lines=0)
        assert len(merged) == 2

    def test_keeps_separate_snippets_from_different_files(self, tmp_path: Path):
        file_a = tmp_path / "A.java"
        file_b = tmp_path / "B.java"
        file_a.write_text("\n".join(f"line {i}" for i in range(1, 21)))
        file_b.write_text("\n".join(f"line {i}" for i in range(1, 21)))

        s1 = SourceSnippet(
            fq_class_name="com.example.A",
            file_path=str(file_a),
            start_line=1,
            end_line=10,
            target_line=5,
            code="code1",
        )
        s2 = SourceSnippet(
            fq_class_name="com.example.B",
            file_path=str(file_b),
            start_line=1,
            end_line=10,
            target_line=5,
            code="code2",
        )
        merged = _merge_overlapping([s1, s2], context_lines=10)
        assert len(merged) == 2

    def test_merged_snippet_keeps_min_priority(self, tmp_path: Path):
        java_file = tmp_path / "Test.java"
        java_file.write_text("\n".join(f"line {i}" for i in range(1, 31)))

        s1 = SourceSnippet(
            fq_class_name="com.example.Test",
            file_path=str(java_file),
            start_line=1,
            end_line=10,
            target_line=5,
            code="code1",
            priority=-2,
        )
        s2 = SourceSnippet(
            fq_class_name="com.example.Test",
            file_path=str(java_file),
            start_line=8,
            end_line=18,
            target_line=12,
            code="code2",
            priority=-7,
        )
        merged = _merge_overlapping([s1, s2], context_lines=0)
        assert len(merged) == 1
        assert merged[0].priority == -7  # min of -2 and -7


# ---------------------------------------------------------------------------
# extract_snippets_for_gaps
# ---------------------------------------------------------------------------


class TestExtractSnippetsForGaps:
    def test_with_mock_resolver_and_gaps(self):
        resolver = MagicMock()
        resolver.resolve.return_value = ORDER_CONTROLLER

        gap = MagicMock()
        gap.fq_class_name = "com.example.orders.OrderController"
        gap.line_number = 20
        gap.missed_branches = 2

        snippets = extract_snippets_for_gaps(resolver, [gap], context_lines=3)
        assert len(snippets) == 1
        assert snippets[0].target_line == 20
        assert snippets[0].fq_class_name == "com.example.orders.OrderController"

    def test_respects_max_snippets(self):
        resolver = MagicMock()
        resolver.resolve.return_value = ORDER_CONTROLLER

        # Create many gaps at different lines
        gaps = []
        for line in [18, 20, 25, 30, 35, 40, 45, 50]:
            gap = MagicMock()
            gap.fq_class_name = "com.example.orders.OrderController"
            gap.line_number = line
            gap.missed_branches = 1
            gaps.append(gap)

        # Use context_lines=0 to avoid merging, max_snippets=3
        snippets = extract_snippets_for_gaps(
            resolver, gaps, context_lines=0, max_snippets=3
        )
        assert len(snippets) <= 3

    def test_priority_is_negative(self):
        resolver = MagicMock()
        resolver.resolve.return_value = ORDER_CONTROLLER

        gap = MagicMock()
        gap.fq_class_name = "com.example.orders.OrderController"
        gap.line_number = 20
        gap.missed_branches = 5

        snippets = extract_snippets_for_gaps(resolver, [gap], context_lines=3)
        assert len(snippets) == 1
        # Priority should be negative: -(missed_branches)
        assert snippets[0].priority == -5

    def test_unresolvable_gap_is_skipped(self):
        resolver = MagicMock()
        resolver.resolve.return_value = None

        gap = MagicMock()
        gap.fq_class_name = "com.example.Unknown"
        gap.line_number = 10
        gap.missed_branches = 1

        snippets = extract_snippets_for_gaps(resolver, [gap])
        assert len(snippets) == 0

    def test_instruction_gap_uses_missed_instructions(self):
        resolver = MagicMock()
        resolver.resolve.return_value = ORDER_CONTROLLER

        gap = MagicMock()
        gap.fq_class_name = "com.example.orders.OrderController"
        gap.line_number = 20
        gap.missed_branches = 0
        gap.missed_instructions = 8

        snippets = extract_snippets_for_gaps(resolver, [gap], context_lines=3)
        assert len(snippets) == 1
        assert snippets[0].priority == -8
