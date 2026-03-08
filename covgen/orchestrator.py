"""Main pipeline coordinator for CovGen."""

from __future__ import annotations

import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskID

from covgen.config import CovGenConfig
from covgen.seed.loader import load_seeds
from covgen.seed.models import SeedFile
from covgen.jacoco.parser import parse_jacoco_xml
from covgen.jacoco.filters import filter_by_classes, filter_with_gaps_only
from covgen.jacoco.models import CoverageReport
from covgen.mapping.engine import MappingEngine
from covgen.source.extractor import extract_snippets_for_gaps
from covgen.source.resolver import SourceResolver
from covgen.llm.claude_code import invoke_claude_with_retry, ClaudeCodeError
from covgen.llm.prompts import build_branch_prompt, build_instruction_prompt
from covgen.llm.context_manager import (
    prioritize_snippets,
    build_snippet_context,
    should_split_prompt,
)
from covgen.llm.response_parser import parse_variations
from covgen.output.writer import write_variations

logger = logging.getLogger(__name__)
console = Console()


@dataclass
class PipelineStats:
    """Tracks statistics across the pipeline run.

    Thread-safe: all mutations must go through the ``record_*`` methods
    when using concurrent processing.
    """

    seeds_processed: int = 0
    seeds_skipped: int = 0
    seeds_failed: int = 0
    branch_variations: int = 0
    instruction_variations: int = 0
    files_written: list[Path] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def record_processed(self) -> None:
        with self._lock:
            self.seeds_processed += 1

    def record_skipped(self) -> None:
        with self._lock:
            self.seeds_skipped += 1

    def record_failed(self) -> None:
        with self._lock:
            self.seeds_failed += 1

    def record_variations(self, phase: str, count: int, written: list[Path]) -> None:
        with self._lock:
            if phase == "branch":
                self.branch_variations += count
            else:
                self.instruction_variations += count
            self.files_written.extend(written)


