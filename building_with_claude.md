# Building CovGen with Claude Code

This document captures the process and conversation flow of building CovGen — a coverage-driven test data generator — in a single Claude Code session.

## The Starting Point

I provided Claude Code with a detailed implementation plan for CovGen: a Python CLI tool that analyzes JaCoCo XML coverage reports, maps seed JSON test data to Java source code, and uses Claude Code sub-agents to generate targeted test data variations that improve branch and instruction coverage.

The plan included:
- Full architecture and module breakdown
- 5 sprints with parallelization strategy
- Sub-agent roles (Architect, Senior Engineer, Peer Reviewer, Tester)
- CLI interface design
- Detailed module specifications

## How the Build Proceeded

### Phase 1: Environment Check & Scaffolding

Claude Code first checked:
- Whether a `covgen/` directory already existed (it didn't — fresh start)
- Python version available (`Python 3.12.7`)

Then created the full directory structure in one command:
```
covgen/
├── covgen/{seed,jacoco,source,mapping,llm,output}/
├── tests/fixtures/{sample_seeds/..., sample_source/...}/
```

Followed by foundational files:
- `pyproject.toml` — package configuration with `click`, `pyyaml`, `rich` dependencies and `covgen` CLI entry point
- All `__init__.py` files for every package
- `source/models.py` — the `SourceSnippet` dataclass (needed early by multiple modules)

### Phase 2: Sprint 1 — Foundation (Parallel)

Claude Code launched **3 sub-agents in parallel**, each building an independent module:

| Agent | Task | Output |
|-------|------|--------|
| Agent 1 | Seed loader + models | `seed/models.py` (EndpointTarget, SeedFile), `seed/loader.py` (directory walker) |
| Agent 2 | JaCoCo parser + models + filters | `jacoco/models.py` (CoverageReport, BranchGap, InstructionGap), `jacoco/parser.py` (XML parser), `jacoco/filters.py` |
| Agent 3 | Config module | `config.py` (YAML loader with validation), `config.example.yaml` |

After the agents completed, Claude Code read all 6 generated files to review them, then created the CLI entry point (`cli.py`) which depends on all three modules.

**Key design decisions made by the agents:**
- `EndpointTarget` derives HTTP methods from operation prefixes (create→POST, get→GET, etc.)
- Kafka seeds use a 2-level structure (`kafka/{topic}/{file}.json`) vs REST's 3-level (`rest/{resource}/{operation}/{file}.json`)
- JaCoCo parser correlates `<class>` elements (for FQ names) with `<sourcefile>` elements (for line data) within each `<package>`
- Config loader returns sensible defaults when no config file exists

### Phase 3: Sprint 1 Tests + Sprint 2 (Parallel)

Claude Code launched **3 more sub-agents in parallel**:

| Agent | Task | Output |
|-------|------|--------|
| Agent 1 | Test fixtures | `sample_jacoco.xml`, 3 seed JSON files, 3 Java source files with realistic Spring Boot annotations |
| Agent 2 | Sprint 1 unit tests | `test_seed_loader.py` (30 tests), `test_jacoco_parser.py` (19 tests), `test_config.py` (15 tests) |
| Agent 3 | Sprint 2 mapping modules | `source/resolver.py`, `mapping/convention.py`, `mapping/annotation_scan.py`, `mapping/engine.py` |

**First test run: 64 tests, all passing.**

But first there was a build issue — the `pyproject.toml` had an incorrect `build-backend` value (`setuptools.backends._legacy:_Backend`). Claude Code caught the error from `pip install -e .` and fixed it to `setuptools.build_meta`.

### Phase 4: Sprint 3 LLM Engine + Sprint 2 Tests (Parallel)

Two more parallel agents:

| Agent | Task | Output |
|-------|------|--------|
| Agent 1 | LLM engine (5 modules) | `source/extractor.py`, `llm/claude_code.py`, `llm/prompts.py`, `llm/context_manager.py`, `llm/response_parser.py` |
| Agent 2 | Sprint 2 tests | `test_source_resolver.py` (12 tests), `test_mapping.py` (25 tests) |

**Second test run: 101 tests, all passing.**

The LLM engine agent built:
- A subprocess wrapper that invokes `claude` CLI (prompt via stdin) with retry logic
- Prompt templates for branch coverage (flip branch outcomes) and instruction coverage (reach unreached blocks)
- A context manager that prioritizes snippets by priority score and splits large gap sets across multiple prompts
- A response parser that handles pure JSON, markdown code blocks, and embedded JSON arrays

### Phase 5: Sprint 4 Pipeline + Sprint 3 Tests (Parallel)

| Agent | Task | Output |
|-------|------|--------|
| Agent 1 | Orchestrator + output writer | `orchestrator.py` (full pipeline with concurrency), `output/writer.py` (mirror folder structure) |
| Agent 2 | Sprint 3 tests | `test_llm_engine.py` (18 tests), `test_response_parser.py` (13 tests) |

**Third test run: 132 tests, all passing.** (Later expanded to 181 after architect review.)

### Phase 6: Bug Fix & CLI Verification

Claude Code spotted an inconsistency: the CLI `--phases` option accepted `"instruction"` but the orchestrator checked for `"instr"`. Fixed to use `"instr"` consistently.

Then verified all three CLI commands against the fixture data:

```bash
$ covgen --version
covgen, version 0.1.0

$ covgen analyze --seeds ./tests/fixtures/sample_seeds --jacoco ./tests/fixtures/sample_jacoco.xml --src ./tests/fixtures/sample_source -v
# Showed coverage gaps table: 3 classes, 10 branch gaps, 15 instruction gaps

$ covgen map --seeds ./tests/fixtures/sample_seeds --src ./tests/fixtures/sample_source
# Showed seed-to-class mapping: REST seeds mapped to OrderController + OrderService

$ covgen generate --seeds ... --jacoco ... --src ... --output /tmp/covgen-test-output --dry-run -v
# Showed what LLM calls would be made without actually invoking Claude
```

### Final Test Run

```
132 passed in 0.06s
```

After a senior architect review, 5 critical bugs were fixed and 49 additional tests were added, bringing the total to **181 tests**.

## What Made This Efficient

### Aggressive Parallelization

Claude Code launched independent modules as parallel sub-agents whenever possible. The dependency graph was respected — for example, `mapping/engine.py` (which imports from `convention.py` and `annotation_scan.py`) was built after its dependencies, but `source/resolver.py` and `mapping/convention.py` were built simultaneously since they're independent.

Typical parallel batches:
- Sprint 1: 3 agents (seed, jacoco, config) in parallel
- Sprints 1+2 overlap: tests for Sprint 1 + implementation of Sprint 2 + fixture creation all in parallel
- Sprints 2+3 overlap: tests for Sprint 2 + implementation of Sprint 3 in parallel
- Sprints 3+4 overlap: tests for Sprint 3 + implementation of Sprint 4 in parallel

### Read-Before-Proceeding Pattern

After each batch of sub-agents completed, Claude Code read all generated files before proceeding. This caught integration issues early (like the `--phases` inconsistency).

### Test-Driven Confidence

Each sprint's tests were written by a dedicated agent that first read the implementation files to understand exact interfaces. This meant tests accurately reflected the actual code, not just the plan spec.

## Final Project Stats

| Metric | Count |
|--------|-------|
| Python modules | 18 |
| Test files | 7 |
| Total tests | 181 (132 initial + 49 post-review) |
| Test fixtures | 7 (XML + JSON + Java) |
| CLI commands | 3 (analyze, map, generate) |
| Lines of production code | ~1,200 |
| Lines of test code | ~1,000 |

## Lessons Learned

1. **A detailed plan pays off.** The implementation plan included exact function signatures, data models, and module dependencies. This let sub-agents work independently without ambiguity.

2. **Parallel sub-agents dramatically speed up builds.** What would be sequential sprint work became overlapping parallel batches.

3. **Fixture-first testing works well.** Creating realistic test fixtures (JaCoCo XML, Java source files, seed JSON) early meant all subsequent test agents had real data to work with.

4. **The CLI is the integration test.** Running `covgen analyze`, `covgen map`, and `covgen generate --dry-run` against fixture data validated the full pipeline without needing LLM calls.

5. **Small inconsistencies happen.** The `--phases` choice mismatch between CLI and orchestrator was a classic integration bug. Review after agent work catches these.
