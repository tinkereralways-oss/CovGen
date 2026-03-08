"""Data models for seed test data files.

This module defines the data models for seed test data files used by CovGen.
Seeds follow a folder convention::

    seeds/{transport}/{resource}/{operation}/{file}.json   (REST)
    seeds/{transport}/{topic}/{file}.json                  (Kafka)

Key classes:

- **EndpointTarget** captures the parsed path components (transport, resource,
  operation) and derives the HTTP method, URL path, or Kafka topic from them.
- **SeedFile** pairs the parsed endpoint metadata with the actual JSON content
  loaded from the seed file on disk.

The module-level ``_PREFIX_TO_METHOD`` dict maps operation prefixes (e.g.
``create``, ``get``, ``update``, ``delete``, ``patch``) to HTTP methods. If no
known prefix matches the operation name, POST is used as the fallback method.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# Maps operation prefix to HTTP method.
_PREFIX_TO_METHOD: dict[str, str] = {
    "create": "POST",
    "add": "POST",
    "get": "GET",
    "list": "GET",
    "find": "GET",
    "search": "GET",
    "update": "PUT",
    "edit": "PUT",
    "modify": "PUT",
    "delete": "DELETE",
    "remove": "DELETE",
    "patch": "PATCH",
}

_FALLBACK_METHOD = "POST"


def _derive_http_method(operation: str) -> str:
    """Derive the HTTP method from an operation name like 'create-order'.

    The first segment before the first hyphen is used as the lookup key.
    Falls back to POST if no known prefix matches.
    """
    prefix = operation.split("-", 1)[0].lower()
    return _PREFIX_TO_METHOD.get(prefix, _FALLBACK_METHOD)


@dataclass
class EndpointTarget:
    """Describes the API endpoint or Kafka topic a seed file targets."""

    transport: str  # "rest" or "kafka"
    resource: str   # e.g. "orders" (REST) or topic name (Kafka)
    operation: str  # e.g. "create-order" (REST) or "" (Kafka)

    # -- REST helpers ----------------------------------------------------------

    @property
    def http_method(self) -> str | None:
        """Return the HTTP method for REST targets, ``None`` for Kafka."""
        if self.transport != "rest":
            return None
        return _derive_http_method(self.operation)

    @property
    def path(self) -> str | None:
        """Return the URL path for REST targets, e.g. ``/orders``."""
        if self.transport != "rest":
            return None
        return f"/{self.resource}"

    # -- Kafka helpers ---------------------------------------------------------

    @property
    def topic(self) -> str | None:
        """Return the Kafka topic name, or ``None`` for REST targets."""
        if self.transport != "kafka":
            return None
        return self.resource


@dataclass
class SeedFile:
    """A single seed JSON file together with its parsed metadata."""

    file_path: Path       # absolute path to the JSON file
    relative_path: Path   # path relative to the seeds directory
    target: EndpointTarget
    data: dict            # parsed JSON content
    name: str             # filename without extension
