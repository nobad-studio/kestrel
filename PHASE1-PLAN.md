# Kestrel Phase 1 Build Plan

Design revision 2 was approved on 2026-12-08 and amended the same day: Kestrel is a user-space agent with a polished terminal/CLI, not a GUI dashboard or Windows kernel driver. The user has deferred training for now. When they choose to resume it, close browsers first and confirm at least 2.5 GB available RAM for the visible training run. This plan does not depend on running training to continue the safety and persistence foundations.

## Spec and memory audit

- Revision 2 is authoritative; revision 1 is superseded except where revision 2 is silent. In particular, follow revision 2's small-model laptop training plus 4B Kaggle plan.
- The method handbook and user constraints require read-before-change, exact verification, no invented commands, preservation of the keep-list, no secret-file access, and a 5% maximum CPU minimum on this PC.
- The seed has 34 knowledge entries, 19 skills, and 25 lessons. The skills contain 81 command-bearing steps; they are evidence and documentation, not executable scripts. Any capability derived from them must be converted into a fixed typed block and reviewed/tested independently.
- The 95k-page reference corpus and local machine inventory remain unindexed. They are not loaded or executed by this phase-1 slice.

## Current slice

- Strict typed JSON plans; reject unknown fields and arbitrary command strings.
- Initial request and protected-target hard blocks.
- Guard against exceeding the user's 5% minimum-CPU baseline.
- Two fixed, read-only probes: `list_processes` uses static `tasklist.exe` arguments and logs only the count; `system_info` reports OS/runtime metadata without launching a process.
- Durable SQLite task, step, and event records, plus a separate audit trail for read-only tool runs.
- Task detail inspection for stored steps and events, plus a live status command that reports the current model, execution, and block boundaries.
- CLI plan submissions remain dry-run/refused; a separate command executes only the fixed read-only process probe and stores its count, not process details.
- The CLI has a dependency-free CRT-inspired theme, interactive shell, exact-phrase router for a few read-only requests, and an audit-detail view for saved tasks. It honors `NO_COLOR`, avoids ANSI escapes when redirected, and refuses unsupported requests without action. Model-driven planning is not connected yet.
- Local reference search uses an opt-in SQLite FTS5 index for explicitly selected roots. It indexes supported text files incrementally, skips symlinks and files over 64 MiB, and never executes indexed content. The full knowledge and seed corpora still need to be indexed and checked.
- Focused tests for malformed plans, hard blocks, persistence, and refusal outcomes.

## Remaining phase 1 milestones

1. **Knowledge corpus:** index the selected `knowledge` and `seed` roots locally, then validate citations, incremental updates, and search quality on representative queries.
2. **Typed block catalog:** expand action-specific input schemas and fixed handlers, starting with read-only probes. The seed contains 81 command-bearing skill steps; treat them as documentation only, never executable input. Convert a workflow to typed blocks only after review, tests, and a fixed implementation.
3. **Plan orchestration:** connect a model adapter to the typed plan contract only after the local training exam is complete; fail explicitly if the selected runtime/model is unavailable.
4. **Safety and execution boundary:** add plan-level hard blocks, game/resource guards, snapshot requirements, and a bounded executor. Keep mutations disabled until block-specific tests and undo/verification behavior pass.
5. **Task lifecycle:** persist step transitions and outputs; add wait/cancel behavior and explicit failure reporting. A refused, failed, or deferred step must never be reported as successful.
6. **Acceptance gate:** run the 5 spike tasks and 20 new user-style tasks in dry-run, including ordering, refusal, protected targets, and invalid-plan cases. Keep real system changes disabled until this suite passes.
7. **First real change:** only after the prior gates, implement the narrowly scoped sleep/shutdown flow with a delayed cancellable shutdown, snapshots, restoration, and end-to-end verification.

The installer, elevated broker, always-on watcher, and model training loop remain out of phase 1's initial vertical slice. A graphical UI is not part of the product; future user interaction remains in the terminal.
