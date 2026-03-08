"""Tests for output/writer.py."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from covgen.output.writer import write_variations


class TestWriteVariationsBasic:
    """Core write_variations behaviour."""

    def test_empty_variations_returns_empty_list(self, tmp_path: Path):
        result = write_variations(
            output_dir=tmp_path,
            seed_relative_path=Path("rest/orders/create-order/happy-path.json"),
            variations=[],
            phase="branch",
        )
        assert result == []

    def test_creates_parent_directories(self, tmp_path: Path):
        output_dir = tmp_path / "deep" / "nested" / "output"
        variations = [{"key": "value"}]
        write_variations(
            output_dir=output_dir,
            seed_relative_path=Path("rest/orders/create-order/happy-path.json"),
            variations=variations,
            phase="branch",
        )
        target_dir = output_dir / "rest" / "orders" / "create-order"
        assert target_dir.is_dir()

    def test_single_variation_creates_file(self, tmp_path: Path):
        variations = [{"orderId": "ORD-999"}]
        written = write_variations(
            output_dir=tmp_path,
            seed_relative_path=Path("rest/orders/create-order/happy-path.json"),
            variations=variations,
            phase="branch",
        )
        assert len(written) == 1
        assert written[0].exists()

    def test_written_file_contains_valid_json(self, tmp_path: Path):
        data = {"orderId": "ORD-999", "items": [1, 2, 3]}
        written = write_variations(
            output_dir=tmp_path,
            seed_relative_path=Path("rest/orders/create-order/happy-path.json"),
            variations=[data],
            phase="branch",
        )
        content = written[0].read_text(encoding="utf-8")
        parsed = json.loads(content)
        assert parsed == data


class TestOutputNamingConvention:
    """Verify the {seed_name}_{phase}_var_{NNN}.json naming pattern."""

    def test_branch_phase_naming(self, tmp_path: Path):
        written = write_variations(
            output_dir=tmp_path,
            seed_relative_path=Path("rest/orders/create-order/happy-path.json"),
            variations=[{"a": 1}],
            phase="branch",
        )
        assert written[0].name == "happy-path_branch_var_001.json"

    def test_instr_phase_naming(self, tmp_path: Path):
        written = write_variations(
            output_dir=tmp_path,
            seed_relative_path=Path("rest/orders/create-order/happy-path.json"),
            variations=[{"a": 1}],
            phase="instr",
        )
        assert written[0].name == "happy-path_instr_var_001.json"

    def test_directory_mirrors_seed_path(self, tmp_path: Path):
        written = write_variations(
            output_dir=tmp_path,
            seed_relative_path=Path("rest/orders/create-order/happy-path.json"),
            variations=[{"a": 1}],
            phase="branch",
        )
        expected_dir = tmp_path / "rest" / "orders" / "create-order"
        assert written[0].parent == expected_dir


class TestMultipleVariations:
    """Sequential numbering for multiple variations."""

    def test_sequential_numbering(self, tmp_path: Path):
        variations = [{"v": i} for i in range(3)]
        written = write_variations(
            output_dir=tmp_path,
            seed_relative_path=Path("rest/orders/create-order/happy-path.json"),
            variations=variations,
            phase="branch",
        )
        assert len(written) == 3
        assert written[0].name == "happy-path_branch_var_001.json"
        assert written[1].name == "happy-path_branch_var_002.json"
        assert written[2].name == "happy-path_branch_var_003.json"

    def test_each_file_has_correct_content(self, tmp_path: Path):
        variations = [{"index": i} for i in range(3)]
        written = write_variations(
            output_dir=tmp_path,
            seed_relative_path=Path("rest/orders/create-order/happy-path.json"),
            variations=variations,
            phase="branch",
        )
        for i, path in enumerate(written):
            parsed = json.loads(path.read_text(encoding="utf-8"))
            assert parsed == {"index": i}

    def test_returns_all_written_paths(self, tmp_path: Path):
        variations = [{"v": i} for i in range(5)]
        written = write_variations(
            output_dir=tmp_path,
            seed_relative_path=Path("rest/orders/create-order/happy-path.json"),
            variations=variations,
            phase="instr",
        )
        assert len(written) == 5
        for path in written:
            assert path.exists()
