"""Output file writer for generated test variations."""

from __future__ import annotations

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def write_variations(
    output_dir: Path,
    seed_relative_path: Path,  # e.g. rest/orders/create-order/happy-path.json
    variations: list[dict],
    phase: str,  # "branch" or "instr"
) -> list[Path]:
    """Write variation files mirroring the seed folder structure.

    Output naming: {seed_name}_{phase}_var_{NNN}.json
    e.g., happy-path_branch_var_001.json

    Creates directories as needed.
    Returns list of written file paths.
    """
    if not variations:
        return []

    output_dir = Path(output_dir)

    # Mirror the seed's directory structure under output_dir
    # seed_relative_path = rest/orders/create-order/happy-path.json
    # target_dir = output_dir/rest/orders/create-order/
    seed_name = seed_relative_path.stem  # e.g. "happy-path"
    target_dir = output_dir / seed_relative_path.parent

    target_dir.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []

    for idx, variation in enumerate(variations, start=1):
        filename = f"{seed_name}_{phase}_var_{idx:03d}.json"
        file_path = target_dir / filename

        try:
            with open(file_path, "w", encoding="utf-8") as fh:
                json.dump(variation, fh, indent=2, ensure_ascii=False)
                fh.write("\n")  # trailing newline
            written.append(file_path)
            logger.debug("Wrote variation: %s", file_path)
        except OSError as e:
            logger.error("Failed to write %s: %s", file_path, e)

    logger.info(
        "Wrote %d %s variations for %s", len(written), phase, seed_relative_path
    )
    return written
