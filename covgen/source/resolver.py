"""Source file resolver: maps fully-qualified class names to Java source paths.

SourceResolver builds a one-time index of every ``.java`` file found under a
given source root directory, mapping fully-qualified (FQ) class names to their
on-disk file paths.

It handles the standard Maven ``src/main/java/`` prefix automatically: when a
file's relative path contains that conventional prefix, the FQ name is derived
from the portion *after* it (e.g.
``src/main/java/com/example/Order.java`` -> ``com.example.Order``).  If the
prefix is absent the full relative path is used instead.
"""

from __future__ import annotations

from pathlib import Path


class SourceResolver:
    """Resolves fully-qualified class names to Java source file paths."""

    def __init__(self, src_root: Path):
        self.src_root = src_root
        self._index: dict[str, Path] = {}
        self._build_index()

    def _build_index(self) -> None:
        """Walk src_root and index all .java files by their potential FQ class name.

        For each ``.java`` file the resolver derives the fully-qualified name by
        converting path separators to dots and stripping the ``.java`` extension.

        If the path contains the conventional ``src/main/java/`` prefix the FQ
        name is derived from the portion *after* that prefix.  Otherwise the
        path relative to ``src_root`` is used directly.

        Example::

            src/main/java/com/example/orders/OrderController.java
              -> com.example.orders.OrderController
        """
        if not self.src_root.is_dir():
            return

        java_marker = Path("src") / "main" / "java"
        java_marker_str = str(java_marker) + "/"  # normalised with trailing /

        for java_file in self.src_root.rglob("*.java"):
            rel = java_file.relative_to(self.src_root)
            rel_str = str(rel)

            # Strip src/main/java/ prefix if present
            if rel_str.startswith(java_marker_str) or rel_str.startswith(
                java_marker_str.replace("/", str(Path("/")))):
                # Use portion after src/main/java/
                parts = rel.parts
                try:
                    idx = list(parts).index("src")
                    # Verify the next two parts are "main" and "java"
                    if (idx + 2 < len(parts)
                            and parts[idx + 1] == "main"
                            and parts[idx + 2] == "java"):
                        parts = parts[idx + 3:]
                    # else fall through to using full relative path parts
                except ValueError:
                    pass
            else:
                parts = rel.parts

            # Convert path parts to FQ class name
            # e.g. ("com", "example", "Order.java") -> "com.example.Order"
            if not parts:
                continue

            fq_name = ".".join(parts)
            if fq_name.endswith(".java"):
                fq_name = fq_name[:-5]

            self._index[fq_name] = java_file

    def resolve(self, fq_class_name: str) -> Path | None:
        """Return the Path to the .java file for the given FQ class name, or None."""
        return self._index.get(fq_class_name)

    @property
    def all_class_names(self) -> list[str]:
        """Return a list of all indexed fully-qualified class names."""
        return list(self._index.keys())
