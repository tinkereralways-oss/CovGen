# CovGen: Implementation Plan

## Architecture

```
+----------------------------------------------------------------+
|                     CLI (click)                                 |
|  covgen generate --seeds ./seeds --jacoco ./jacoco.xml --src . |
+---------------------------+------------------------------------+
                            |
                            v
+------------------------------------------------------------------+
|                      Orchestrator                                 |
|  For each seed file -> mapping -> Phase 1 (branch) -> Phase 2    |
|  (instruction) -> write output                                   |
+---+----------+--------------+--------------+---------------------+
    |          |              |              |
    v          v              v              v
 Seed       JaCoCo        Source         Output
 Loader     Parser        Resolver       Writer
    |          |              |
    +----------+--------------+
               |
               v
        Mapping Engine
    (convention + annotation
     scan + call tracing)
               |
               v
        LLM Engine (Claude Code sub-agents)
    (prompt builder + context mgr +
     response parser)
```

## Decisions

| Decision | Choice |
|---|---|
| Language | Python |
| LLM Engine | Claude Code runtime (sub-agents via `claude` CLI) — no direct API access |
| UX | CLI tool (`covgen`), designed to be run from within Claude Code |
| Mode | Generate-only (no test execution feedback loop) |
| Seed data | Single JSON payloads; folder/filename indicates target endpoint/topic |
| JaCoCo format | XML (`jacoco.xml`) |
| Output | Mirrors input folder structure with variation files |

## Project Structure

```
covgen/
├── pyproject.toml
├── covgen/
│   ├── __init__.py
│   ├── cli.py                  # click CLI entry point
│   ├── config.py               # YAML config loader + validation
│   ├── orchestrator.py         # Main pipeline coordinator
│   ├── seed/
│   │   ├── loader.py           # Walk seed dir, parse paths, load JSON
│   │   └── models.py           # SeedFile, EndpointTarget dataclasses
│   ├── jacoco/
│   │   ├── parser.py           # Parse jacoco.xml via ElementTree
│   │   ├── models.py           # CoverageReport, BranchGap, InstructionGap
│   │   └── filters.py          # Filter coverage by class list
│   ├── source/
│   │   ├── resolver.py         # FQ class name -> .java file path
│   │   ├── extractor.py        # Extract code snippets around uncovered lines
│   │   └── models.py           # SourceSnippet dataclass
│   ├── mapping/
│   │   ├── engine.py           # Orchestrate seed -> endpoint -> Java classes
│   │   ├── convention.py       # Heuristic mapping from folder paths
│   │   └── annotation_scan.py  # Regex scan for @RequestMapping, @KafkaListener, etc.
│   ├── llm/
│   │   ├── claude_code.py      # Invokes `claude` CLI as subprocess for LLM analysis
│   │   ├── prompts.py          # Prompt templates (branch + instruction phases)
│   │   ├── context_manager.py  # Prioritizes source snippets, manages prompt size
│   │   └── response_parser.py  # Extract + validate JSON from Claude Code output
│   └── output/
│       └── writer.py           # Mirror folder structure, write variation files
├── config.example.yaml
└── tests/
    ├── test_jacoco_parser.py
    ├── test_seed_loader.py
    ├── test_mapping.py
    ├── test_source_resolver.py
    ├── test_response_parser.py
    ├── test_llm_engine.py
    ├── test_config.py
    └── fixtures/
        ├── sample_jacoco.xml
        ├── sample_seeds/
        └── sample_source/
```

## CLI Interface

```
covgen generate [OPTIONS]    # Full pipeline: analyze gaps + generate variations
covgen analyze  [OPTIONS]    # Dry-run: show gaps without LLM calls
covgen map      [OPTIONS]    # Debug: show seed-to-class mapping

OPTIONS:
  --seeds, -s       PATH    Seed data directory              [required]
  --jacoco, -j      PATH    Path to jacoco.xml               [required]
  --src, -S         PATH    Java source root                 [required]
  --output, -o      PATH    Output directory                 [default: ./output]
  --config, -c      PATH    Config YAML                      [default: ./covgen.yaml]
  --model, -m       TEXT    Claude model ID
  --max-variations  INT     Max variations per seed/phase    [default: 5]
  --phases          TEXT    "branch", "instr", "all"         [default: all]
  --dry-run                 Show plan, no LLM calls
  --verbose, -v             Increase verbosity
  --concurrency     INT     Parallel seed processing         [default: 1]

REQUIRES: `claude` CLI installed and authenticated (Claude Code)
```

## Key Module Details

### Seed-to-Class Mapping

**Seed folder convention:**
```
seeds/{transport}/{resource}/{operation}/{file}.json
  e.g., seeds/rest/orders/create-order/base.json -> POST /orders
  e.g., seeds/kafka/order-placed/base.json -> topic: order-placed
```

