"""Manages prompt size by prioritizing and trimming source snippets."""

from __future__ import annotations

from covgen.source.models import SourceSnippet


def prioritize_snippets(
    snippets: list[SourceSnippet],
    max_snippets: int = 10,
    max_lines_per_snippet: int = 50,
) -> list[SourceSnippet]:
    """Prioritize and trim snippets to fit within prompt size limits.

    Priority: lower priority number = higher priority.
    Trims snippets that exceed max_lines_per_snippet by keeping lines
    centered around the target_line.
    Returns at most max_snippets.
    """
    # Sort by priority (lower = higher priority)
    sorted_snippets = sorted(snippets, key=lambda s: s.priority)

    # Trim to max_snippets
    selected = sorted_snippets[:max_snippets]

    # Trim individual snippets that are too long
    trimmed: list[SourceSnippet] = []
    for snippet in selected:
        lines = snippet.code.splitlines()
        if len(lines) <= max_lines_per_snippet:
            trimmed.append(snippet)
            continue

        # Center the window around the target line within the snippet
        target_offset = snippet.target_line - snippet.start_line
        half_window = max_lines_per_snippet // 2

        trim_start = max(0, target_offset - half_window)
        trim_end = trim_start + max_lines_per_snippet

        # Adjust if we go past the end
        if trim_end > len(lines):
            trim_end = len(lines)
            trim_start = max(0, trim_end - max_lines_per_snippet)

        new_code = "\n".join(lines[trim_start:trim_end])
        new_start_line = snippet.start_line + trim_start
        new_end_line = snippet.start_line + trim_end - 1

        trimmed.append(
            SourceSnippet(
                fq_class_name=snippet.fq_class_name,
                file_path=snippet.file_path,
                start_line=new_start_line,
                end_line=new_end_line,
                target_line=snippet.target_line,
                code=new_code,
                priority=snippet.priority,
            )
        )

    return trimmed


def build_snippet_context(snippets: list[SourceSnippet]) -> list[dict]:
    """Convert snippets to dict format for prompt building.

    Returns list of dicts with keys: class_name, file_path, start_line,
    end_line, target_line, code.
    """
    return [
        {
            "class_name": s.fq_class_name,
            "file_path": s.file_path,
            "start_line": s.start_line,
            "end_line": s.end_line,
            "target_line": s.target_line,
            "code": s.code,
        }
        for s in snippets
    ]


def should_split_prompt(
    total_gaps: int, max_gaps_per_prompt: int = 10
) -> list[list]:
    """Determine if gaps should be split across multiple prompts.

    Returns list of gap index ranges (each range is a [start, end] pair,
    where end is exclusive).
    """
    if total_gaps <= max_gaps_per_prompt:
        return [[0, total_gaps]]

    ranges: list[list] = []
    start = 0
    while start < total_gaps:
        end = min(start + max_gaps_per_prompt, total_gaps)
        ranges.append([start, end])
        start = end

    return ranges
