"""Parser for JaCoCo XML coverage reports."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

from covgen.jacoco.models import (
    BranchGap,
    ClassCoverage,
    CoverageReport,
    InstructionGap,
)


def parse_jacoco_xml(xml_path: Path) -> CoverageReport:
    """Parse a JaCoCo XML report file.

    Uses xml.etree.ElementTree for parsing. Builds ClassCoverage objects by
    correlating <class> elements (for FQ names) with <sourcefile> elements
    (for line-level data) within each <package>.

    Args:
        xml_path: Path to the JaCoCo XML report file.

    Returns:
        A CoverageReport containing all parsed class coverage data.

    Raises:
        FileNotFoundError: If xml_path does not exist.
        ValueError: If the XML is malformed or cannot be parsed.
    """
    xml_path = Path(xml_path)
    if not xml_path.exists():
        raise FileNotFoundError(f"JaCoCo XML report not found: {xml_path}")

    try:
        tree = ET.parse(xml_path)
    except ET.ParseError as e:
        raise ValueError(f"Malformed XML in {xml_path}: {e}") from e

    root = tree.getroot()
    report = CoverageReport()

    for package_elem in root.findall("package"):
        package_name = package_elem.get("name", "")

        # JaCoCo XML has <class> elements (carrying FQ names) and <sourcefile>
        # elements (carrying per-line coverage data) under each <package>.
        # We need to correlate them: build a mapping from source filename to
        # the list of FQ class names declared in that file.
        source_to_classes: dict[str, list[str]] = defaultdict(list)
        for class_elem in package_elem.findall("class"):
            class_fq_path = class_elem.get("name", "")
            source_filename = class_elem.get("sourcefilename", "")
            # JaCoCo stores class names in slash notation (com/example/Foo);
            # convert to the standard Java dot notation (com.example.Foo).
            fq_class_name = class_fq_path.replace("/", ".")
            if source_filename:
                source_to_classes[source_filename].append(fq_class_name)

        # Parse <sourcefile> elements for line-level coverage data
        for sourcefile_elem in package_elem.findall("sourcefile"):
            source_filename = sourcefile_elem.get("name", "")
            fq_class_names = source_to_classes.get(source_filename, [])

            if not fq_class_names:
                continue

            # Collect branch gaps and instruction gaps from <line> elements
            branch_gaps: list[BranchGap] = []
            instruction_gaps: list[InstructionGap] = []

            for line_elem in sourcefile_elem.findall("line"):
                line_nr = int(line_elem.get("nr", "0"))
                mi = int(line_elem.get("mi", "0"))
                ci = int(line_elem.get("ci", "0"))
                mb = int(line_elem.get("mb", "0"))
                cb = int(line_elem.get("cb", "0"))

                # Multiple classes can share a single source file (e.g. inner
                # classes, anonymous classes, or multiple top-level classes in
                # one file). We associate each coverage gap with every class
                # declared in that source file so none are missed.
                for fq_class_name in fq_class_names:
                    if mb > 0:
                        branch_gaps.append(
                            BranchGap(
                                source_file=source_filename,
                                package_name=package_name,
                                fq_class_name=fq_class_name,
                                line_number=line_nr,
                                missed_branches=mb,
                                covered_branches=cb,
                            )
                        )

                    if mi > 0:
                        instruction_gaps.append(
                            InstructionGap(
                                source_file=source_filename,
                                package_name=package_name,
                                fq_class_name=fq_class_name,
                                line_number=line_nr,
                                missed_instructions=mi,
                                covered_instructions=ci,
                            )
                        )

            # Create ClassCoverage for each FQ class name
            for fq_class_name in fq_class_names:
                class_branch_gaps = [
                    g for g in branch_gaps if g.fq_class_name == fq_class_name
                ]
                class_instruction_gaps = [
                    g for g in instruction_gaps if g.fq_class_name == fq_class_name
                ]

                report.classes[fq_class_name] = ClassCoverage(
                    fq_class_name=fq_class_name,
                    package_name=package_name,
                    source_file=source_filename,
                    branch_gaps=class_branch_gaps,
                    instruction_gaps=class_instruction_gaps,
                )

    return report
