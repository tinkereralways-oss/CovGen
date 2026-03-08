"""CLI entry point for CovGen."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from covgen.config import load_config
from covgen.jacoco.filters import filter_with_gaps_only
from covgen.jacoco.parser import parse_jacoco_xml
from covgen.seed.loader import load_seeds

console = Console()


def _configure_logging(verbose: bool) -> None:
    """Configure logging based on verbosity."""
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(levelname)s: %(name)s: %(message)s",
    )


def _check_claude_cli() -> bool:
    """Check if claude CLI is available."""
    import shutil

    return shutil.which("claude") is not None


@click.group()
@click.version_option(package_name="covgen")
def cli() -> None:
    """CovGen: Coverage-driven test data generator."""


@cli.command()
@click.option("--seeds", "-s", required=True, type=click.Path(exists=True), help="Seed data directory")
@click.option("--jacoco", "-j", required=True, type=click.Path(exists=True), help="Path to jacoco.xml")
@click.option("--src", "-S", required=True, type=click.Path(exists=True), help="Java source root")
@click.option("--config", "-c", default=None, type=click.Path(), help="Config YAML")
@click.option("--verbose", "-v", is_flag=True, help="Increase verbosity")
def analyze(seeds: str, jacoco: str, src: str, config: str | None, verbose: bool) -> None:
    """Analyze coverage gaps without generating variations."""
    _configure_logging(verbose)
    cfg = load_config(Path(config) if config else None)
    seed_files = load_seeds(Path(seeds))
    report = parse_jacoco_xml(Path(jacoco))
    report = filter_with_gaps_only(report)

    console.print(f"\n[bold]Seeds loaded:[/bold] {len(seed_files)}")
    console.print(f"[bold]Classes with gaps:[/bold] {len(report.classes)}\n")

    table = Table(title="Coverage Gaps Summary")
    table.add_column("Class", style="cyan")
    table.add_column("Branch Gaps", justify="right", style="yellow")
    table.add_column("Instruction Gaps", justify="right", style="red")

    for name in report.all_class_names():
        cls = report.classes[name]
        table.add_row(name, str(len(cls.branch_gaps)), str(len(cls.instruction_gaps)))

    console.print(table)

    if verbose:
        for name in report.all_class_names():
            cls = report.classes[name]
            if cls.branch_gaps:
                console.print(f"\n[yellow]Branch gaps in {name}:[/yellow]")
                for gap in cls.branch_gaps:
                    console.print(f"  Line {gap.line_number}: {gap.missed_branches} missed / {gap.covered_branches} covered")
            if cls.instruction_gaps:
                console.print(f"\n[red]Instruction gaps in {name}:[/red]")
                for gap in cls.instruction_gaps[:10]:
                    console.print(f"  Line {gap.line_number}: {gap.missed_instructions} missed / {gap.covered_instructions} covered")
                if len(cls.instruction_gaps) > 10:
                    console.print(f"  ... and {len(cls.instruction_gaps) - 10} more")


@cli.command()
@click.option("--seeds", "-s", required=True, type=click.Path(exists=True), help="Seed data directory")
@click.option("--src", "-S", required=True, type=click.Path(exists=True), help="Java source root")
@click.option("--config", "-c", default=None, type=click.Path(), help="Config YAML")
@click.option("--verbose", "-v", is_flag=True, help="Increase verbosity")
def map(seeds: str, src: str, config: str | None, verbose: bool) -> None:
    """Show seed-to-class mapping (debug command)."""
    _configure_logging(verbose)
    from covgen.mapping.engine import MappingEngine

    cfg = load_config(Path(config) if config else None)
    seed_files = load_seeds(Path(seeds))
    engine = MappingEngine(src_root=Path(src), config=cfg)

    table = Table(title="Seed-to-Class Mapping")
    table.add_column("Seed File", style="cyan")
    table.add_column("Transport", style="green")
    table.add_column("Target", style="yellow")
    table.add_column("Mapped Classes", style="magenta")

    for seed in seed_files:
        classes = engine.resolve_classes(seed)
        target = seed.target.path or seed.target.topic or "?"
        table.add_row(
            str(seed.relative_path),
            seed.target.transport,
            target,
            "\n".join(classes) if classes else "[dim]none found[/dim]",
        )

    console.print(table)


@cli.command()
@click.option("--seeds", "-s", required=True, type=click.Path(exists=True), help="Seed data directory")
@click.option("--jacoco", "-j", required=True, type=click.Path(exists=True), help="Path to jacoco.xml")
@click.option("--src", "-S", required=True, type=click.Path(exists=True), help="Java source root")
@click.option("--output", "-o", default="./output", type=click.Path(), help="Output directory")
@click.option("--config", "-c", default=None, type=click.Path(), help="Config YAML")
@click.option("--model", "-m", default=None, type=str, help="Claude model ID")
@click.option("--max-variations", default=5, type=int, help="Max variations per seed/phase")
@click.option("--phases", default="all", type=click.Choice(["branch", "instr", "all"]), help="Which phases to run")
@click.option("--dry-run", is_flag=True, help="Show plan without LLM calls")
@click.option("--verbose", "-v", is_flag=True, help="Increase verbosity")
@click.option("--concurrency", default=1, type=int, help="Parallel seed processing")
def generate(
    seeds: str,
    jacoco: str,
    src: str,
    output: str,
    config: str | None,
    model: str | None,
    max_variations: int,
    phases: str,
    dry_run: bool,
    verbose: bool,
    concurrency: int,
) -> None:
    """Generate test data variations to improve coverage."""
    _configure_logging(verbose)
    if not dry_run and not _check_claude_cli():
        console.print("[red]Error:[/red] 'claude' CLI not found. Install with: npm install -g @anthropic-ai/claude-code")
        sys.exit(1)

    from covgen.orchestrator import Orchestrator

    cfg = load_config(Path(config) if config else None)
    if model:
        cfg.llm.model = model
    cfg.llm.max_variations = max_variations

    orchestrator = Orchestrator(
        seeds_dir=Path(seeds),
        jacoco_path=Path(jacoco),
        src_root=Path(src),
        output_dir=Path(output),
        config=cfg,
        phases=phases,
        dry_run=dry_run,
        verbose=verbose,
        concurrency=concurrency,
    )
    orchestrator.run()
