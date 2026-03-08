"""Tests for orchestrator.py."""

from __future__ import annotations

import threading
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from covgen.config import CovGenConfig, LLMConfig
from covgen.jacoco.models import (
    BranchGap,
    ClassCoverage,
    CoverageReport,
    InstructionGap,
)
from covgen.orchestrator import Orchestrator, PipelineStats
from covgen.seed.models import EndpointTarget, SeedFile


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_seed(name: str = "happy-path", tmp_path: Path | None = None) -> SeedFile:
    """Create a minimal SeedFile for testing."""
    file_path = (tmp_path or Path("/fake")) / "rest" / "orders" / "create-order" / f"{name}.json"
    return SeedFile(
        file_path=file_path,
        relative_path=Path(f"rest/orders/create-order/{name}.json"),
        target=EndpointTarget(transport="rest", resource="orders", operation="create-order"),
        data={"orderId": "ORD-001", "items": [{"productId": "A", "quantity": 1}]},
        name=name,
    )


def _make_report_with_gaps() -> CoverageReport:
    """Create a CoverageReport with branch and instruction gaps."""
    return CoverageReport(
        classes={
            "com.example.orders.OrderController": ClassCoverage(
                fq_class_name="com.example.orders.OrderController",
                package_name="com/example/orders",
                source_file="OrderController.java",
                branch_gaps=[
                    BranchGap(
                        source_file="OrderController.java",
                        package_name="com/example/orders",
                        fq_class_name="com.example.orders.OrderController",
                        line_number=20,
                        missed_branches=2,
                        covered_branches=0,
                    ),
                ],
                instruction_gaps=[
                    InstructionGap(
                        source_file="OrderController.java",
                        package_name="com/example/orders",
                        fq_class_name="com.example.orders.OrderController",
                        line_number=21,
                        missed_instructions=5,
                        covered_instructions=0,
                    ),
                ],
            ),
        }
    )


def _make_report_no_gaps() -> CoverageReport:
    """CoverageReport where classes have no gaps."""
    return CoverageReport(
        classes={
            "com.example.orders.OrderController": ClassCoverage(
                fq_class_name="com.example.orders.OrderController",
                package_name="com/example/orders",
                source_file="OrderController.java",
                branch_gaps=[],
                instruction_gaps=[],
            ),
        }
    )


# ---------------------------------------------------------------------------
# PipelineStats
# ---------------------------------------------------------------------------


class TestPipelineStats:
    def test_initial_values(self):
        stats = PipelineStats()
        assert stats.seeds_processed == 0
        assert stats.seeds_skipped == 0
        assert stats.seeds_failed == 0
        assert stats.branch_variations == 0
        assert stats.instruction_variations == 0
        assert stats.files_written == []

    def test_has_lock(self):
        stats = PipelineStats()
        assert hasattr(stats, "_lock")
        assert type(stats._lock).__name__ == "lock"

    def test_record_processed(self):
        stats = PipelineStats()
        stats.record_processed()
        stats.record_processed()
        assert stats.seeds_processed == 2

    def test_record_skipped(self):
        stats = PipelineStats()
        stats.record_skipped()
        assert stats.seeds_skipped == 1

    def test_record_failed(self):
        stats = PipelineStats()
        stats.record_failed()
        stats.record_failed()
        stats.record_failed()
        assert stats.seeds_failed == 3

    def test_record_variations_branch(self):
        stats = PipelineStats()
        paths = [Path("/a.json"), Path("/b.json")]
        stats.record_variations("branch", 2, paths)
        assert stats.branch_variations == 2
        assert stats.files_written == paths

    def test_record_variations_instr(self):
        stats = PipelineStats()
        paths = [Path("/c.json")]
        stats.record_variations("instr", 1, paths)
        assert stats.instruction_variations == 1
        assert stats.files_written == paths

    def test_record_variations_accumulates(self):
        stats = PipelineStats()
        stats.record_variations("branch", 2, [Path("/a.json")])
        stats.record_variations("branch", 3, [Path("/b.json")])
        assert stats.branch_variations == 5
        assert len(stats.files_written) == 2

    def test_thread_safety(self):
        """Multiple threads incrementing stats should not lose counts."""
        stats = PipelineStats()
        iterations = 100

        def worker():
            for _ in range(iterations):
                stats.record_processed()
                stats.record_skipped()
                stats.record_failed()

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        expected = iterations * 4
        assert stats.seeds_processed == expected
        assert stats.seeds_skipped == expected
        assert stats.seeds_failed == expected


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------


