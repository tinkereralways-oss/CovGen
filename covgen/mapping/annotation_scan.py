"""Annotation scanning: regex-based detection of Spring Boot REST and Kafka annotations."""

from __future__ import annotations

import re
from pathlib import Path

# ---------------------------------------------------------------------------
# REST annotation patterns
# ---------------------------------------------------------------------------

# Matches @GetMapping("/path"), @PostMapping("/path"), etc.
_SHORTCUT_MAPPING_RE = re.compile(
    r"@(Get|Post|Put|Delete|Patch)Mapping\s*\(\s*"
    r"(?:value\s*=\s*)?"           # optional value=
    r'"([^"]*)"',                  # capture the path string
    re.MULTILINE,
)

# Matches @RequestMapping(value="/path", method=RequestMethod.POST)
_REQUEST_MAPPING_RE = re.compile(
    r"@RequestMapping\s*\([^)]*"
    r'value\s*=\s*"([^"]*)"'      # capture value
    r"[^)]*"
    r"method\s*=\s*RequestMethod\.(\w+)"  # capture method
    r"[^)]*\)",
    re.MULTILINE | re.DOTALL,
)

# Alternate order: method before value
_REQUEST_MAPPING_ALT_RE = re.compile(
    r"@RequestMapping\s*\([^)]*"
    r"method\s*=\s*RequestMethod\.(\w+)"  # capture method first
    r"[^)]*"
    r'value\s*=\s*"([^"]*)"'             # capture value second
    r"[^)]*\)",
    re.MULTILINE | re.DOTALL,
)

# Class-level @RequestMapping("/prefix")
_CLASS_MAPPING_RE = re.compile(
    r"@RequestMapping\s*\(\s*"
    r"(?:value\s*=\s*)?"
    r'"([^"]*)"'
    r"\s*\)",
    re.MULTILINE,
)

_METHOD_MAP = {
    "Get": "GET",
    "Post": "POST",
    "Put": "PUT",
    "Delete": "DELETE",
    "Patch": "PATCH",
}

# ---------------------------------------------------------------------------
# Kafka annotation patterns
# ---------------------------------------------------------------------------

# Single topic: @KafkaListener(topics = "order-placed")
_KAFKA_SINGLE_RE = re.compile(
    r'@KafkaListener\s*\([^)]*topics\s*=\s*"([^"]*)"',
    re.MULTILINE | re.DOTALL,
)

# Multiple topics: @KafkaListener(topics = {"topic1", "topic2"})
_KAFKA_MULTI_RE = re.compile(
    r"@KafkaListener\s*\([^)]*topics\s*=\s*\{([^}]*)\}",
    re.MULTILINE | re.DOTALL,
)

_QUOTED_STRING_RE = re.compile(r'"([^"]*)"')


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def scan_for_rest_mapping(java_source: str, path: str = "") -> list[tuple[str, str]]:
    """Scan Java source for REST annotations.

    Returns list of (http_method, url_path) tuples.

    Looks for:
    - ``@RequestMapping(value="/...", method=RequestMethod.POST)``
    - ``@GetMapping("/...")``, ``@PostMapping("/...")``, etc.
    """
    results: list[tuple[str, str]] = []

    # Detect class-level prefix
    prefix = ""
    class_match = _CLASS_MAPPING_RE.search(java_source)
    if class_match:
        prefix = class_match.group(1).rstrip("/")

    # Shortcut mappings (@GetMapping, @PostMapping, ...)
    for m in _SHORTCUT_MAPPING_RE.finditer(java_source):
        method = _METHOD_MAP.get(m.group(1), m.group(1).upper())
        url = prefix + m.group(2)
        results.append((method, url))

    # @RequestMapping with explicit method (value first)
    for m in _REQUEST_MAPPING_RE.finditer(java_source):
        url = prefix + m.group(1)
        method = m.group(2).upper()
        results.append((method, url))

    # @RequestMapping with explicit method (method first)
    for m in _REQUEST_MAPPING_ALT_RE.finditer(java_source):
        method = m.group(1).upper()
        url = prefix + m.group(2)
        results.append((method, url))

    return results


def scan_for_kafka_listener(java_source: str) -> list[str]:
    """Scan Java source for ``@KafkaListener`` annotations.

    Returns list of topic names.

    Looks for::

        @KafkaListener(topics = "topic-name")
        @KafkaListener(topics = {"topic1", "topic2"})
    """
    topics: list[str] = []

    # Multi-topic form first (so we don't double-match)
    for m in _KAFKA_MULTI_RE.finditer(java_source):
        inner = m.group(1)
        for qm in _QUOTED_STRING_RE.finditer(inner):
            topics.append(qm.group(1))

    # Single-topic form — skip if already captured via multi
    for m in _KAFKA_SINGLE_RE.finditer(java_source):
        topic = m.group(1)
        if topic not in topics:
            topics.append(topic)

    return topics


def _fq_class_from_path(java_file: Path, src_root: Path) -> str:
    """Derive a fully-qualified class name from a Java file path.

    Strips ``src/main/java/`` prefix if present, converts separators to dots,
    and removes the ``.java`` extension.
    """
    rel = java_file.relative_to(src_root)
    parts = list(rel.parts)

    # Strip src/main/java prefix
    try:
        idx = parts.index("src")
        if (idx + 2 < len(parts)
                and parts[idx + 1] == "main"
                and parts[idx + 2] == "java"):
            parts = parts[idx + 3:]
    except ValueError:
        pass

    fq = ".".join(parts)
    if fq.endswith(".java"):
        fq = fq[:-5]
    return fq


def find_classes_for_endpoint(
    src_root: Path, transport: str, target: str
) -> list[str]:
    """Scan all Java files under *src_root* for annotations matching the endpoint.

    For REST: *target* is the URL path (e.g. ``"/orders"``).
    For Kafka: *target* is the topic name (e.g. ``"order-placed"``).

    Returns list of FQ class names (derived from file path).
    """
    if not src_root.is_dir():
        return []

    matched: list[str] = []

    for java_file in src_root.rglob("*.java"):
        try:
            source = java_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        if transport == "rest":
            mappings = scan_for_rest_mapping(source, str(java_file))
            # Check if any mapping's URL path matches the target
            normalised_target = target.rstrip("/")
            for _method, url in mappings:
                normalised_url = url.rstrip("/")
                if normalised_url == normalised_target:
                    matched.append(_fq_class_from_path(java_file, src_root))
                    break

        elif transport == "kafka":
            topics = scan_for_kafka_listener(source)
            if target in topics:
                matched.append(_fq_class_from_path(java_file, src_root))

    return matched
