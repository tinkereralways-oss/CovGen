"""Tests for CovGen configuration loading."""

from __future__ import annotations

from pathlib import Path

import pytest

from covgen.config import CovGenConfig, LLMConfig, MappingConfig, load_config


# ---------------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------------


class TestLoadConfigDefaults:
    def test_none_returns_defaults(self):
        cfg = load_config(None)
        assert isinstance(cfg, CovGenConfig)
        assert cfg.mapping.dependency_depth == 2
        assert cfg.mapping.exclude_packages == []
        assert cfg.mapping.include_packages == []
        assert cfg.seed_overrides == []
        assert cfg.llm.model is None
        assert cfg.llm.max_variations == 5
        assert cfg.llm.timeout == 120

    def test_nonexistent_file_returns_defaults(self, tmp_path):
        cfg = load_config(tmp_path / "does-not-exist.yaml")
        assert isinstance(cfg, CovGenConfig)
        assert cfg.mapping.dependency_depth == 2


# ---------------------------------------------------------------------------
# Valid YAML
# ---------------------------------------------------------------------------


class TestLoadConfigValid:
    def test_full_config(self, tmp_path):
        config_file = tmp_path / "covgen.yaml"
        config_file.write_text(
            """\
mapping:
  dependency_depth: 3
  exclude_packages:
    - com.example.generated
  include_packages:
    - com.example.orders
seeds:
  overrides:
    - seed_pattern: "rest/orders/**"
      classes:
        - com.example.orders.OrderController
llm:
  model: gpt-4
  max_variations: 10
  timeout: 60
"""
        )
        cfg = load_config(config_file)
        assert cfg.mapping.dependency_depth == 3
        assert cfg.mapping.exclude_packages == ["com.example.generated"]
        assert cfg.mapping.include_packages == ["com.example.orders"]
        assert len(cfg.seed_overrides) == 1
        assert cfg.seed_overrides[0].seed_pattern == "rest/orders/**"
        assert cfg.seed_overrides[0].classes == ["com.example.orders.OrderController"]
        assert cfg.llm.model == "gpt-4"
        assert cfg.llm.max_variations == 10
        assert cfg.llm.timeout == 60

    def test_partial_config_uses_defaults(self, tmp_path):
        config_file = tmp_path / "partial.yaml"
        config_file.write_text(
            """\
mapping:
  dependency_depth: 4
"""
        )
        cfg = load_config(config_file)
        assert cfg.mapping.dependency_depth == 4
        assert cfg.mapping.exclude_packages == []
        assert cfg.llm.max_variations == 5

    def test_empty_yaml_returns_defaults(self, tmp_path):
        config_file = tmp_path / "empty.yaml"
        config_file.write_text("")
        cfg = load_config(config_file)
        assert isinstance(cfg, CovGenConfig)
        assert cfg.mapping.dependency_depth == 2

    def test_llm_model_null(self, tmp_path):
        config_file = tmp_path / "null_model.yaml"
        config_file.write_text(
            """\
llm:
  model: null
"""
        )
        cfg = load_config(config_file)
        assert cfg.llm.model is None


# ---------------------------------------------------------------------------
# Invalid types raise ValueError
# ---------------------------------------------------------------------------


class TestLoadConfigInvalidTypes:
    def test_non_mapping_root_raises(self, tmp_path):
        config_file = tmp_path / "bad.yaml"
        config_file.write_text("- item1\n- item2\n")
        with pytest.raises(ValueError, match="YAML mapping"):
            load_config(config_file)

    def test_mapping_not_dict_raises(self, tmp_path):
        config_file = tmp_path / "bad_mapping.yaml"
        config_file.write_text("mapping: not-a-dict\n")
        with pytest.raises(ValueError, match="'mapping' must be a mapping"):
            load_config(config_file)

    def test_dependency_depth_not_int_raises(self, tmp_path):
        config_file = tmp_path / "bad_depth.yaml"
        config_file.write_text("mapping:\n  dependency_depth: deep\n")
        with pytest.raises(ValueError, match="dependency_depth.*integer"):
            load_config(config_file)

    def test_exclude_packages_not_list_raises(self, tmp_path):
        config_file = tmp_path / "bad_exclude.yaml"
        config_file.write_text("mapping:\n  exclude_packages: single-string\n")
        with pytest.raises(ValueError, match="exclude_packages.*list"):
            load_config(config_file)

    def test_llm_not_dict_raises(self, tmp_path):
        config_file = tmp_path / "bad_llm.yaml"
        config_file.write_text("llm: just-a-string\n")
        with pytest.raises(ValueError, match="'llm' must be a mapping"):
            load_config(config_file)

    def test_llm_model_not_string_raises(self, tmp_path):
        config_file = tmp_path / "bad_model.yaml"
        config_file.write_text("llm:\n  model: 123\n")
        with pytest.raises(ValueError, match="llm.model.*string"):
            load_config(config_file)

    def test_llm_max_variations_not_int_raises(self, tmp_path):
        config_file = tmp_path / "bad_var.yaml"
        config_file.write_text("llm:\n  max_variations: many\n")
        with pytest.raises(ValueError, match="max_variations.*integer"):
            load_config(config_file)

    def test_seeds_overrides_not_list_raises(self, tmp_path):
        config_file = tmp_path / "bad_overrides.yaml"
        config_file.write_text("seeds:\n  overrides: not-a-list\n")
        with pytest.raises(ValueError, match="seeds.overrides.*list"):
            load_config(config_file)

    def test_seed_override_missing_pattern_raises(self, tmp_path):
        config_file = tmp_path / "bad_override_entry.yaml"
        config_file.write_text(
            "seeds:\n  overrides:\n    - classes:\n        - com.Foo\n"
        )
        with pytest.raises(ValueError, match="seed_pattern.*required"):
            load_config(config_file)
