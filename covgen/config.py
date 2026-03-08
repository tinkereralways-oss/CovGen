from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import yaml

@dataclass
class MappingConfig:
    dependency_depth: int = 2
    exclude_packages: list[str] = field(default_factory=list)
    include_packages: list[str] = field(default_factory=list)

@dataclass
class SeedOverride:
    seed_pattern: str       # glob pattern matching seed relative path
    classes: list[str]      # FQ class names to map to

@dataclass
class LLMConfig:
    model: str | None = None
    max_variations: int = 5
    timeout: int = 120

@dataclass
class CovGenConfig:
    mapping: MappingConfig = field(default_factory=MappingConfig)
    seed_overrides: list[SeedOverride] = field(default_factory=list)
    llm: LLMConfig = field(default_factory=LLMConfig)

def load_config(config_path: Path | None) -> CovGenConfig:
    """Load config from YAML file. Returns default config if path is None or file doesn't exist."""
    if config_path is None or not config_path.exists():
        return CovGenConfig()

    with open(config_path, "r") as f:
        raw: dict[str, Any] | None = yaml.safe_load(f)

    if raw is None:
        return CovGenConfig()

    if not isinstance(raw, dict):
        raise ValueError(f"Config file must contain a YAML mapping, got {type(raw).__name__}")

    # Parse mapping section
    mapping = MappingConfig()
    if "mapping" in raw:
        m = raw["mapping"]
        if not isinstance(m, dict):
            raise ValueError("'mapping' must be a mapping")
        if "dependency_depth" in m:
            if not isinstance(m["dependency_depth"], int):
                raise ValueError("'mapping.dependency_depth' must be an integer")
            mapping.dependency_depth = m["dependency_depth"]
        if "exclude_packages" in m:
            if not isinstance(m["exclude_packages"], list):
                raise ValueError("'mapping.exclude_packages' must be a list")
            mapping.exclude_packages = m["exclude_packages"]
        if "include_packages" in m:
            if not isinstance(m["include_packages"], list):
                raise ValueError("'mapping.include_packages' must be a list")
            mapping.include_packages = m["include_packages"]

    # Parse seed overrides section
    seed_overrides: list[SeedOverride] = []
    seeds_section = raw.get("seeds", {})
    if seeds_section and isinstance(seeds_section, dict):
        overrides_list = seeds_section.get("overrides", [])
        if not isinstance(overrides_list, list):
            raise ValueError("'seeds.overrides' must be a list")
        for i, entry in enumerate(overrides_list):
            if not isinstance(entry, dict):
                raise ValueError(f"'seeds.overrides[{i}]' must be a mapping")
            if "seed_pattern" not in entry:
                raise ValueError(f"'seeds.overrides[{i}].seed_pattern' is required")
            if "classes" not in entry:
                raise ValueError(f"'seeds.overrides[{i}].classes' is required")
            if not isinstance(entry["classes"], list):
                raise ValueError(f"'seeds.overrides[{i}].classes' must be a list")
            seed_overrides.append(
                SeedOverride(
                    seed_pattern=str(entry["seed_pattern"]),
                    classes=entry["classes"],
                )
            )

    # Parse LLM section
    llm = LLMConfig()
    if "llm" in raw:
        ll = raw["llm"]
        if not isinstance(ll, dict):
            raise ValueError("'llm' must be a mapping")
        if "model" in ll:
            val = ll["model"]
            if val is not None and not isinstance(val, str):
                raise ValueError("'llm.model' must be a string or null")
            llm.model = val
        if "max_variations" in ll:
            if not isinstance(ll["max_variations"], int):
                raise ValueError("'llm.max_variations' must be an integer")
            llm.max_variations = ll["max_variations"]
        if "timeout" in ll:
            if not isinstance(ll["timeout"], int):
                raise ValueError("'llm.timeout' must be an integer")
            llm.timeout = ll["timeout"]

    return CovGenConfig(
        mapping=mapping,
        seed_overrides=seed_overrides,
        llm=llm,
    )
