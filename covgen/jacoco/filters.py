"""Filters for narrowing down a JaCoCo CoverageReport to relevant subsets.

These filter functions produce new :class:`CoverageReport` instances rather
than mutating the original, following an immutable-data pattern.

- :func:`filter_by_classes` keeps only classes whose fully-qualified names
  appear in a provided list. This is typically used after the seed-to-class
  mapping step to focus on classes related to a particular seed file.
- :func:`filter_with_gaps_only` removes classes that have no coverage gaps
  (i.e. all lines are fully covered), leaving only those with at least one
  branch gap or instruction gap worth targeting.
"""

from __future__ import annotations

from covgen.jacoco.models import CoverageReport


def filter_by_classes(
    report: CoverageReport, class_names: list[str]
) -> CoverageReport:
    """Return a new CoverageReport containing only the specified classes.

    Classes in *class_names* that do not exist in *report* are silently ignored.

    Args:
        report: The source coverage report.
        class_names: Fully-qualified class names to keep.

    Returns:
        A new CoverageReport with only the matching classes.
    """
    filtered_classes = {
        name: report.classes[name]
        for name in class_names
        if name in report.classes
    }
    return CoverageReport(classes=filtered_classes)


def filter_with_gaps_only(report: CoverageReport) -> CoverageReport:
    """Return a new CoverageReport containing only classes with actual gaps.

    A class is considered to have gaps if it has at least one branch gap or
    at least one instruction gap.

    Args:
        report: The source coverage report.

    Returns:
        A new CoverageReport with only classes that have coverage gaps.
    """
    filtered_classes = {
        name: cls
        for name, cls in report.classes.items()
        if cls.branch_gaps or cls.instruction_gaps
    }
    return CoverageReport(classes=filtered_classes)