class Orchestrator:
    """Coordinates the full CovGen pipeline from seeds to output variations."""

    def __init__(
        self,
        seeds_dir: Path | str,
        jacoco_path: Path | str,
        src_root: Path | str,
        output_dir: Path | str,
        config: CovGenConfig,
        phases: str = "all",
        dry_run: bool = False,
        verbose: bool = False,
        concurrency: int = 1,
    ):
        self.seeds_dir = Path(seeds_dir)
        self.jacoco_path = Path(jacoco_path)
        self.src_root = Path(src_root)
        self.output_dir = Path(output_dir)
        self.config = config
        self.phases = phases  # "all", "branch", "instr"
        self.dry_run = dry_run
        self.verbose = verbose
        self.concurrency = max(1, concurrency)
        self.stats = PipelineStats()

    def run(self) -> PipelineStats:
        """Execute the full pipeline.

        Returns:
            PipelineStats with summary of what was done.
        """
        # 1. Load seeds
        console.print("[bold blue]Loading seeds...[/bold blue]")
        seeds = load_seeds(self.seeds_dir)
        if not seeds:
            console.print("[yellow]No seed files found. Nothing to do.[/yellow]")
            return self.stats
        console.print(f"  Found [green]{len(seeds)}[/green] seed file(s)")

        # 2. Parse JaCoCo XML
        console.print("[bold blue]Parsing JaCoCo report...[/bold blue]")
        report = parse_jacoco_xml(self.jacoco_path)
        total_classes = len(report.classes)
        console.print(f"  Parsed [green]{total_classes}[/green] class(es)")

        # 3. Initialize MappingEngine
        console.print("[bold blue]Building source index...[/bold blue]")
        mapping_engine = MappingEngine(self.src_root, self.config)

        # 4. Process seeds
        console.print("[bold blue]Processing seeds...[/bold blue]")

        if self.concurrency > 1:
            self._process_concurrent(seeds, report, mapping_engine)
        else:
            self._process_sequential(seeds, report, mapping_engine)

        # 5. Print summary
        self._print_summary()

        return self.stats

    def _process_sequential(
        self,
        seeds: list[SeedFile],
        report: CoverageReport,
        mapping_engine: MappingEngine,
    ) -> None:
        """Process seeds sequentially with a progress bar."""
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            console=console,
        ) as progress:
            task_id = progress.add_task("Processing seeds", total=len(seeds))

            for seed in seeds:
                progress.update(
                    task_id,
                    description=f"Processing [cyan]{seed.relative_path}[/cyan]",
                )
                self._process_seed(seed, report, mapping_engine)
                progress.advance(task_id)

    def _process_concurrent(
        self,
        seeds: list[SeedFile],
        report: CoverageReport,
        mapping_engine: MappingEngine,
    ) -> None:
        """Process seeds concurrently with a thread pool."""
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            console=console,
        ) as progress:
            task_id = progress.add_task("Processing seeds", total=len(seeds))

            with ThreadPoolExecutor(max_workers=self.concurrency) as executor:
                futures = {
                    executor.submit(
                        self._process_seed, seed, report, mapping_engine
                    ): seed
                    for seed in seeds
                }

                for future in as_completed(futures):
                    seed = futures[future]
                    try:
                        future.result()
                    except Exception as exc:
                        logger.error(
                            "Unexpected error processing %s: %s",
                            seed.relative_path,
                            exc,
                        )
                    progress.advance(task_id)

    def _process_seed(
        self,
        seed: SeedFile,
        report: CoverageReport,
        mapping_engine: MappingEngine,
    ) -> None:
        """Process a single seed file through both phases."""
        try:
            # a. Map seed to Java classes
            class_names = mapping_engine.resolve_classes(seed)
            if not class_names:
                logger.warning(
                    "No Java classes mapped for seed %s -- skipping",
                    seed.relative_path,
                )
                self.stats.record_skipped()
                return

            if self.verbose:
                console.print(
                    f"  Mapped [cyan]{seed.relative_path}[/cyan] -> "
                    f"{', '.join(class_names)}"
                )

            # b. Filter coverage report for those classes
            filtered = filter_by_classes(report, class_names)
            filtered = filter_with_gaps_only(filtered)

            if not filtered.classes:
                logger.info(
                    "No coverage gaps for seed %s -- skipping",
                    seed.relative_path,
                )
                self.stats.record_skipped()
                return

            # c/d. Run branch phase
            if self.phases in ("all", "branch"):
                branch_gaps = []
                for cls in filtered.classes.values():
                    branch_gaps.extend(cls.branch_gaps)

                if branch_gaps:
                    self._run_phase(
                        seed=seed,
                        gaps=branch_gaps,
                        phase_name="branch",
                        prompt_builder=build_branch_prompt,
                        resolver=mapping_engine.resolver,
                    )

            # e. Run instruction phase
            if self.phases in ("all", "instr"):
                instr_gaps = []
                for cls in filtered.classes.values():
                    instr_gaps.extend(cls.instruction_gaps)

                if instr_gaps:
                    self._run_phase(
                        seed=seed,
                        gaps=instr_gaps,
                        phase_name="instr",
                        prompt_builder=build_instruction_prompt,
                        resolver=mapping_engine.resolver,
                    )

            self.stats.record_processed()

        except Exception as exc:
            logger.error(
                "Failed to process seed %s: %s", seed.relative_path, exc
            )
            self.stats.record_failed()

    def _run_phase(
        self,
        seed: SeedFile,
        gaps: list,
        phase_name: str,
        prompt_builder: Callable,
        resolver: SourceResolver,
    ) -> None:
        """Run a single phase (branch or instruction) for a seed.

        Handles snippet extraction, prompt building, optional splitting,
        LLM invocation, response parsing, and output writing.
        """
        # Extract snippets for gaps
        snippets = extract_snippets_for_gaps(resolver, gaps)

        if not snippets:
            logger.info(
                "No source snippets found for %s phase of %s",
                phase_name,
                seed.relative_path,
            )
            return

        # Prioritize and trim snippets
        snippets = prioritize_snippets(snippets)

        # Check if we need to split across multiple prompts
        gap_ranges = should_split_prompt(len(gaps))

        all_variations: list[dict] = []

        for gap_range in gap_ranges:
            start, end = gap_range
            range_gaps = gaps[start:end]

            # Extract snippets for this subset of gaps
            range_snippets = extract_snippets_for_gaps(resolver, range_gaps)
            if not range_snippets:
                continue

            range_snippets = prioritize_snippets(range_snippets)

            # Convert snippets to dict format for prompt building
            snippet_context = build_snippet_context(range_snippets)

            # Build the prompt
            seed_json = json.dumps(seed.data, indent=2, ensure_ascii=False)
            prompt = prompt_builder(
                seed_json=seed_json,
                source_snippets=snippet_context,
                max_variations=self.config.llm.max_variations,
            )

            if self.dry_run:
                console.print(
                    f"  [yellow][DRY RUN][/yellow] Would invoke LLM for "
                    f"[cyan]{seed.relative_path}[/cyan] "
                    f"({phase_name} phase, gaps {start+1}-{end}, "
                    f"{len(range_snippets)} snippet(s), "
                    f"prompt length: {len(prompt)} chars)"
                )
                continue

            # Invoke Claude
            try:
                if self.verbose:
                    console.print(
                        f"  Invoking LLM for [cyan]{seed.relative_path}[/cyan] "
                        f"({phase_name} phase, gaps {start+1}-{end})"
                    )

                response = invoke_claude_with_retry(
                    prompt=prompt,
                    model=self.config.llm.model,
                    timeout=self.config.llm.timeout,
                )

                # Parse variations from response
                variations = parse_variations(
                    response=response,
                    seed_data=seed.data,
                    max_variations=self.config.llm.max_variations,
                )

                all_variations.extend(variations)

            except ClaudeCodeError as exc:
                logger.warning(
                    "LLM invocation failed for %s (%s phase, gaps %d-%d): %s",
                    seed.relative_path,
                    phase_name,
                    start + 1,
                    end,
                    exc,
                )
            except ValueError as exc:
                logger.warning(
                    "Failed to parse LLM response for %s (%s phase): %s",
                    seed.relative_path,
                    phase_name,
                    exc,
                )

        if self.dry_run:
            return

        # Limit total variations to max_variations
        all_variations = all_variations[: self.config.llm.max_variations]

        if not all_variations:
            logger.info(
                "No variations generated for %s (%s phase)",
                seed.relative_path,
                phase_name,
            )
            return

        # Write output files
        written = write_variations(
            output_dir=self.output_dir,
            seed_relative_path=seed.relative_path,
            variations=all_variations,
            phase=phase_name,
        )

        self.stats.record_variations(phase_name, len(all_variations), written)

        if self.verbose:
            console.print(
                f"  Wrote [green]{len(written)}[/green] {phase_name} "
                f"variation(s) for [cyan]{seed.relative_path}[/cyan]"
            )

    def _print_summary(self) -> None:
        """Print a summary of the pipeline run."""
        console.print()
        console.print("[bold blue]Pipeline Summary[/bold blue]")
        console.print(f"  Seeds processed:        [green]{self.stats.seeds_processed}[/green]")
        console.print(f"  Seeds skipped (no gaps): [yellow]{self.stats.seeds_skipped}[/yellow]")
        console.print(f"  Seeds failed:           [red]{self.stats.seeds_failed}[/red]")
        console.print(
            f"  Branch variations:      [green]{self.stats.branch_variations}[/green]"
        )
        console.print(
            f"  Instruction variations: [green]{self.stats.instruction_variations}[/green]"
        )
        console.print(
            f"  Total files written:    [green]{len(self.stats.files_written)}[/green]"
        )

        if self.dry_run:
            console.print(
                "\n  [yellow][DRY RUN] No LLM calls were made and no files "
                "were written.[/yellow]"
            )
