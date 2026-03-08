"""Heuristic convention-based mapping from seed files to Java class names."""

from __future__ import annotations

import re

from covgen.seed.models import SeedFile


def _to_pascal(text: str) -> str:
    """Convert a kebab-case or snake_case string to PascalCase.

    Examples::

        "order-placed" -> "OrderPlaced"
        "create_order" -> "CreateOrder"
        "orders"       -> "Orders"
    """
    return "".join(
        segment.capitalize() for segment in re.split(r"[-_]", text) if segment
    )


def derive_class_fragments(seed_file: SeedFile) -> list[str]:
    """Derive likely class name fragments from a seed file's path.

    For REST: resource "orders" -> ["Order", "Orders", "OrderController", "OrderService"]
    For Kafka: topic "order-placed" -> ["OrderPlaced", "OrderPlacedListener",
                                         "OrderPlacedHandler", "OrderPlacedConsumer"]
    """
    target = seed_file.target
    fragments: list[str] = []

    if target.transport == "rest":
        resource = target.resource  # e.g. "orders"
        pascal = _to_pascal(resource)

        # Singular form: strip trailing 's' if present
        singular = pascal.rstrip("s") if pascal.endswith("s") and len(pascal) > 1 else pascal

        fragments.append(singular)             # "Order"
        fragments.append(pascal)               # "Orders"
        fragments.append(f"{singular}Controller")  # "OrderController"
        fragments.append(f"{singular}Service")     # "OrderService"

        # Also consider the operation if available
        if target.operation:
            op_pascal = _to_pascal(target.operation)
            if op_pascal not in fragments:
                fragments.append(op_pascal)

    elif target.transport == "kafka":
        topic = target.resource  # e.g. "order-placed"
        pascal = _to_pascal(topic)

        fragments.append(pascal)                    # "OrderPlaced"
        fragments.append(f"{pascal}Listener")       # "OrderPlacedListener"
        fragments.append(f"{pascal}Handler")        # "OrderPlacedHandler"
        fragments.append(f"{pascal}Consumer")       # "OrderPlacedConsumer"

    return fragments


def match_by_convention(
    seed_file: SeedFile, all_class_names: list[str]
) -> list[str]:
    """Return FQ class names that match derived fragments.

    Uses case-insensitive substring matching: a class name matches if any
    derived fragment appears as a substring (ignoring case) of the simple
    class name (the part after the last dot).
    """
    fragments = derive_class_fragments(seed_file)
    if not fragments:
        return []

    # Pre-lower the fragments for case-insensitive comparison
    lower_fragments = [f.lower() for f in fragments]

    matched: list[str] = []
    for fq_name in all_class_names:
        simple = fq_name.rsplit(".", 1)[-1].lower()
        for frag in lower_fragments:
            if frag in simple:
                matched.append(fq_name)
                break

    return matched
