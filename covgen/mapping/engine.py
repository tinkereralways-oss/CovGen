"""Main mapping engine: orchestrates seed-to-class mapping using multiple strategies."""

from __future__ import annotations

import fnmatch
from pathlib import Path

from covgen.config import CovGenConfig
from covgen.mapping.annotation_scan import find_classes_for_endpoint
from covgen.mapping.convention import match_by_convention
from covgen.seed.models import SeedFile
from covgen.source.resolver import SourceResolver


class MappingEngine:
    """Orchestrates seed-to-class mapping using multiple strategies."""

    def __init__(self, src_root: Path, config: CovGenConfig):
        self.src_root = src_root
        self.config = config
        self.resolver = SourceResolver(src_root)

    def resolve_classes(self, seed_file: SeedFile) -> list[str]:
        """Resolve a seed file to its related Java classes.

        Priority order:

        1. **Config overrides** -- exact match via YAML ``seed_overrides``.
           If a matching override is found its classes are returned immediately.
        2. **Annotation scan** -- regex search for ``@PostMapping``,
           ``@KafkaListener``, etc.  across all Java sources.
        3. **Convention** -- heuristic matching from folder / resource names.

        Returns a deduplicated list of fully-qualified class names.
        """
        # 1. Config overrides
        override_classes = self._check_overrides(seed_file)
        if override_classes:
            return override_classes

        seen: set[str] = set()
        result: list[str] = []

        def _add(names: list[str]) -> None:
            for n in names:
                if n not in seen:
                    seen.add(n)
                    result.append(n)

        # 2. Annotation scan
        target = seed_file.target
        if target.transport == "rest" and target.path:
            _add(find_classes_for_endpoint(self.src_root, "rest", target.path))
        elif target.transport == "kafka" and target.topic:
            _add(find_classes_for_endpoint(self.src_root, "kafka", target.topic))

        # 3. Convention-based matching
        _add(match_by_convention(seed_file, self.resolver.all_class_names))

        # Apply package filters from config
        result = self._apply_filters(result)

        return result

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _check_overrides(self, seed_file: SeedFile) -> list[str]:
        """Return classes from config overrides if the seed matches a pattern."""
        rel_path = str(seed_file.relative_path)
        for override in self.config.seed_overrides:
            if fnmatch.fnmatch(rel_path, override.seed_pattern):
                return list(override.classes)
        return []

    def _apply_filters(self, class_names: list[str]) -> list[str]:
        """Filter class names based on include/exclude package settings."""
        mapping_cfg = self.config.mapping

        filtered = class_names

        # If include_packages is specified, only keep classes in those packages
        if mapping_cfg.include_packages:
            filtered = [
                c for c in filtered
                if any(c.startswith(pkg) for pkg in mapping_cfg.include_packages)
            ]

        # Exclude matching packages
        if mapping_cfg.exclude_packages:
            filtered = [
                c for c in filtered
                if not any(c.startswith(pkg) for pkg in mapping_cfg.exclude_packages)
            ]

        return filtered
