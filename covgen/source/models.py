"""Data models for source code extraction.

SourceSnippet represents a window of Java source code centered around an
uncovered line (a coverage gap).  Instances are produced by the extractor
(``covgen.source.extractor``) and consumed by the LLM prompt builder
(``covgen.llm.prompts``) to give the model the surrounding context it needs
to generate meaningful test-data variations.

Key fields
----------
- ``code`` -- the raw source text (no line numbers prepended).
  ``start_line`` / ``end_line`` define the inclusive line range within the
  file, and ``target_line`` is the specific gap line the snippet is built
  around.
- ``priority`` -- controls ordering when snippets must be trimmed to fit
  within prompt size limits.  **Lower values = higher importance.**
  A priority of 0 denotes the entry-point class (controller / listener);
  negative values are used to sort by missed-branch/instruction count so
  that the most impactful gaps surface first.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SourceSnippet:
    """A window of Java source code around an uncovered line.

    Produced by the extractor and consumed by the LLM prompt builder.
    See the module docstring for field semantics.
    """

    fq_class_name: str
    file_path: str
    start_line: int
    end_line: int
    target_line: int
    code: str
    priority: int = 0  # lower = higher priority (0 = entry-point class)