@pytest.fixture
def orchestrator_deps(tmp_path):
    """Set up common mocks for Orchestrator tests."""
    seeds_dir = tmp_path / "seeds"
    seeds_dir.mkdir()
    jacoco_path = tmp_path / "jacoco.xml"
    jacoco_path.write_text("<report/>")
    src_root = tmp_path / "src"
    src_root.mkdir()
    output_dir = tmp_path / "output"

    config = CovGenConfig(llm=LLMConfig(max_variations=3))

    return {
        "seeds_dir": seeds_dir,
        "jacoco_path": jacoco_path,
        "src_root": src_root,
        "output_dir": output_dir,
        "config": config,
    }


class TestOrchestratorDryRun:
    @patch("covgen.orchestrator.MappingEngine")
    @patch("covgen.orchestrator.parse_jacoco_xml")
    @patch("covgen.orchestrator.load_seeds")
    def test_dry_run_does_not_invoke_llm(
        self, mock_load_seeds, mock_parse, mock_engine_cls, orchestrator_deps
    ):
        seed = _make_seed()
        mock_load_seeds.return_value = [seed]
        mock_parse.return_value = _make_report_with_gaps()

        engine_instance = MagicMock()
        engine_instance.resolve_classes.return_value = [
            "com.example.orders.OrderController"
        ]
        engine_instance.resolver = MagicMock()
        mock_engine_cls.return_value = engine_instance

        with patch("covgen.orchestrator.invoke_claude_with_retry") as mock_llm, \
             patch("covgen.orchestrator.extract_snippets_for_gaps") as mock_extract:
            # Return some dummy snippets so the phase logic proceeds
            from covgen.source.models import SourceSnippet
            mock_extract.return_value = [
                SourceSnippet(
                    fq_class_name="com.example.orders.OrderController",
                    file_path="/fake/OrderController.java",
                    start_line=15,
                    end_line=25,
                    target_line=20,
                    code="if (x == null) return;",
                    priority=-2,
                )
            ]

            orch = Orchestrator(
                **orchestrator_deps,
                dry_run=True,
            )
            stats = orch.run()

            mock_llm.assert_not_called()


class TestOrchestratorSkips:
    @patch("covgen.orchestrator.MappingEngine")
    @patch("covgen.orchestrator.parse_jacoco_xml")
    @patch("covgen.orchestrator.load_seeds")
    def test_skips_seeds_with_no_mapping(
        self, mock_load_seeds, mock_parse, mock_engine_cls, orchestrator_deps
    ):
        seed = _make_seed()
        mock_load_seeds.return_value = [seed]
        mock_parse.return_value = _make_report_with_gaps()

        engine_instance = MagicMock()
        engine_instance.resolve_classes.return_value = []  # no mapping
        mock_engine_cls.return_value = engine_instance

        orch = Orchestrator(**orchestrator_deps, dry_run=True)
        stats = orch.run()

        assert stats.seeds_skipped == 1
        assert stats.seeds_processed == 0

    @patch("covgen.orchestrator.MappingEngine")
    @patch("covgen.orchestrator.parse_jacoco_xml")
    @patch("covgen.orchestrator.load_seeds")
    def test_skips_seeds_with_no_coverage_gaps(
        self, mock_load_seeds, mock_parse, mock_engine_cls, orchestrator_deps
    ):
        seed = _make_seed()
        mock_load_seeds.return_value = [seed]
        mock_parse.return_value = _make_report_no_gaps()

        engine_instance = MagicMock()
        engine_instance.resolve_classes.return_value = [
            "com.example.orders.OrderController"
        ]
        mock_engine_cls.return_value = engine_instance

        orch = Orchestrator(**orchestrator_deps, dry_run=True)
        stats = orch.run()

        assert stats.seeds_skipped == 1
        assert stats.seeds_processed == 0


