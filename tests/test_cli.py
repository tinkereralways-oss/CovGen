"""Tests for cli.py using click.testing.CliRunner."""

from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

from covgen.cli import cli

FIXTURES_DIR = Path(__file__).parent / "fixtures"
SAMPLE_SEEDS = str(FIXTURES_DIR / "sample_seeds")
SAMPLE_JACOCO = str(FIXTURES_DIR / "sample_jacoco.xml")
SAMPLE_SOURCE = str(FIXTURES_DIR / "sample_source")


@pytest.fixture
def runner():
    return CliRunner()


# ---------------------------------------------------------------------------
# Version
# ---------------------------------------------------------------------------


class TestVersion:
    def test_version_output(self, runner):
        result = runner.invoke(cli, ["--version"])
        assert result.exit_code == 0
        assert "version" in result.output.lower() or "0." in result.output


# ---------------------------------------------------------------------------
# analyze command
# ---------------------------------------------------------------------------


class TestAnalyzeCommand:
    def test_analyze_with_fixture_data(self, runner):
        result = runner.invoke(
            cli,
            ["analyze", "-s", SAMPLE_SEEDS, "-j", SAMPLE_JACOCO, "-S", SAMPLE_SOURCE],
        )
        assert result.exit_code == 0
        assert "Seeds loaded" in result.output
        assert "Coverage Gaps" in result.output

    def test_analyze_nonexistent_seeds_path_fails(self, runner):
        result = runner.invoke(
            cli,
            [
                "analyze",
                "-s", "/nonexistent/path/to/seeds",
                "-j", SAMPLE_JACOCO,
                "-S", SAMPLE_SOURCE,
            ],
        )
        assert result.exit_code != 0


# ---------------------------------------------------------------------------
# map command
# ---------------------------------------------------------------------------


class TestMapCommand:
    def test_map_with_fixture_data(self, runner):
        result = runner.invoke(
            cli,
            ["map", "-s", SAMPLE_SEEDS, "-S", SAMPLE_SOURCE],
        )
        assert result.exit_code == 0
        assert "Seed-to-Class Mapping" in result.output


# ---------------------------------------------------------------------------
# generate command
# ---------------------------------------------------------------------------


class TestGenerateCommand:
    def test_generate_dry_run_with_fixture_data(self, runner, tmp_path):
        result = runner.invoke(
            cli,
            [
                "generate",
                "-s", SAMPLE_SEEDS,
                "-j", SAMPLE_JACOCO,
                "-S", SAMPLE_SOURCE,
                "-o", str(tmp_path / "output"),
                "--dry-run",
            ],
        )
        assert result.exit_code == 0
        assert "DRY RUN" in result.output or "Pipeline Summary" in result.output
