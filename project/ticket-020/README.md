# Ticket 020: Prepare DockURI manifest tests for index_markdown_artifacts

- **ID**: ticket-020
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-29
- **Authorization**: `SESSION_EXECUTION_AUTHORIZATION` (user requested continuing Atlas r6.57 deliverables with `cotutorial` for decisions and operations)

## Goal and scope

Prepare `tests/test_dockuri_manifest.py` (application workstream) ahead of registering
`standard/markdown_artifacts.py:index_markdown_artifacts` in integration-owned
`operations/dockuri.json`.

## Acceptance criteria

- [x] AC-01: `tests/test_dockuri_manifest.py` allows additive operations beyond the original 6, asserts closed HOLD schema constants when `index_markdown_artifacts` is present, and adds a smoke invocation test `test_index_markdown_artifacts_manifest_smoke`.
- [x] AC-02: `ruff check`, full `unittest` suite, `compileall`, `wellman check`, and `./project/governance-check.sh` pass with 0 errors.
