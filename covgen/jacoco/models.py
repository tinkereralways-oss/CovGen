"""Data models representing a parsed JaCoCo XML coverage report.

These models capture the coverage gap information extracted from a JaCoCo XML
report and are produced by :mod:`covgen.jacoco.parser` and consumed by the
orchestrator for test-data generation.

Key classes:

- **LineCoverage** holds raw per-line data (mi/ci/mb/cb) from ``<line>``
  elements in the XML report.
- **BranchGap** represents any line where ``missed_branches > 0`` (i.e.
  ``mb > 0`` in JaCoCo XML), indicating an untested branch condition.
- **InstructionGap** represents any line where ``missed_instructions > 0``
  (i.e. ``mi > 0``), indicating unreached bytecode instructions.
- **ClassCoverage** groups branch and instruction gaps by fully-qualified
  Java class name.
- **CoverageReport** is the top-level container, keyed by fully-qualified
  class name, providing lookup helpers for gaps.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class LineCoverage:
    """Line-level coverage data from a JaCoCo <line> element."""

    line_number: int
    missed_instructions: int  # mi
    covered_instructions: int  # ci
    missed_branches: int  # mb
    covered_branches: int  # cb


@dataclass
class BranchGap:
    """A line with missed branches (mb > 0)."""

    source_file: str  # e.g. "OrderController.java"
    package_name: str  # e.g. "com/example/orders"
    fq_class_name: str  # e.g. "com.example.orders.OrderController"
    line_number: int
    missed_branches: int
    covered_branches: int


@dataclass
class InstructionGap:
    """A line with missed instructions (mi > 0)."""

    source_file: str
    package_name: str
    fq_class_name: str
    line_number: int
    missed_instructions: int
    covered_instructions: int


@dataclass
class ClassCoverage:
    """Coverage data for a single class."""

    fq_class_name: str  # e.g. "com.example.orders.OrderController"
    package_name: str
    source_file: str
    branch_gaps: list[BranchGap] = field(default_factory=list)
    instruction_gaps: list[InstructionGap] = field(default_factory=list)


@dataclass
class CoverageReport:
    """Aggregated coverage report containing all parsed classes."""

    classes: dict[str, ClassCoverage] = field(default_factory=dict)

    def get_branch_gaps(self, fq_class_name: str) -> list[BranchGap]:
        """Return branch gaps for the given fully-qualified class name.

        Returns an empty list if the class is not found.
        """
        cls = self.classes.get(fq_class_name)
        if cls is None:
            return []
        return cls.branch_gaps

    def get_instruction_gaps(self, fq_class_name: str) -> list[InstructionGap]:
        """Return instruction gaps for the given fully-qualified class name.

        Returns an empty list if the class is not found.
        """
        cls = self.classes.get(fq_class_name)
        if cls is None:
            return []
        return cls.instruction_gaps

    def all_class_names(self) -> list[str]:
        """Return a sorted list of all fully-qualified class names in the report."""
        return sorted(self.classes.keys())
