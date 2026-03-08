# CovGen

Coverage-driven test data generator for Java/Spring Boot microservices. Analyzes JaCoCo XML reports, maps seed JSON test data to Java source code, and generates targeted test data variations to improve branch and instruction coverage.

## Quick Reference

- **Language:** Python 3.10+
- **Package manager:** pip (setuptools)
- **CLI framework:** click
- **Entry point:** `covgen/cli.py` → `covgen` command
- **Install:** `pip install -e ".[dev]"`

## Commands

```bash
covgen analyze -s <seeds> -j <jacoco.xml> -S <src>        # Show coverage gaps
covgen map -s <seeds> -S <src>                             # Debug seed-to-class mapping
covgen generate -s <seeds> -j <jacoco.xml> -S <src> -o <out>  # Generate variations
```

## Running Tests

```bash
pytest tests/ -v              # Run all 181 tests
pytest tests/ -v -x           # Stop on first failure
pytest tests/test_mapping.py  # Run single test file
```

All tests use fixtures from `tests/fixtures/` (sample JaCoCo XML, seed JSON files, Java source files). No external services or network access required for tests.

## Project Structure

```
covgen/
├── cli.py              # Click CLI with 3 commands: analyze, map, generate
├── config.py            # YAML config loader (CovGenConfig, MappingConfig, LLMConfig)
├── orchestrator.py      # Main pipeline: load → map → extract → prompt → parse → write
├── seed/
│   ├── models.py        # EndpointTarget, SeedFile dataclasses
│   └── loader.py        # Walks seed directory, parses folder convention
├── jacoco/
│   ├── models.py        # CoverageReport, BranchGap, InstructionGap, ClassCoverage
│   ├── parser.py        # Parses JaCoCo XML via ElementTree
│   └── filters.py       # filter_by_classes(), filter_with_gaps_only()
├── source/
│   ├── models.py        # SourceSnippet dataclass
│   ├── resolver.py      # SourceResolver: FQ class name → .java file path
│   └── extractor.py     # Extracts code snippets around uncovered lines
├── mapping/
│   ├── engine.py        # MappingEngine: orchestrates 3 strategies
│   ├── convention.py    # Heuristic class name matching from folder paths
│   └── annotation_scan.py  # Regex for @RequestMapping, @KafkaListener, etc.
├── llm/
│   ├── claude_code.py   # invoke_claude() — subprocess wrapper for `claude` CLI
│   ├── prompts.py       # Branch + instruction phase prompt templates
│   ├── context_manager.py  # Snippet prioritization + prompt splitting
│   └── response_parser.py  # JSON extraction from LLM output
└── output/
    └── writer.py        # Writes variation files mirroring seed folder structure
```

## Architecture Patterns

### Seed Folder Convention
```
seeds/rest/{resource}/{operation}/{file}.json   → REST endpoint
seeds/kafka/{topic}/{file}.json                 → Kafka topic
```
Operation prefixes map to HTTP methods: create→POST, get→GET, update→PUT, delete→DELETE, patch→PATCH.

### Seed-to-Class Mapping (priority order)
1. **Config overrides** — explicit YAML `seeds.overrides` entries
2. **Annotation scan** — regex for `@PostMapping`, `@GetMapping`, `@KafkaListener`, etc.
3. **Convention** — derive class name fragments from folder path, fuzzy match

### LLM Integration
Uses `claude` CLI as subprocess. Prompts are passed via stdin (not CLI args) to avoid OS `ARG_MAX` limits on large prompts. No direct API access. The `llm/claude_code.py` module handles invocation and retry. Prompt splitting happens when gap count exceeds 10 per prompt. The `Orchestrator` uses thread-safe `PipelineStats` with locking for concurrent seed processing.

### Two-Phase Generation
- **Branch phase:** Variations to flip branch outcomes (null checks, boundaries, enum values)
- **Instruction phase:** Variations to reach unreached code blocks (error paths, validation bypasses)

## Code Style

- Type hints on all function signatures
- Dataclasses for models (no Pydantic)
- `from __future__ import annotations` in all modules
- Logging via `logging.getLogger(__name__)`
- Rich console for user-facing output in CLI

## Key Dependencies

- `click` — CLI framework
- `pyyaml` — Config file parsing
- `rich` — Terminal output (tables, progress bars)
- `pytest` + `pytest-mock` — Testing

## Configuration

Optional `covgen.yaml` file. See `config.example.yaml` for structure. Key sections:
- `mapping.dependency_depth` — reserved for future dependency tracing (parsed but not yet implemented)
- `mapping.exclude_packages` — packages to ignore (e.g., `org.springframework`)
- `seeds.overrides` — explicit seed-to-class mappings
- `llm.max_variations` — max variations per seed/phase (default: 5)
- `llm.timeout` — Claude CLI timeout in seconds (default: 120)
