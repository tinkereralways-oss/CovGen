"""Parse and validate LLM responses containing JSON test variations."""

from __future__ import annotations

import json
import re


def extract_json_from_response(response: str) -> list[dict]:
    """Extract JSON array from Claude's response text.

    Handles:
    - Pure JSON array response
    - JSON wrapped in markdown code blocks (```json ... ```)
    - JSON embedded in explanatory text

    Returns list of variation dicts.
    Raises ValueError if no valid JSON array found.
    """
    # Strip whitespace
    text = response.strip()

    # Attempt 1: Try parsing the entire response as JSON
    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            return parsed
    except json.JSONDecodeError:
        pass

    # Attempt 2: Extract from markdown code blocks
    code_block_pattern = re.compile(
        r"```(?:json)?\s*\n(.*?)\n\s*```", re.DOTALL
    )
    for match in code_block_pattern.finditer(text):
        block = match.group(1).strip()
        try:
            parsed = json.loads(block)
            if isinstance(parsed, list):
                return parsed
        except json.JSONDecodeError:
            continue

    # Attempt 3: Find a JSON array embedded in the text
    # Look for the outermost [ ... ] pair
    bracket_start = text.find("[")
    if bracket_start != -1:
        # Find the matching closing bracket
        depth = 0
        for i in range(bracket_start, len(text)):
            if text[i] == "[":
                depth += 1
            elif text[i] == "]":
                depth -= 1
                if depth == 0:
                    candidate = text[bracket_start : i + 1]
                    try:
                        parsed = json.loads(candidate)
                        if isinstance(parsed, list):
                            return parsed
                    except json.JSONDecodeError:
                        break

    raise ValueError("No valid JSON array found in response")


def validate_variation(variation: dict, seed_data: dict) -> dict:
    """Validate and clean a single variation.

    - Ensures it's a dict
    - Preserves _rationale and _target_lines metadata
    - Removes any keys not present in seed_data (except metadata keys starting with _)

    Returns cleaned variation dict.
    """
    if not isinstance(variation, dict):
        raise ValueError(f"Variation must be a dict, got {type(variation).__name__}")

    seed_keys = set(seed_data.keys())
    cleaned: dict = {}

    for key, value in variation.items():
        # Keep metadata keys (prefixed with _)
        if key.startswith("_"):
            cleaned[key] = value
        # Keep keys that exist in the seed
        elif key in seed_keys:
            cleaned[key] = value
        # Silently drop keys not in the seed

    return cleaned


def parse_variations(
    response: str, seed_data: dict, max_variations: int = 5
) -> list[dict]:
    """Full pipeline: extract JSON, validate each variation, limit count.

    Args:
        response: Raw text response from the LLM.
        seed_data: The original seed JSON as a dict, used for validation.
        max_variations: Maximum number of variations to return.

    Returns:
        List of cleaned variation dicts, at most max_variations.

    Raises:
        ValueError: If no valid JSON array can be extracted.
    """
    raw_variations = extract_json_from_response(response)

    validated: list[dict] = []
    for item in raw_variations:
        if not isinstance(item, dict):
            continue
        try:
            cleaned = validate_variation(item, seed_data)
            validated.append(cleaned)
        except ValueError:
            continue

        if len(validated) >= max_variations:
            break

    return validated
