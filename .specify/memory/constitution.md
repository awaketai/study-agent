<!--
Sync Impact Report
- Version change: (unratified scaffold) → 1.0.0
- Modified principles:
  - [PRINCIPLE_1_*] → I. Code Quality
  - [PRINCIPLE_2_*] → II. Testing Standards (NON-NEGOTIABLE)
  - [PRINCIPLE_3_*] → III. User Experience Consistency
  - [PRINCIPLE_4_*] → IV. Performance & Cost Discipline
  - [PRINCIPLE_5_*] → (folded into Governance; Article V is Governance)
- Added sections:
  - "Agent & Learning-Assistant Specifics" (replaces [SECTION_2_*])
  - "Development Workflow & Quality Gates" (replaces [SECTION_3_*])
  - Governance (Article V) — replaces [GOVERNANCE_RULES]
- Removed sections: none
- Deferred TODOs: none (all placeholders resolved; RATIFICATION_DATE and
  LAST_AMENDED_DATE both set to 2026-08-14 for the initial adoption)
- Bump rationale: Initial ratification from an unresolved scaffold. Establishing
  baseline governance where none previously existed → MAJOR 1.0.0.
-->

# Study-Agent Constitution

Governing principles for **study-agent**, a Python-based agent learning
assistant built on the Spec Kit framework. The assistant plans, recalls, and
uses tools to tutor users across multiple learning modules; this constitution
binds all code, prompts, tests, and operational decisions made in the project.

## Core Principles

### I. Code Quality

All modules MUST conform to PEP 8 and carry complete type hints. Type checking
runs in **mypy strict mode** as a CI gate — untyped or ambiguous code does not
merge.

- **Modular agent core.** Planning, memory, and tool-use logic MUST be
  independent modules that are unit-testable in isolation. LLM calls MUST NOT
  be tangled with business logic — the model client is a boundary, not a core
  component. Deterministic logic (parsing, state machines, routing) MUST be
  expressible without a live model.
- **Documentation.** Every public function and class MUST have a docstring.
- **Prompts as artifacts.** Complex prompt templates MUST be version-controlled
  as first-class artifacts (e.g. under `prompts/`), not embedded as inline
  string literals in source. Every prompt has a version and a review history.
- **Review discipline.** Code review is REQUIRED before merge; no direct commits
  to `main`.

**Rationale:** Learning assistants fail silently in subtle ways (wrong
explanation, fabricated tool result, forgotten context). Strict typing, modular
separation, and reviewable prompts are the leverage points that keep those
failures debuggable and prevent drift between modules.

### II. Testing Standards (NON-NEGOTIABLE)

Testing is the backbone of reliability for an agent that teaches. These rules
are non-negotiable and override schedule pressure.

- **TDD workflow.** Tests are written and approved BEFORE implementation. The
  cycle is: tests written → user approves tests → tests fail (red) → implement
  (green) → refactor. Red-Green-Refactor is strictly enforced.
- **Unit tests** cover all deterministic logic: parsers, state machines, tool
  routers, memory retrieval selectors.
- **Integration tests** exercise agent workflows against recorded/mocked LLM
  responses. **No live API calls run in CI** — all LLM behavior is replayed
  from fixtures so tests are deterministic, free, and reproducible.
- **Contract tests** validate every tool/function schema exposed to the agent:
  input validation, output shape, and error contract.
- **Coverage.** Minimum **80%** line coverage on the agent core (`src/`).
  Exceptions are allowed only for thin adapter/glue code and MUST carry a
  written rationale in the PR.

**Rationale:** Agent output is non-deterministic, so the only stability we get
comes from making everything *around* the model deterministic and heavily
tested. CI must never depend on a network or a billing meter.

### III. User Experience Consistency

Learners need predictability. The assistant MUST behave consistently across
every interaction surface (CLI, API, streaming).

- **Uniform response format.** All agent interactions return a structured
  response envelope (consistent fields, error shape, and streaming behavior).
  CLI and API MUST agree on this contract.
