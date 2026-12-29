# Ticket 029: Register validate_criterion_acceptance_envelope in Conversation Protocol DockURI manifest

- **ID**: ticket-029
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-29
- **Authorization**: `SESSION_EXECUTION_AUTHORIZATION` (user `kontynuuj`, Scope Ecosystem Atlas r6.61 DockURI registration, read-only advisory mode, `production_gate: HOLD`)

## Goal and scope

Register `standard/criterion_acceptance_envelope.py:validate_criterion_acceptance_envelope`
as the 11th operation (`proc://wellmanifest-conversation-protocol/validate-criterion-acceptance-envelope/v1`)
in `operations/dockuri.json` with closed schemas and all 17 HOLD/non-authority output keys.

## Non-goals

- Modifying `tests/**` or `standard/**` (owned by `application`).
- Touching foreign worktree `ticket-013`.
- Granting execution, approval, auto-import, or publication authority.

## Acceptance criteria

- [x] AC-01: `operations/dockuri.json` registers `validate_criterion_acceptance_envelope` with closed `inputSchema`/`outputSchema` and all 17 required HOLD/non-authority output keys.
- [x] AC-02: `tests/test_dockuri_manifest.py`, `Draft202012Validator` smoke check, full `tests` suite, `wellman check`, and `./project/governance-check.sh` (`GOV-PASS`) pass.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
