# Ticket 021: Register index_markdown_artifacts in Conversation Protocol DockURI manifest

- **ID**: ticket-021
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-29
- **Authorization**: `SESSION_EXECUTION_AUTHORIZATION` (user requested continuing Atlas r6.57 deliverables with `cotutorial` for decisions and operations)

## Goal and scope

Register `standard/markdown_artifacts.py:index_markdown_artifacts` (merged in PR #19) in
`operations/dockuri.json` as the 7th pure catalog operation
(`proc://wellmanifest-conversation-protocol/index-markdown-artifacts/v1`).

## Acceptance criteria

- [x] AC-01: `operations/dockuri.json` exposes `index_markdown_artifacts` with closed schemas and HOLD constants, verified by `tests/test_dockuri_manifest.py` (prepared in PR #20).
- [x] AC-02: Full `unittest` suite, `wellman check`, and `./project/governance-check.sh` pass with 0 errors.
