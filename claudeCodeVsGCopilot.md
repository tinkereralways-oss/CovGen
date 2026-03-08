# Building CovGen: Claude Code vs GitHub Copilot

A practical comparison of building the same project (CovGen) with the same model (Claude Opus 4.6), but different tooling.

## Capability Comparison

| Capability | Claude Code | GitHub Copilot (Agent Mode) |
|---|---|---|
| **Parallel sub-agents** | Yes — launched 3 agents simultaneously | No — single-threaded, one task at a time |
| **File operations** | Direct Read/Write/Edit/Glob/Grep tools | Works through VS Code, can edit files but sequentially |
| **Shell access** | Bash tool, runs commands directly | Terminal integration, but requires approval per command |
| **Context management** | Auto-compresses old messages, 200k window | Shorter effective context, resets more often |
| **Multi-file creation** | Can create 5+ files in one response | Typically 1-2 files per turn, needs more back-and-forth |
| **Codebase awareness** | Glob/Grep tools for search | `@workspace` indexing, good at finding references |
| **Test running** | Runs pytest directly, sees output, fixes | Can run tests but loop is slower |

## What the Session Looks Like: Side by Side

### Sprint 1 in Claude Code (what actually happened)

```
You:   "Implement Sprint 1"
Claude: [launches 3 parallel agents]
        Agent 1: seed/loader.py + seed/models.py        ─┐
        Agent 2: jacoco/parser.py + jacoco/models.py     ├─ simultaneous
        Agent 3: config.py                               ─┘
        [reviews all 6 files]
        [creates cli.py]
        [runs pytest — 64 pass]
        Done.

Turns: 1 prompt, ~3 minutes wall clock
```

### Sprint 1 in Copilot (what it would look like)

```
You:   "Create seed/models.py with EndpointTarget and SeedFile dataclasses..."
Copilot: [creates seed/models.py]

You:   "Now create seed/loader.py that walks the directory..."
Copilot: [creates seed/loader.py]

You:   "Now create jacoco/models.py with CoverageReport, BranchGap..."
Copilot: [creates jacoco/models.py]

You:   "Now create jacoco/parser.py..."
Copilot: [creates jacoco/parser.py]

You:   "Now create jacoco/filters.py..."
Copilot: [creates jacoco/filters.py]

You:   "Now create config.py..."
Copilot: [creates config.py]

You:   "Now create cli.py wiring these together..."
Copilot: [creates cli.py — may need corrections since it hasn't read all files]

You:   "Run pytest"
Copilot: [runs, probably some import errors, fix, re-run]

Turns: 8-12 prompts, ~15-20 minutes wall clock
```

## The Full Build: Numbers

| Metric | Claude Code | Copilot |
|---|---|---|
| **Total prompts from you** | ~5 ("implement Sprint 1", "implement Sprint 2+3", etc.) | ~40-60 (one per module + fixes) |
| **Wall clock time** | ~20-30 minutes | ~2-3 hours |
| **Files created per turn** | 3-6 (via parallel agents) | 1-2 |
| **Integration bugs** | Caught by review agent + full test run after each sprint | More likely — each file created without seeing the others |
| **Context loss** | Minimal — auto-compression preserves key info | More frequent — may forget early decisions by Sprint 4 |

## The Five Biggest Practical Differences

### 1. No parallelism means 3-4x more wall clock time

The single biggest difference. In Claude Code, we built `seed/`, `jacoco/`, and `config.py` simultaneously. In Copilot, they're sequential. Multiply this across 5 sprints.

### 2. More hand-holding required

In Claude Code, we gave it the full plan and said "implement Sprint 1." It decomposed the work, chose parallelization, reviewed its own output, and ran tests.

In Copilot, you'd need to be more prescriptive per turn:
- "Create this file with these exact interfaces"
- "Now read that file and create this one that imports from it"
- "Run the tests and fix whatever fails"

### 3. Cross-file coherence is harder

Claude Code agents read existing files before writing new ones. When Agent 2 built `jacoco/parser.py`, it could read `jacoco/models.py` that Agent 1 just created.

In Copilot, the model sees the current file and `@workspace` context, but long conversations lose earlier context. By Sprint 4, it might not remember the exact `SeedFile` dataclass fields from Sprint 1 without you re-referencing them.

### 4. The test-fix loop is slower

Claude Code: runs pytest, reads failures, edits files, re-runs — all in one turn.

Copilot: runs test, shows failure, you say "fix it", it fixes one file, you run again, next failure, repeat. Each cycle is a conversation turn.

### 5. Review is manual

Claude Code used Peer Reviewer agents that read all new files and flagged issues (like the `--phases` inconsistency we caught). In Copilot, that's on you.

## What Copilot Does Better

- **IDE integration** — syntax highlighting, inline diffs, you see changes in real-time
- **Partial acceptance** — you can accept/reject individual hunks of a suggestion
- **File navigation** — click through references, see type info, hover docs
- **Inline completions** — for small edits, tab-completion is faster than describing the change
- **Visual diff review** — VS Code's diff view is more natural than reading tool output in a terminal

## How to Adapt the Plan for Copilot

If you had to build CovGen in Copilot instead of Claude Code:

1. **Feed the plan into the chat** — paste the full spec as context at the start of the conversation
2. **Work module-by-module** — don't try to batch, ask for one file at a time
3. **Reference existing files explicitly** — `@file:covgen/seed/models.py create parser.py that imports from this`
4. **Run tests yourself between files** — don't wait for the end of a sprint
5. **Re-paste key interfaces** when context drifts — "reminder: SeedFile has these fields..."
6. **Skip the agent roles** — no Architect/Reviewer/Tester agents, just you + Copilot in a loop
7. **Use inline completions** for boilerplate — let Copilot tab-complete dataclasses, imports, test cases
8. **Break sessions** — do 1-2 sprints per conversation to avoid context exhaustion

## Bottom Line

The same project is absolutely buildable in Copilot — the model (Opus 4.6) is identical. The difference is in the **orchestration layer**:

- **Claude Code** acts as a project manager that decomposes work, parallelizes, reviews, and tests autonomously. You give high-level instructions.
- **Copilot** acts as a pair programmer sitting next to you. You drive the sequence, it writes the code. More of your time is spent orchestrating.

For a project like CovGen (18 modules, 132 tests, clear plan), Claude Code's agentic workflow saves significant time. For smaller tasks — fixing a bug, adding a feature to one file, exploring code — Copilot's IDE integration can be faster since you skip the terminal overhead.
