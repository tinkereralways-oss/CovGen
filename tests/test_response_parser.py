"""Tests for covgen.llm.response_parser module."""

from __future__ import annotations

import json

import pytest

from covgen.llm.response_parser import (
    extract_json_from_response,
    parse_variations,
    validate_variation,
)


# ---------------------------------------------------------------------------
# extract_json_from_response
# ---------------------------------------------------------------------------


class TestExtractJsonFromResponse:
    """Tests for extract_json_from_response."""

    def test_pure_json_array(self):
        """Parsing a response that is a bare JSON array."""
        payload = [{"a": 1}, {"a": 2}]
        raw = json.dumps(payload)
        result = extract_json_from_response(raw)
        assert result == payload

    def test_markdown_code_block_wrapping(self):
        """JSON wrapped in ```json ... ``` code fences."""
        payload = [{"key": "value"}]
        raw = f"Here are the variations:\n\n```json\n{json.dumps(payload, indent=2)}\n```\n"
        result = extract_json_from_response(raw)
        assert result == payload

    def test_json_embedded_in_text(self):
        """JSON array embedded within surrounding prose."""
        payload = [{"x": 10, "y": 20}]
        raw = (
            "I have analysed the branches and here are the results:\n"
            f"{json.dumps(payload)}\n"
            "Let me know if you need more."
        )
        result = extract_json_from_response(raw)
        assert result == payload

    def test_raises_valueerror_for_no_json(self):
        """Raises ValueError when no JSON array is present."""
        with pytest.raises(ValueError, match="No valid JSON array"):
            extract_json_from_response("There is no JSON here at all.")

    def test_raises_valueerror_for_json_object_only(self):
        """Raises ValueError when the response is a JSON object, not array."""
        with pytest.raises(ValueError, match="No valid JSON array"):
            extract_json_from_response('{"key": "value"}')

    def test_markdown_code_block_without_json_tag(self):
        """Code block using ``` without the json language tag."""
        payload = [{"b": 3}]
        raw = f"```\n{json.dumps(payload)}\n```"
        result = extract_json_from_response(raw)
        assert result == payload


# ---------------------------------------------------------------------------
# validate_variation
# ---------------------------------------------------------------------------


class TestValidateVariation:
    """Tests for validate_variation."""

    SEED = {"name": "Alice", "age": 30, "active": True}

    def test_preserves_rationale_and_target_lines(self):
        """Metadata keys _rationale and _target_lines are kept."""
        variation = {
            "name": "Bob",
            "age": 25,
            "active": False,
            "_rationale": "test null branch",
            "_target_lines": [42, 43],
        }
        result = validate_variation(variation, self.SEED)
        assert result["_rationale"] == "test null branch"
        assert result["_target_lines"] == [42, 43]

    def test_removes_extra_keys_not_in_seed(self):
        """Keys not present in seed_data and not prefixed with _ are dropped."""
        variation = {
            "name": "Charlie",
            "age": 40,
            "active": True,
            "extra_field": "should be removed",
            "another_extra": 999,
        }
        result = validate_variation(variation, self.SEED)
        assert "extra_field" not in result
        assert "another_extra" not in result
        # Seed keys are retained
        assert result["name"] == "Charlie"
        assert result["age"] == 40
        assert result["active"] is True

    def test_preserves_arbitrary_underscore_keys(self):
        """Any key starting with _ is treated as metadata and kept."""
        variation = {"name": "Dana", "_custom_meta": "info"}
        result = validate_variation(variation, self.SEED)
        assert result["_custom_meta"] == "info"

    def test_raises_for_non_dict(self):
        """Raises ValueError if variation is not a dict."""
        with pytest.raises(ValueError, match="must be a dict"):
            validate_variation("not a dict", self.SEED)


# ---------------------------------------------------------------------------
# parse_variations
# ---------------------------------------------------------------------------


class TestParseVariations:
    """Tests for parse_variations full pipeline."""

    SEED = {"x": 1, "y": 2}

    def test_full_pipeline_with_max_variations_limit(self):
        """Pipeline extracts, validates, and limits to max_variations."""
        payload = [
            {"x": 10, "y": 20, "_rationale": "r1", "_target_lines": [1]},
            {"x": 11, "y": 21, "_rationale": "r2", "_target_lines": [2]},
            {"x": 12, "y": 22, "_rationale": "r3", "_target_lines": [3]},
            {"x": 13, "y": 23, "_rationale": "r4", "_target_lines": [4]},
        ]
        raw = json.dumps(payload)
        result = parse_variations(raw, self.SEED, max_variations=2)
        assert len(result) == 2
        assert result[0]["x"] == 10
        assert result[1]["x"] == 11

    def test_full_pipeline_removes_extra_keys(self):
        """Extra keys not in seed are dropped during pipeline."""
        payload = [{"x": 5, "y": 6, "z": 7, "_rationale": "r"}]
        raw = json.dumps(payload)
        result = parse_variations(raw, self.SEED, max_variations=5)
        assert len(result) == 1
        assert "z" not in result[0]
        assert result[0]["_rationale"] == "r"

    def test_skips_non_dict_items(self):
        """Non-dict items in the array are silently skipped."""
        payload = [{"x": 1, "y": 2}, "not a dict", {"x": 3, "y": 4}]
        raw = json.dumps(payload)
        result = parse_variations(raw, self.SEED, max_variations=5)
        assert len(result) == 2