**Resolution layers (in priority order):**
1. Config overrides (YAML `seeds.overrides` map)
2. Annotation scan — regex for `@PostMapping("/orders")`, `@KafkaListener(topics=...)`, etc.
3. Convention — generate class name fragments from path, fuzzy match JaCoCo classes

### JaCoCo XML Parsing

Parse `<sourcefile>` elements for per-line data: `<line nr="45" mi="0" ci="4" mb="2" cb="0"/>` where `mb`=missed branches, `mi`=missed instructions. A `BranchGap` = any line with `mb > 0`. An `InstructionGap` = any line with `mi > 0`.

### LLM Engine — Claude Code Sub-Agents

CovGen does NOT call Claude API directly. Instead, it invokes the `claude` CLI as a subprocess. Prompts are passed via stdin to avoid OS `ARG_MAX` limits on large prompts.

- The Python code builds a detailed prompt (seed JSON + source code + coverage gaps)
- It shells out to `claude` CLI, passing the prompt via `-p` flag
- It captures stdout, parses the JSON response
- No API key management needed — uses whatever auth Claude Code already has

**Context management:**
- Priority-rank source snippets (entry-point > service > deep deps)
- Cap at ~50 source snippet lines per gap, ~10 gaps per prompt
- If more gaps exist, split into multiple `claude` CLI invocations
- Merge and dedupe results across invocations

### Prompt Strategy

**Phase 1 (Branch):** Provide seed JSON + source code around uncovered branches with extracted conditions. Ask Claude to generate variations that flip branch outcomes (null checks, boundary values, enum switches, boolean flags, collection sizes).

**Phase 2 (Instruction):** Provide seed JSON + unreached code blocks. Ask Claude to generate variations that cause execution to reach those blocks (validation bypasses, error paths, state conditions).

Both phases output JSON array with `_rationale` and `_target_lines` metadata per variation.

## Build Order

### Sprint 1: Foundation
1. Project scaffolding (`pyproject.toml`, package structure, click CLI skeleton)
2. `config.py` — YAML loading with validation
3. `seed/loader.py` — Walk directory, parse paths, load JSON
4. `jacoco/parser.py` — Parse XML, build coverage model
5. Wire up `covgen analyze` command
6. Unit tests for parser + loader with fixtures

### Sprint 2: Mapping
7. `source/resolver.py` — FQ class name to file path
8. `mapping/convention.py` — Folder-path heuristics
9. `mapping/annotation_scan.py` — Regex-based annotation scanning
10. `mapping/engine.py` — Combine all layers
11. Wire up `covgen map` command
12. Unit tests for mapping

### Sprint 3: LLM Engine
13. `source/extractor.py` — Code snippet extraction with context windows
14. `llm/claude_code.py` — `claude` CLI subprocess invocation with retry
15. `llm/prompts.py` — Prompt templates for both phases
16. `llm/context_manager.py` — Snippet prioritization and prompt size management
17. `llm/response_parser.py` — JSON extraction and validation from CLI output
18. Integration test with mock `claude` CLI subprocess

### Sprint 4: Pipeline + Output
19. `orchestrator.py` — Full two-phase pipeline per seed
20. `output/writer.py` — Mirror structure, naming conventions
21. Wire up `covgen generate` command
22. End-to-end test with real JaCoCo XML + mock LLM

### Sprint 5: Polish
23. Concurrency for parallel seed processing
24. Progress reporting (rich)
25. `--dry-run` mode
26. Error handling and graceful degradation

## Parallelization Strategy

Sprints were built with overlapping parallel work:

**Sprint 1:** 3 parallel agents (seed, jacoco, config), then CLI wiring
**Sprint 2:** 2 parallel agents (resolver, convention), then sequential (annotation_scan, engine)
**Sprint 3:** 2 parallel agents (extractor, prompts), then sequential (claude_code, context_manager, response_parser)
**Sprint 4:** 2 parallel agents (writer, orchestrator), then CLI wiring

Cross-sprint parallelism: tests for Sprint N built simultaneously with implementation of Sprint N+1.

## Risks & Mitigations

| Risk | Mitigation |
|---|---|
| Seed-to-class mapping inaccuracy | Layered strategy + YAML overrides + `map` command for debugging |
| Prompt too large for Claude Code | Priority-ranked snippets, conservative caps, split into multiple CLI calls |
| Claude Code returns invalid JSON | Structured output instructions in prompt, response validation, retry on failure |
| `claude` CLI not installed or not authenticated | Pre-flight check at startup with clear error message |
| Generated variations may not actually hit target branches | Inherent to generate-only; precise prompts + metadata for human review |
| Regex Java parsing is fragile | Simple patterns for 80% case, user overrides for rest |

## Verification

1. **Unit tests:** `pytest tests/` — 181 tests across 11 test files
2. **`covgen analyze`:** Verify gap detection without LLM calls
3. **`covgen map`:** Verify seed-to-class mapping accuracy
4. **`covgen generate --dry-run`:** Verify pipeline orchestration without LLM costs
5. **`covgen generate`:** Full run against a sample microservice
