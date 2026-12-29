# Ticket 019: Add read-only Markdown artifact hierarchy indexer for Atlas r6.57

- **ID**: ticket-019
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-29
- **Authorization**: `SESSION_EXECUTION_AUTHORIZATION` (user requested continuing Atlas r6.57 deliverables with `cotutorial` for decisions and operations)

## Goal and scope

Implement Atlas r6.56/r6.57 `MARKDOWN-ARTIFACTS.md`: a read-only, pure Python 3.11+ stdlib
Markdown artifact hierarchy indexer in `standard/markdown_artifacts.py` with exact UTF-8 byte
spans, SHA-256 raw/semantic digests, explicit stable IDs, heading nesting, fail-closed checks
for duplicate/malformed/unresolved references, inline execution/include directives, secrets,
and host paths — with zero code execution — covered by `tests/test_markdown_artifacts.py`.

## Acceptance criteria

- [x] AC-01: `standard/markdown_artifacts.py` accurately indexes headings and fenced/marked blocks with exact UTF-8 byte spans, `raw_sha256`, `semantic_sha256`, `parent_id` hierarchy, `executed: false`, and strict HOLD invariants; fails closed on duplicate headings without explicit IDs, duplicate explicit IDs, unclosed fences, malformed/unresolved refs, inline exec/include directives, secrets, and host path leaks.
- [x] AC-02: `ruff check`, full `unittest` suite, and `compileall` pass with 0 errors.
- [x] AC-03: `wellman check` and `./project/governance-check.sh` pass with 0 governance errors.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