- **Predictable failure modes.** The agent MUST degrade gracefully rather than
  crash: timeouts, tool errors, and hallucination guards all yield a defined
  fallback response, never an unhandled exception.
- **Consistent pedagogy.** Across all learning modules/skills, the assistant
  maintains consistent tone, explanation depth, and feedback structure. A user
  learning module A and module B should feel like the same tutor.

**Rationale:** A learning assistant that changes tone or crashes mid-lesson
breaks trust and disrupts learning. Consistency of contract and pedagogy is a
feature, not polish.

### IV. Performance & Cost Discipline

Agent latency and cost compound across a learning session and must stay bounded.

- **Latency budgets (per interaction type):**
  - First-token time (streaming): **< 800 ms**.
  - Single-step turn end-to-end: **< 15 s**.
  - Multi-step agent task (plan → act → reflect): **< 60 s**, with progress
    streamed to the user.
- **Token/cost budgets.** Each session and each learning task carries a token
  budget. The agent MUST surface budget exhaustion as a graceful signal rather
  than silently truncating.
- **Caching.** Repeated retrieval/context steps (embedding lookups, retrieval
  results, static tool outputs) MUST be cached. Cache keys and invalidation
  rules are documented per cache.
- **Concurrency.** If multi-user, the system is designed for concurrent
  sessions with documented load/stress expectations (target and ceiling) and
  defined behavior under contention.

**Rationale:** A tutor that is slow, expensive, or randomly truncates is not
usable at scale. Budgets make performance a first-class, measurable
requirement rather than a hope.

## Agent & Learning-Assistant Specifics

Constraints specific to an agent learning assistant on Spec Kit.

- **Stack.** Python (current supported version). Spec Kit drives the spec →
  plan → tasks → implement workflow; this constitution governs what that
  workflow produces.
- **Prompt versioning.** Prompt templates are tracked artifacts with semantic
  versions; a change to a teaching prompt is a reviewable change, not a hot
  patch. Breaking prompt changes (output contract, role) require a version bump
  and migration note.
- **Hallucination guards.** Explanations grounded in source material take
  priority; where the assistant synthesizes, it MUST mark uncertainty rather
  than assert. Tool outputs MUST be validated against their schema before being
  surfaced to the user.
- **Observability.** Every agent turn emits structured logs (intent, tools
  called, token usage, latency, outcome). This is required for the performance
  and cost discipline in Principle IV.

## Development Workflow & Quality Gates

How work enters and leaves the repository.

- **Spec Kit flow.** Features follow `specify → plan → tasks → implement`, each
  producing its artifact. The constitution is checked at each gate.
- **Branching.** No direct commits to `main`. All work lands via reviewed PR.
- **CI gates (all MUST pass):** PEP 8 lint, mypy strict, unit + integration +
  contract tests (no live API), ≥ 80% coverage on `src/`.
- **Review checklist.** Reviewers MUST verify constitution compliance:
  modularity of agent core, prompt artifact versioning, test-first evidence,
  response-contract consistency, and budget awareness.
- **Dependency discipline.** New agent frameworks or heavyweight dependencies
  require written justification against a simpler alternative before merge.

## Governance

The constitution supersedes ad-hoc practices for this project.

- **Supremacy.** Where a quick decision conflicts with these articles, the
  articles win — or an amendment is made first.
- **Amendments.** Any change to the constitution requires documented rationale
  and a version bump following semver: MAJOR for removing/redefining
  principles, MINOR for new or materially expanded guidance, PATCH for
  clarifications and typo fixes.
- **Compliance review.** Every PR and review MUST verify compliance with all
  articles above; compliance is a merge gate, not a courtesy.
- **Complexity justification.** Adding new agent frameworks, libraries, or
  architectural patterns MUST be justified against simpler alternatives and
  recorded in the PR.

**Version**: 1.0.0 | **Ratified**: 2026-08-14 | **Last Amended**: 2026-08-14
