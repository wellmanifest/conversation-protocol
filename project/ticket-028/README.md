# Ticket 028: Add read-only criterion acceptance decision envelope validator for Atlas r6.61

- **ID**: ticket-028
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-29
- **Authorization**: `SESSION_EXECUTION_AUTHORIZATION` (user `kontynuuj`, Scope Ecosystem Atlas r6.61 acceptance-pilot contract track, read-only advisory mode, `production_gate: HOLD`)

## Goal and scope

Add a deterministic, stdlib-only, fail-closed criterion acceptance decision
envelope validator (`standard/criterion_acceptance_envelope.py:validate_criterion_acceptance_envelope`)
and unit tests (`tests/test_criterion_acceptance_envelope.py`). Tracks exact stage
progression (`A0` → `A1` → `A2` → `A3_READY_FOR_OWNER` → `A4_READBACK_CANDIDATE`),
computes non-imputed `merge_to_review_seconds` / `merge_to_decision_seconds`,
rejects non-criterion bases (such as `pr_code_review`), self-review, inverted
timestamps, secrets, host paths, and Luhn-valid PANs while never auto-accepting.

## Non-goals

- Modifying `operations/**` or foreign worktree `ticket-013`.
- Writing to any native store or granting acceptance/publication authority.

## Acceptance criteria

- [x] AC-01: `standard/criterion_acceptance_envelope.py` implements `validate_criterion_acceptance_envelope` with exact stage gating, non-imputed elapsed timings, security scans, and 17 HOLD/non-authority output keys.
- [x] AC-02: `tests/test_criterion_acceptance_envelope.py` covers `UR-01` `pr_code_review` (`A1`/`HOLD`), `A2`, `A3_READY_FOR_OWNER`, `A4_READBACK_CANDIDATE`, self-review, inverted timestamps, security scans (allowing non-Luhn IDs), and determinism.
- [x] AC-03: `ruff check`, full `tests` suite, `wellman check`, and `./project/governance-check.sh` (`GOV-PASS`) pass.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
