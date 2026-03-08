"""Loader that walks a seeds directory and produces ``SeedFile`` objects.

This module walks a seed directory tree and produces :class:`SeedFile` objects
for every JSON file it discovers. It enforces the folder convention:

- **REST** seeds require 4+ path levels:
  ``{transport}/{resource}/{operation}/{file}.json``
- **Kafka** seeds require 3+ path levels:
  ``{transport}/{topic}/{file}.json``

JSON files found at insufficient depth raise a :exc:`ValueError` with guidance
on the expected directory structure. All discovered files are sorted by their
relative path to ensure deterministic processing order across runs.
"""

from __future__ import annotations

import json
from pathlib import Path

from .models import EndpointTarget, SeedFile


def load_seeds(seeds_dir: Path) -> list[SeedFile]:
    """Walk *seeds_dir*, parse the folder structure, and load JSON files.

    Directory layout::

        seeds/{transport}/{resource}/{operation}/{file}.json   (REST)
        seeds/{transport}/{topic}/{file}.json                  (Kafka)

    Returns a list of :class:`SeedFile` objects sorted by their
    ``relative_path``.

    Raises
    ------
    FileNotFoundError
        If *seeds_dir* does not exist.
    ValueError
        If a JSON file is located at an invalid depth in the tree
        (fewer than 2 levels for Kafka, fewer than 3 for REST).
    """
    seeds_dir = Path(seeds_dir)
    if not seeds_dir.exists():
        raise FileNotFoundError(f"Seeds directory does not exist: {seeds_dir}")

    seed_files: list[SeedFile] = []

    for json_path in seeds_dir.rglob("*.json"):
        if not json_path.is_file():
            continue

        relative = json_path.relative_to(seeds_dir)
        parts = relative.parts  # e.g. ("rest", "orders", "create-order", "base.json")

        if len(parts) < 2:
            raise ValueError(
                f"Invalid seed path '{relative}': expected at least "
                f"{{transport}}/{{resource}}/{{file}}.json"
            )

        transport = parts[0].lower()

        if transport == "kafka":
            # kafka/{topic}/{file}.json — minimum 3 parts (transport, topic, file)
            if len(parts) < 3:
                raise ValueError(
                    f"Invalid Kafka seed path '{relative}': expected "
                    f"kafka/{{topic}}/{{file}}.json"
                )
            resource = parts[1]
            operation = ""
        else:
            # rest/{resource}/{operation}/{file}.json — minimum 4 parts
            if len(parts) < 4:
                raise ValueError(
                    f"Invalid REST seed path '{relative}': expected "
                    f"{{transport}}/{{resource}}/{{operation}}/{{file}}.json"
                )
            resource = parts[1]
            operation = parts[2]

        target = EndpointTarget(
            transport=transport,
            resource=resource,
            operation=operation,
        )

        with open(json_path, "r", encoding="utf-8") as fh:
            data: dict = json.load(fh)

        seed_files.append(
            SeedFile(
                file_path=json_path.resolve(),
                relative_path=relative,
                target=target,
                data=data,
                name=json_path.stem,
            )
        )

    seed_files.sort(key=lambda sf: sf.relative_path)
    return seed_files
