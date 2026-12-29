# Ticket 018: Add DockURI catalog manifest conformance tests

- **ID**: ticket-018
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: VALIDATION
- **Created**: 2026-12-29

## Goal and scope

Add zero-skip conformance tests in `tests/test_dockuri_manifest.py` verifying
`operations/dockuri.json` (merged in `ticket-017`, `99267ec2`): strict
duplicate-key JSON parsing, `wellmanifest.dockuri/manifest/v1` schema,
`catalog_only_no_execution_grant` / `grants_execution_authority: false`,
6 unique IDs and `proc://wellmanifest-conversation-protocol/*/v1` URIs,
`pure`/`read` effects, and dynamic `runtimeRef` resolution to callables in
`standard/*.py`.

## Acceptance criteria

- [x] AC-01: `tests/test_dockuri_manifest.py` passes with zero skips and clean `ruff check`.
- [x] AC-02: Full `unittest discover` and `compileall` pass cleanly.
- [x] AC-03: `./project/governance-check.sh` returns `GOV-PASS`.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
