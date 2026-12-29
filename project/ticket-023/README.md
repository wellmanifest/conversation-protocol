# Ticket 023: Register qualify_readme_drift_and_collisions in DockURI manifest

- **ID**: ticket-023
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-29
- **Authorization**: SESSION_EXECUTION_AUTHORIZATION

## Goal and scope

Register `standard/readme_drift_qualifier.py:qualify_readme_drift_and_collisions` (added in PR #22) in `operations/dockuri.json` as the 8th pure read-only catalog operation (`proc://wellmanifest-conversation-protocol/qualify-readme-drift/v1`) with closed input/output schemas and HOLD invariants.

No files under `tests/*` or `standard/*` are modified because `tests/**` belongs to `application` in this repository.

## Acceptance criteria

- [x] AC-01: `operations/dockuri.json` registers `proc://wellmanifest-conversation-protocol/qualify-readme-drift/v1` with closed schemas and HOLD invariants.
- [x] AC-02: `test_dockuri_manifest.py`, runtime smoke parity check, and full `tests` unit suite pass.
- [x] AC-03: `wellman check` and `./project/governance-check.sh` report `GOV-PASS`.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
