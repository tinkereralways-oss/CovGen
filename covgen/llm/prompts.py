"""Prompt templates for LLM-driven test data generation."""

from __future__ import annotations

BRANCH_PHASE_TEMPLATE = """\
You are a test-data engineer. Your goal is to generate JSON input variations \
that maximise **branch coverage** for a Java application under test.

## Seed JSON (current test input)

```json
{seed_json}
```

## Source Code with Missed Branches

The following source snippets contain lines with **missed branches** \
(marked with ">>> MISSED BRANCH"). Your variations should cause the \
program to take the branches that are currently NOT taken.

{source_blocks}

## Instructions

1. Analyse each missed branch and determine what input values would flip \
the branch outcome (e.g., turn a false condition into true or vice-versa).
2. Generate up to {max_variations} JSON variations of the seed.
3. Each variation MUST be a valid JSON object with the same schema as the seed.
4. Add two metadata fields to each variation:
   - `"_rationale"`: a brief explanation of which branch this variation targets
   - `"_target_lines"`: a list of line numbers this variation aims to cover

## Output Format

Return ONLY a JSON array of variation objects. No explanatory text outside the array.

```json
[
  {{
    ... seed fields with modified values ...,
    "_rationale": "Targets the null-check branch at line 42",
    "_target_lines": [42]
  }}
]
```
"""

INSTRUCTION_PHASE_TEMPLATE = """\
You are a test-data engineer. Your goal is to generate JSON input variations \
that maximise **instruction coverage** for a Java application under test.

## Seed JSON (current test input)

```json
{seed_json}
```

## Source Code with Unreached Instructions

The following source snippets contain lines with **missed instructions** \
(marked with ">>> MISSED"). These lines are never executed by the current \
test input. Your variations should cause execution to reach these blocks.

{source_blocks}

## Instructions

1. Analyse the unreached code blocks and determine what input values would \
cause the program to execute those instructions.
2. Generate up to {max_variations} JSON variations of the seed.
3. Each variation MUST be a valid JSON object with the same schema as the seed.
4. Add two metadata fields to each variation:
   - `"_rationale"`: a brief explanation of which code block this variation targets
   - `"_target_lines"`: a list of line numbers this variation aims to cover

## Output Format

Return ONLY a JSON array of variation objects. No explanatory text outside the array.

```json
[
  {{
    ... seed fields with modified values ...,
    "_rationale": "Causes execution to enter the discount-calculation block at line 87",
    "_target_lines": [87, 88, 89]
  }}
]
```
"""


def _format_source_blocks(
    source_snippets: list[dict], marker: str = ">>> MISSED BRANCH"
) -> str:
    """Format source snippet dicts into labelled code blocks for the prompt."""
    blocks: list[str] = []
    for snippet in source_snippets:
        class_name = snippet.get("class_name", "Unknown")
        start = snippet.get("start_line", 0)
        target = snippet.get("target_line", 0)
        code_lines = snippet.get("code", "").splitlines()

        numbered_lines: list[str] = []
        for i, line in enumerate(code_lines):
            line_num = start + i
            prefix = f"{marker} " if line_num == target else "           "
            numbered_lines.append(f"{prefix}{line_num:>4d} | {line}")

        header = f"### {class_name} (lines {snippet.get('start_line')}-{snippet.get('end_line')})"
        blocks.append(f"{header}\n```java\n" + "\n".join(numbered_lines) + "\n```")

    return "\n\n".join(blocks)


def build_branch_prompt(
    seed_json: str,
    source_snippets: list[dict],
    max_variations: int,
) -> str:
    """Build prompt for branch coverage phase.

    Args:
        seed_json: The seed test input as a JSON string.
        source_snippets: List of snippet dicts with keys: class_name, file_path,
            start_line, end_line, target_line, code.
        max_variations: Maximum number of variations to request.

    Returns:
        The formatted prompt string.
    """
    source_blocks = _format_source_blocks(
        source_snippets, marker=">>> MISSED BRANCH"
    )
    return BRANCH_PHASE_TEMPLATE.format(
        seed_json=seed_json,
        source_blocks=source_blocks,
        max_variations=max_variations,
    )


def build_instruction_prompt(
    seed_json: str,
    source_snippets: list[dict],
    max_variations: int,
) -> str:
    """Build prompt for instruction coverage phase.

    Args:
        seed_json: The seed test input as a JSON string.
        source_snippets: List of snippet dicts with keys: class_name, file_path,
            start_line, end_line, target_line, code.
        max_variations: Maximum number of variations to request.

    Returns:
        The formatted prompt string.
    """
    source_blocks = _format_source_blocks(
        source_snippets, marker=">>> MISSED"
    )
    return INSTRUCTION_PHASE_TEMPLATE.format(
        seed_json=seed_json,
        source_blocks=source_blocks,
        max_variations=max_variations,
    )
