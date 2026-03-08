"""Tests for JaCoCo XML parser, models, and filters."""

from __future__ import annotations

from pathlib import Path

import pytest

from covgen.jacoco.filters import filter_by_classes, filter_with_gaps_only
from covgen.jacoco.parser import parse_jacoco_xml

FIXTURES_DIR = Path(__file__).parent / "fixtures"
SAMPLE_JACOCO = FIXTURES_DIR / "sample_jacoco.xml"

# Expected classes from the sample report
CONTROLLER_FQ = "com.example.orders.OrderController"
SERVICE_FQ = "com.example.orders.OrderService"
PAYMENT_FQ = "com.example.payments.PaymentController"
ALL_CLASSES = sorted([CONTROLLER_FQ, SERVICE_FQ, PAYMENT_FQ])


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


class TestParseJacocoXml:
    def test_parses_sample_successfully(self):
        report = parse_jacoco_xml(SAMPLE_JACOCO)
        assert report is not None

    def test_all_classes_found(self):
        report = parse_jacoco_xml(SAMPLE_JACOCO)
        assert len(report.classes) == 3
        assert set(report.classes.keys()) == set(ALL_CLASSES)

    def test_class_package_name(self):
        report = parse_jacoco_xml(SAMPLE_JACOCO)
        assert report.classes[CONTROLLER_FQ].package_name == "com/example/orders"
        assert report.classes[PAYMENT_FQ].package_name == "com/example/payments"

    def test_class_source_file(self):
        report = parse_jacoco_xml(SAMPLE_JACOCO)
        assert report.classes[CONTROLLER_FQ].source_file == "OrderController.java"
        assert report.classes[SERVICE_FQ].source_file == "OrderService.java"


# ---------------------------------------------------------------------------
# Branch gaps
# ---------------------------------------------------------------------------


class TestBranchGaps:
    def test_controller_branch_gaps(self):
        report = parse_jacoco_xml(SAMPLE_JACOCO)
        gaps = report.get_branch_gaps(CONTROLLER_FQ)
        # Lines with mb > 0 in OrderController.java: 20(mb=1), 24(mb=1), 38(mb=1)
        assert len(gaps) == 3
        gap_lines = [g.line_number for g in gaps]
        assert sorted(gap_lines) == [20, 24, 38]

    def test_service_branch_gaps(self):
        report = parse_jacoco_xml(SAMPLE_JACOCO)
        gaps = report.get_branch_gaps(SERVICE_FQ)
        # Lines with mb > 0 in OrderService.java: 22(mb=1), 26(mb=1), 27(mb=1), 47(mb=1), 50(mb=1)
        assert len(gaps) == 5
        gap_lines = sorted(g.line_number for g in gaps)
        assert gap_lines == [22, 26, 27, 47, 50]

    def test_branch_gap_attributes(self):
        report = parse_jacoco_xml(SAMPLE_JACOCO)
        gaps = report.get_branch_gaps(CONTROLLER_FQ)
        line20 = [g for g in gaps if g.line_number == 20][0]
        assert line20.missed_branches == 1
        assert line20.covered_branches == 0
        assert line20.source_file == "OrderController.java"
        assert line20.fq_class_name == CONTROLLER_FQ


# ---------------------------------------------------------------------------
# Instruction gaps
# ---------------------------------------------------------------------------


class TestInstructionGaps:
    def test_controller_instruction_gaps(self):
        report = parse_jacoco_xml(SAMPLE_JACOCO)
        gaps = report.get_instruction_gaps(CONTROLLER_FQ)
        # Lines with mi > 0 in OrderController.java: 20(mi=3), 21(mi=2), 25(mi=3), 38(mi=4), 39(mi=3), 42(mi=5)
        assert len(gaps) == 6
        gap_lines = sorted(g.line_number for g in gaps)
        assert gap_lines == [20, 21, 25, 38, 39, 42]

    def test_instruction_gap_attributes(self):
        report = parse_jacoco_xml(SAMPLE_JACOCO)
        gaps = report.get_instruction_gaps(CONTROLLER_FQ)
        line20 = [g for g in gaps if g.line_number == 20][0]
        assert line20.missed_instructions == 3
        assert line20.covered_instructions == 0