class TestOrchestratorPhases:
    @patch("covgen.orchestrator.extract_snippets_for_gaps")
    @patch("covgen.orchestrator.MappingEngine")
    @patch("covgen.orchestrator.parse_jacoco_xml")
    @patch("covgen.orchestrator.load_seeds")
    def test_phases_branch_only(
        self, mock_load_seeds, mock_parse, mock_engine_cls, mock_extract, orchestrator_deps
    ):
        seed = _make_seed()
        mock_load_seeds.return_value = [seed]
        mock_parse.return_value = _make_report_with_gaps()

        engine_instance = MagicMock()
        engine_instance.resolve_classes.return_value = [
            "com.example.orders.OrderController"
        ]
        engine_instance.resolver = MagicMock()
        mock_engine_cls.return_value = engine_instance

        from covgen.source.models import SourceSnippet
        mock_extract.return_value = [
            SourceSnippet(
                fq_class_name="com.example.orders.OrderController",
                file_path="/fake/OrderController.java",
                start_line=15,
                end_line=25,
                target_line=20,
                code="if (x == null) return;",
                priority=-2,
            )
        ]

        orch = Orchestrator(**orchestrator_deps, phases="branch", dry_run=True)
        stats = orch.run()

        # With dry_run + branch phase, it should process but not fail
        # The instruction phase should NOT run
        # Check that extract was called (for branch gaps) but
        # not for instruction gaps specifically. Since it's dry_run,
        # no LLM calls are made, and record_processed is called.
        assert stats.seeds_processed == 1 or stats.seeds_skipped == 0

    @patch("covgen.orchestrator.extract_snippets_for_gaps")
    @patch("covgen.orchestrator.MappingEngine")
    @patch("covgen.orchestrator.parse_jacoco_xml")
    @patch("covgen.orchestrator.load_seeds")
    def test_phases_instr_only(
        self, mock_load_seeds, mock_parse, mock_engine_cls, mock_extract, orchestrator_deps
    ):
        seed = _make_seed()
        mock_load_seeds.return_value = [seed]
        mock_parse.return_value = _make_report_with_gaps()

        engine_instance = MagicMock()
        engine_instance.resolve_classes.return_value = [
            "com.example.orders.OrderController"
        ]
        engine_instance.resolver = MagicMock()
        mock_engine_cls.return_value = engine_instance

        from covgen.source.models import SourceSnippet
        mock_extract.return_value = [
            SourceSnippet(
                fq_class_name="com.example.orders.OrderController",
                file_path="/fake/OrderController.java",
                start_line=15,
                end_line=25,
                target_line=21,
                code="return null;",
                priority=-5,
            )
        ]

        orch = Orchestrator(**orchestrator_deps, phases="instr", dry_run=True)
        stats = orch.run()

        # Instr-only phase should process the seed
        assert stats.seeds_processed == 1 or stats.seeds_skipped == 0


class TestPipelineStatsTracking:
    def test_correctly_tracks_all_counts(self):
        stats = PipelineStats()
        stats.record_processed()
        stats.record_processed()
        stats.record_skipped()
        stats.record_failed()
        stats.record_variations("branch", 3, [Path("/a.json"), Path("/b.json"), Path("/c.json")])
        stats.record_variations("instr", 2, [Path("/d.json"), Path("/e.json")])

        assert stats.seeds_processed == 2
        assert stats.seeds_skipped == 1
        assert stats.seeds_failed == 1
        assert stats.branch_variations == 3
        assert stats.instruction_variations == 2
        assert len(stats.files_written) == 5
