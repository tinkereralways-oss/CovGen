"""Code snippet extraction for coverage gap analysis."""

from __future__ import annotations

from pathlib import Path

from covgen.source.models import SourceSnippet
from covgen.source.resolver import SourceResolver


def extract_snippet(
    file_path: Path,
    target_line: int,
    context_lines: int = 10,
    fq_class_name: str = "",
) -> SourceSnippet | None:
    """Extract source code around a target line with context.

    Returns None if file doesn't exist or target_line is out of range.
    context_lines is the number of lines before and after target_line to include.
    """
    if not file_path.is_file():
        return None

    try:
        lines = file_path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None

    if target_line < 1 or target_line > len(lines):
        return None

    start = max(1, target_line - context_lines)
    end = min(len(lines), target_line + context_lines)

    # Build numbered code block
    snippet_lines = []
    for i in range(start, end + 1):
        snippet_lines.append(lines[i - 1])

    code = "\n".join(snippet_lines)

    return SourceSnippet(
        fq_class_name=fq_class_name,
        file_path=str(file_path),
        start_line=start,
        end_line=end,
        target_line=target_line,
        code=code,
    )


def _merge_overlapping(
    snippets: list[SourceSnippet], context_lines: int
) -> list[SourceSnippet]:
    """Merge snippets that overlap or are adjacent within the same file.

    Two snippets are considered overlapping if the end of one plus context_lines
    reaches the start of the next.
    """
    if not snippets:
        return []

    # Group by file_path
    by_file: dict[str, list[SourceSnippet]] = {}
    for s in snippets:
        by_file.setdefault(s.file_path, []).append(s)

    merged: list[SourceSnippet] = []

    for file_path, group in by_file.items():
        group.sort(key=lambda s: s.start_line)
        current = group[0]

        for nxt in group[1:]:
            # Overlap if current end reaches into next start
            if nxt.start_line <= current.end_line + context_lines + 1:
                # Merge: extend current to cover both
                new_end = max(current.end_line, nxt.end_line)
                # Re-read the combined code from the file
                try:
                    all_lines = Path(file_path).read_text(encoding="utf-8").splitlines()
                    combined_code = "\n".join(
                        all_lines[current.start_line - 1 : new_end]
                    )
                except (OSError, UnicodeDecodeError):
                    combined_code = current.code + "\n" + nxt.code

                current = SourceSnippet(
                    fq_class_name=current.fq_class_name,
                    file_path=file_path,
                    start_line=current.start_line,
                    end_line=new_end,
                    target_line=current.target_line,  # keep first target
                    code=combined_code,
                    priority=min(current.priority, nxt.priority),
                )
            else:
                merged.append(current)
                current = nxt

        merged.append(current)

    return merged


def extract_snippets_for_gaps(
    resolver: SourceResolver,
    gaps: list,  # BranchGap or InstructionGap objects
    context_lines: int = 10,
    max_snippets: int = 10,
) -> list[SourceSnippet]:
    """Extract source snippets for a list of coverage gaps.

    Uses resolver to find the .java file for each gap's fq_class_name.
    Merges overlapping snippets (if two gaps are within context_lines of each other).
    Returns at most max_snippets snippets, sorted by line number.
    """
    raw_snippets: list[SourceSnippet] = []

    for gap in gaps:
        file_path = resolver.resolve(gap.fq_class_name)
        if file_path is None:
            continue

        snippet = extract_snippet(file_path, gap.line_number, context_lines)
        if snippet is None:
            continue

        snippet = SourceSnippet(
            fq_class_name=gap.fq_class_name,
            file_path=snippet.file_path,
            start_line=snippet.start_line,
            end_line=snippet.end_line,
            target_line=snippet.target_line,
            code=snippet.code,
            priority=-(
                getattr(gap, "missed_branches", 0)
                or getattr(gap, "missed_instructions", 0)
            ),
        )
        raw_snippets.append(snippet)

    # Merge overlapping snippets within the same file
    merged = _merge_overlapping(raw_snippets, context_lines)

    # Sort by file path then line number
    merged.sort(key=lambda s: (s.file_path, s.start_line))

    # Limit to max_snippets
    return merged[:max_snippets]