# ---------------------------------------------------------------------------
# CoverageReport methods
# ---------------------------------------------------------------------------


class TestCoverageReportMethods:
    def test_all_class_names_sorted(self):
        report = parse_jacoco_xml(SAMPLE_JACOCO)
        names = report.all_class_names()
        assert names == ALL_CLASSES

    def test_get_branch_gaps_nonexistent_class(self):
        report = parse_jacoco_xml(SAMPLE_JACOCO)
        result = report.get_branch_gaps("com.nonexistent.Foo")
        assert result == []

    def test_get_instruction_gaps_nonexistent_class(self):
        report = parse_jacoco_xml(SAMPLE_JACOCO)
        result = report.get_instruction_gaps("com.nonexistent.Foo")
        assert result == []


# ---------------------------------------------------------------------------
# Filters
# ---------------------------------------------------------------------------


class TestFilterByClasses:
    def test_filter_keeps_only_specified(self):
        report = parse_jacoco_xml(SAMPLE_JACOCO)
        filtered = filter_by_classes(report, [CONTROLLER_FQ])
        assert list(filtered.classes.keys()) == [CONTROLLER_FQ]

    def test_filter_ignores_unknown_classes(self):
        report = parse_jacoco_xml(SAMPLE_JACOCO)
        filtered = filter_by_classes(report, [CONTROLLER_FQ, "com.fake.Missing"])
        assert len(filtered.classes) == 1
        assert CONTROLLER_FQ in filtered.classes

    def test_filter_empty_list(self):
        report = parse_jacoco_xml(SAMPLE_JACOCO)
        filtered = filter_by_classes(report, [])
        assert len(filtered.classes) == 0


class TestFilterWithGapsOnly:
    def test_all_sample_classes_have_gaps(self):
        report = parse_jacoco_xml(SAMPLE_JACOCO)
        filtered = filter_with_gaps_only(report)
        # All 3 classes in sample have gaps
        assert len(filtered.classes) == 3

    def test_removes_classes_without_gaps(self):
        from covgen.jacoco.models import ClassCoverage, CoverageReport

        # Build a report with one gapped class and one clean class
        gapped = ClassCoverage(
            fq_class_name="com.example.Gapped",
            package_name="com/example",
            source_file="Gapped.java",
            branch_gaps=[],
            instruction_gaps=[
                # one instruction gap
                __import__("covgen.jacoco.models", fromlist=["InstructionGap"]).InstructionGap(
                    source_file="Gapped.java",
                    package_name="com/example",
                    fq_class_name="com.example.Gapped",
                    line_number=10,
                    missed_instructions=3,
                    covered_instructions=5,
                )
            ],
        )
        clean = ClassCoverage(
            fq_class_name="com.example.Clean",
            package_name="com/example",
            source_file="Clean.java",
            branch_gaps=[],
            instruction_gaps=[],
        )
        report = CoverageReport(
            classes={
                "com.example.Gapped": gapped,
                "com.example.Clean": clean,
            }
        )
        filtered = filter_with_gaps_only(report)
        assert len(filtered.classes) == 1
        assert "com.example.Gapped" in filtered.classes


# ---------------------------------------------------------------------------
# Error cases
# ---------------------------------------------------------------------------


class TestParserErrors:
    def test_file_not_found(self):
        with pytest.raises(FileNotFoundError):
            parse_jacoco_xml(Path("/nonexistent/jacoco.xml"))

    def test_malformed_xml(self, tmp_path):
        bad_xml = tmp_path / "bad.xml"
        bad_xml.write_text("<<<not valid xml>>>")
        with pytest.raises(ValueError, match="Malformed XML"):
            parse_jacoco_xml(bad_xml)
